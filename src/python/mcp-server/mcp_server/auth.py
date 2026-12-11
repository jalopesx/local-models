"""Authentication: access tokens issued by the auth-server (Keycloak) for the web-server client."""

import functools
import json
import time
from dataclasses import dataclass

import anyio
import anyio.to_thread
import jwt

from .audit import log

ROLE_USER = "user"
ROLE_ADMINISTRATOR = "administrator"

# Limits of what one MCP protocol request can write to the audit.
MAX_AUDITED_FIELD = 200
MAX_AUDITED_RESPONSE_BYTES = 65536


@dataclass(frozen=True)
class User:
    name: str
    roles: frozenset

    @property
    def is_administrator(self):
        return ROLE_ADMINISTRATOR in self.roles


class AuthenticationError(Exception):
    """The token is missing or not valid (HTTP 401)."""


class AuthorisationError(Exception):
    """The user is authenticated but lacks the role (HTTP 403)."""


class TokenValidator:
    """Validates a JWT access token: signature (Keycloak keys), expiry, issuer, audience and
    authorised party (the client the token was issued to). Returns the user and its profile roles."""

    def __init__(self, issuer, audience, authorized_party, key_resolver, leeway_seconds=30):
        self._issuer = issuer
        self._audience = audience
        self._authorized_party = authorized_party
        self._key_resolver = key_resolver
        self._leeway = leeway_seconds

    @classmethod
    def from_config(cls, config):
        jwks = jwt.PyJWKClient(config.require("oidc.jwks-url"), cache_keys=True, lifespan=300, timeout=10)
        return cls(config.require("oidc.issuer"), config.require("oidc.audience"), config.require("oidc.authorized-party"),
                   lambda token: jwks.get_signing_key_from_jwt(token).key)

    def validate(self, token):
        if not token:
            raise AuthenticationError("missing bearer token")
        try:
            key = self._key_resolver(token)
            claims = jwt.decode(token, key, algorithms=["RS256"], audience=self._audience, issuer=self._issuer,
                                leeway=self._leeway, options={"require": ["exp", "iat", "iss", "aud", "sub"]})
        except jwt.PyJWTError as error:
            raise AuthenticationError("invalid token: " + str(error)) from error
        if claims.get("azp") != self._authorized_party:
            raise AuthenticationError("invalid token: not issued to " + self._authorized_party)
        roles = frozenset(claims.get("realm_access", {}).get("roles", [])) & {ROLE_USER, ROLE_ADMINISTRATOR}
        if ROLE_USER not in roles:
            raise AuthorisationError("the user has no access to the local-models application")
        return User(claims.get("preferred_username") or claims["sub"], roles)


def bearer_token(headers):
    """Token from an Authorization header (ASGI headers: list of (bytes, bytes))."""
    for name, value in headers:
        if name.lower() == b"authorization":
            scheme, _, token = value.decode("latin-1").partition(" ")
            if scheme.lower() == "bearer":
                return token.strip()
    return None


class AuthMiddleware:
    """ASGI middleware: every request to a protected path needs a valid token. The user is put in
    scope["state"]["user"]; refused requests are answered here and written to the audit log."""

    def __init__(self, app, validator, audit, protected_prefixes=("/mcp", "/admin/api")):
        self._app = app
        self._validator = validator
        self._audit = audit
        self._prefixes = protected_prefixes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith(self._prefixes):
            return await self._app(scope, receive, send)
        try:
            user = self._validator.validate(bearer_token(scope["headers"]))
        except (AuthenticationError, AuthorisationError) as error:
            status = 401 if isinstance(error, AuthenticationError) else 403
            entry_point = "mcp" if scope["path"].startswith("/mcp") else "admin"
            self._audit.record(entry_point, None, "authenticate", {"method": scope["method"], "path": scope["path"]}, "denied: " + str(error), 0)
            body = json.dumps({"error": str(error)}).encode()
            headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
            if status == 401:
                headers.append((b"www-authenticate", b'Bearer realm="local-models"'))
            await send({"type": "http.response.start", "status": status, "headers": headers})
            await send({"type": "http.response.body", "body": body})
            return
        scope.setdefault("state", {})["user"] = user
        if not scope["path"].startswith("/mcp"):
            return await self._app(scope, receive, send)
        await self._audit_mcp_request(scope, receive, send, user)

    async def _audit_mcp_request(self, scope, receive, send, user):
        """Audits the protocol request around SDK dispatch; tool handlers keep their more detailed audit.
        The record is written before the client can see the end of the response, in a worker thread (the audit insert is blocking),
        and the audit step never raises into the request. Records are append-only: when the response then fails to reach
        the client, a second record of the same request gives the transport error."""
        started = time.monotonic()
        request_body = bytearray()
        response_body = bytearray()
        state = {"status": None, "recorded": False, "failure_recorded": False}

        async def write_record(transport_error):
            if state["recorded"]:
                if transport_error is None or state["failure_recorded"]:
                    return
                state["failure_recorded"] = True
                result = "transport error after response: " + transport_error.__class__.__name__
            else:
                state["recorded"] = True
                result = None
            try:
                method, parameters = _mcp_operation(request_body)
                if result is None:
                    result = _mcp_outcome(state["status"], response_body, transport_error)
                record = functools.partial(self._audit.record, "mcp", user.name, "request " + method, parameters, result,
                                           int((time.monotonic() - started) * 1000))
                with anyio.CancelScope(shield=True):
                    await anyio.to_thread.run_sync(record)
            except Exception as error:
                log("error", "MCP request audit failed", error=error.__class__.__name__ + ": " + str(error))

        async def audited_receive():
            message = await receive()
            if message["type"] == "http.request":
                request_body.extend(message.get("body", b""))
            return message

        async def audited_send(message):
            if message["type"] == "http.response.start":
                # Held back until the body is known: a response with an empty body ends with its headers.
                state["status"] = message["status"]
                state["start"] = message
                return
            if message["type"] == "http.response.body":
                room = MAX_AUDITED_RESPONSE_BYTES - len(response_body)
                if room > 0:
                    response_body.extend(message.get("body", b"")[:room])
                if not message.get("more_body", False):
                    await write_record(None)
            start = state.pop("start", None)
            try:
                if start is not None:
                    await send(start)
                await send(message)
            except BaseException as error:
                # Recorded here as well: the SDK may swallow the error before it reaches the handler below.
                await write_record(error)
                raise

        try:
            await self._app(scope, audited_receive, audited_send)
        except BaseException as error:
            await write_record(error)
            raise
        await write_record(None)


def _bounded(text):
    """Cuts client-controlled text written to the audit (the length is kept)."""
    if len(text) <= MAX_AUDITED_FIELD:
        return text
    return text[:MAX_AUDITED_FIELD] + "... ({} characters)".format(len(text))


def _request_id(value):
    """JSON-RPC ids are strings, integers or null; anything else is not stored, so the client cannot grow the record."""
    if value is None:
        return None
    if isinstance(value, str):
        return _bounded(value)
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) < 10 ** 18:
        return value
    return "<invalid>"


def _mcp_operation(body):
    """Returns a bounded description of one JSON-RPC operation, even when the request is malformed."""
    try:
        message = json.loads(body)
    except (UnicodeDecodeError, ValueError, TypeError, RecursionError):
        return "<invalid>", {"method": "<invalid>"}
    if not isinstance(message, dict):
        return "<invalid>", {"method": "<invalid>"}
    method = _bounded(message["method"]) if isinstance(message.get("method"), str) else "<invalid>"
    parameters = {"method": method}
    if "id" in message:
        parameters["request_id"] = _request_id(message["id"])
    params = message.get("params")
    if method == "tools/call" and isinstance(params, dict) and isinstance(params.get("name"), str):
        parameters["tool"] = _bounded(params["name"])
    return method, parameters


def _mcp_outcome(status, body, transport_error):
    if transport_error is not None:
        return "transport error: " + transport_error.__class__.__name__
    if status is None:
        return "transport error: no response"
    if status < 200 or status >= 300:
        return "http {}".format(status)
    try:
        response = json.loads(body)
    except (UnicodeDecodeError, ValueError, TypeError, RecursionError):
        return "ok"
    if isinstance(response, dict) and isinstance(response.get("error"), dict):
        error = response["error"]
        return _bounded("error {}: {}".format(error.get("code", "unknown"), error.get("message", "JSON-RPC error")))
    result = response.get("result") if isinstance(response, dict) else None
    if isinstance(result, dict) and result.get("isError") is True:
        return "error: tool call failed"
    return "ok"
