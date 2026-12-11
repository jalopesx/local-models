"""Authentication: access tokens issued by the auth-server (Keycloak) for the web-server client."""

import json
from dataclasses import dataclass

import jwt

ROLE_USER = "user"
ROLE_ADMINISTRATOR = "administrator"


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
        await self._app(scope, receive, send)
