"""Shared helpers for the mcp-server tests: tokens signed with a test key, fakes, a running server."""

import datetime
import hashlib
import json
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request

# The mcp_server package is in the parent folder (src/mcp-server/python).
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

ISSUER = "http://localhost:8180/realms/local-models"


class TokenFactory:
    """Signs access tokens like the auth-server does (RS256), with a key generated for the test."""

    def __init__(self):
        from cryptography.hazmat.primitives.asymmetric import rsa
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public_key = self.key.public_key()

    def validator(self):
        from mcp_server.auth import TokenValidator
        return TokenValidator(ISSUER, "mcp-server", "web-server", lambda token: self.public_key)

    def token(self, user="alice", roles=("user",), audience=("mcp-server", "account"), issuer=ISSUER, azp="web-server", expires_in=300, key=None):
        import jwt
        now = int(time.time())
        claims = {"iss": issuer, "aud": list(audience), "azp": azp, "sub": "id-" + user, "preferred_username": user,
                  "iat": now, "exp": now + expires_in, "realm_access": {"roles": list(roles) + ["offline_access"]}}
        return jwt.encode(claims, key or self.key, algorithm="RS256")


class FakeStore:
    """In-memory knowledge store with the same interface as KnowledgeStore."""

    def __init__(self):
        self.themes = {}
        self.documents = {}
        self.searches = []

    def list_themes(self):
        return [{"id": i, "name": t["name"], "description": t["description"], "ready_documents": 0, "documents": 0} for i, t in sorted(self.themes.items())]

    def create_theme(self, name, description, user_name):
        from mcp_server.knowledge import Conflict
        if not (name or "").strip():
            raise ValueError("the theme name is required")
        if any(t["name"] == name for t in self.themes.values()):
            raise Conflict("a theme with this name already exists")
        theme_id = len(self.themes) + 1
        self.themes[theme_id] = {"name": name, "description": description or ""}
        return {"id": theme_id, "name": name, "description": description or ""}

    def update_theme(self, theme_id, name, description):
        from mcp_server.knowledge import NotFound
        if theme_id not in self.themes:
            raise NotFound("theme not found")
        self.themes[theme_id] = {"name": name, "description": description or ""}
        return {"id": theme_id, "name": name, "description": description or ""}

    def delete_theme(self, theme_id):
        from mcp_server.knowledge import NotFound
        if self.themes.pop(theme_id, None) is None:
            raise NotFound("theme not found")

    def add_document(self, theme_id, file_name, content_type, data, user_name):
        from mcp_server.knowledge import Conflict, NotFound
        if theme_id not in self.themes:
            raise NotFound("theme not found")
        sha = hashlib.sha256(data).hexdigest()
        if any(d["theme_id"] == theme_id and d["sha256"] == sha for d in self.documents.values()):
            raise Conflict("this document was already uploaded to the theme")
        document_id = len(self.documents) + 1
        self.documents[document_id] = {"id": document_id, "theme_id": theme_id, "file_name": file_name, "content_type": content_type,
                                       "sha256": sha, "status": "processing", "uploaded_by": user_name, "uploaded_at": datetime.datetime.now()}
        return {"id": document_id, "status": "processing", "sha256": sha}

    def list_documents(self, theme_id=None):
        return [d for d in self.documents.values() if theme_id is None or d["theme_id"] == theme_id]

    def get_document(self, document_id):
        from mcp_server.knowledge import NotFound
        if document_id not in self.documents:
            raise NotFound("document not found")
        return self.documents[document_id]

    def delete_document(self, document_id):
        from mcp_server.knowledge import NotFound
        if self.documents.pop(document_id, None) is None:
            raise NotFound("document not found")

    def theme_names(self):
        return [t["name"] for t in self.themes.values()]

    def search(self, vector, themes, top_k):
        self.searches.append((themes, top_k))
        return [{"text": "Remote work allowance: 35 EUR.", "score": 0.9, "document_id": 1, "document": "policy.pdf", "theme": "HR", "page": 2, "section": None}]


class FakeEmbedder:
    def embed(self, texts):
        return [[0.0] * 1024 for _ in texts]


class MemoryAudit:
    def __init__(self):
        self.records = []

    def record(self, entry_point, user_name, action, parameters, result, duration_ms):
        self.records.append({"entry_point": entry_point, "user": user_name, "action": action, "parameters": parameters, "result": result})


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class RunningServer:
    """Runs an ASGI application with uvicorn in a thread, on a free local port."""

    def __init__(self, app):
        import uvicorn
        self.port = free_port()
        self.base = "http://127.0.0.1:{}".format(self.port)
        self._server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="warning", lifespan="on"))
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    def __enter__(self):
        self._thread.start()
        deadline = time.time() + 20
        while not self._server.started:
            if time.time() > deadline:
                raise RuntimeError("the test server did not start")
            time.sleep(0.05)
        return self

    def __exit__(self, *exc):
        self._server.should_exit = True
        self._thread.join(10)


def http(method, url, token=None, body=None, headers=None):
    """Returns (status, parsed JSON or text)."""
    headers = dict(headers or {})
    if token:
        headers["Authorization"] = "Bearer " + token
    data = body
    if isinstance(body, (dict, list)):
        data = json.dumps(body).encode()
        headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=60) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        with error:
            status, raw = error.code, error.read()
    text = raw.decode("utf-8", errors="replace")
    try:
        return status, json.loads(text) if text else None
    except ValueError:
        return status, text


def mcp_call(base, token, method, params=None):
    """One JSON-RPC request to the stateless MCP endpoint. Returns (HTTP status, JSON-RPC message)."""
    return http("POST", base + "/mcp/", token, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
                {"Accept": "application/json, text/event-stream"})


def tool_result(response):
    """(is_error, parsed result or error text) of a tools/call answer."""
    result = response["result"]
    text = result["content"][0]["text"]
    if result.get("isError"):
        return True, text
    return False, json.loads(text)


def multipart(fields, files):
    """Body and content type of a multipart/form-data request. files: {name: (file_name, bytes)}."""
    boundary = "----local-models-test-boundary"
    parts = []
    for name, value in fields.items():
        parts.append('--{}\r\nContent-Disposition: form-data; name="{}"\r\n\r\n{}\r\n'.format(boundary, name, value).encode())
    for name, (file_name, data) in files.items():
        parts.append('--{}\r\nContent-Disposition: form-data; name="{}"; filename="{}"\r\nContent-Type: application/octet-stream\r\n\r\n'
                     .format(boundary, name, file_name).encode() + data + b"\r\n")
    parts.append("--{}--\r\n".format(boundary).encode())
    return b"".join(parts), "multipart/form-data; boundary=" + boundary
