"""Spike S5: MCP Python SDK.

Checks that one application can expose:
- an MCP endpoint (streamable HTTP) with a read-only tool and a non-read-only tool (readOnlyHint),
- a REST administration route on the same server,
- a bearer-token check on every request (here a fixed test token; Keycloak JWT validation in the real server).
Throwaway code: not production code.
"""

import contextlib
import os

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

TEST_TOKEN = os.environ.get("SPIKE_TOKEN", "spike-token")

mcp = MCPServer("spike-mcp")


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def search_knowledge(query: str, themes: list[str] | None = None) -> dict:
    """Search the knowledge base (fake data)."""
    return {"query": query, "themes": themes or [], "chunks": [{"text": "A monthly allowance of 35 EUR.", "document": "HR Policy 2026.pdf", "page": 12}]}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
def write_file(filename: str, content: str) -> dict:
    """Write a file in the code folder (fake: nothing is written)."""
    return {"filename": filename, "bytes": len(content.encode("utf-8")), "written": False}


async def admin_ping(request):
    return JSONResponse({"admin": "ok", "user": request.state.user})


class BearerAuth(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        header = request.headers.get("authorization", "")
        if header != f"Bearer {TEST_TOKEN}":
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        request.state.user = "spike-user"
        return await call_next(request)


@contextlib.asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield


app = Starlette(
    routes=[
        Route("/admin/api/ping", admin_ping),
        Mount("/mcp", app=mcp.streamable_http_app(streamable_http_path="/", stateless_http=True, json_response=True, host="0.0.0.0")),
    ],
    lifespan=lifespan,
)
app.add_middleware(BearerAuth)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
