"""Starts the mcp-server: python -m mcp_server (configuration in MCP_CONFIG, password in KNOWLEDGE_DB_PASSWORD)."""

import uvicorn

from . import db
from .app import Services, create_app
from .audit import AuditLog, log
from .auth import TokenValidator
from .code_folder import CodeFolder
from .config import Config
from .embeddings import EmbeddingClient
from .extraction import Extractor
from .housekeeping import Housekeeping
from .ingestion import IngestionWorker
from .knowledge import KnowledgeStore
from .web_reader import WebReader


def build(config):
    pool = db.create_pool(config.database_conninfo(), int(config.get("database.pool-size", 5)))
    db.migrate(pool)
    audit = AuditLog(pool)
    store = KnowledgeStore(pool)
    embedder = EmbeddingClient.from_config(config)
    services = Services(
        store=store, validator=TokenValidator.from_config(config), audit=audit, code_folder=CodeFolder(config.require("code-folder")),
        embedder=embedder, reader=WebReader.from_config(config), pool=pool,
        search_top_k=int(config.get("search.top-k", 5)), max_top_k=int(config.get("search.max-top-k", 20)),
        max_upload_bytes=int(float(config.get("upload.max-size-mb", 20)) * 1024 * 1024),
        formats=tuple(config.get("upload.formats", ["pdf", "docx", "txt", "md", "html"])))
    services.background = [IngestionWorker.from_config(config, store, Extractor.from_config(config), embedder, audit),
                           Housekeeping.from_config(config, store, audit)]
    return services


def main():
    config = Config.load()
    app = create_app(build(config))
    log("info", "mcp-server starting", port=int(config.get("server.port", 5000)))
    uvicorn.run(app, host=config.get("server.host", "0.0.0.0"), port=int(config.get("server.port", 5000)), access_log=False)


if __name__ == "__main__":
    main()
