"""The mcp-server application: MCP endpoint (/mcp), administration API (/admin/api) and health checks."""

import contextlib
import threading
from dataclasses import dataclass, field

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from .admin_api import AdminApi
from .auth import AuthMiddleware
from .tools import create_mcp_server


@dataclass
class Services:
    store: object
    validator: object
    audit: object
    code_folder: object
    embedder: object
    reader: object
    pool: object = None
    search_top_k: int = 5
    max_top_k: int = 20
    max_upload_bytes: int = 20 * 1024 * 1024
    formats: tuple = ("pdf", "docx", "txt", "md", "html")
    background: list = field(default_factory=list)  # objects with start(stop_event)


def create_app(services):
    mcp = create_mcp_server(services)
    stop = threading.Event()

    @contextlib.asynccontextmanager
    async def lifespan(app):
        for task in services.background:
            task.start(stop)
        async with mcp.session_manager.run():
            yield
        stop.set()

    async def health(request):
        return JSONResponse({"status": "ok"})

    async def ready(request):
        if services.pool is not None:
            try:
                await run_in_threadpool(_check_database, services.pool)
            except Exception as error:
                return JSONResponse({"status": "unavailable", "error": str(error)}, status_code=503)
        return JSONResponse({"status": "ready"})

    app = Starlette(routes=[
        Route("/health", health),
        Route("/health/ready", ready),
        Mount("/admin/api", routes=AdminApi(services).routes()),
        # Stateless streamable HTTP with JSON answers: every call carries the user's token.
        Mount("/mcp", app=mcp.streamable_http_app(streamable_http_path="/", stateless_http=True, json_response=True, host="0.0.0.0")),
    ], lifespan=lifespan)
    return AuthMiddleware(app, services.validator, services.audit)


def _check_database(pool):
    with pool.connection(timeout=5) as conn:
        conn.execute("SELECT 1")
