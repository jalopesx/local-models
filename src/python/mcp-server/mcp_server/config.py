"""Configuration: config.yaml (path in MCP_CONFIG) plus secrets from the environment."""

import os

import yaml

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.yaml")


class Config:
    """Read-only access to the configuration with dotted keys, for example get("upload.max-size-mb")."""

    def __init__(self, values):
        self._values = values

    @classmethod
    def load(cls, path=None):
        with open(path or os.environ.get("MCP_CONFIG", DEFAULT_PATH), encoding="utf-8") as f:
            return cls(yaml.safe_load(f) or {})

    def get(self, key, default=None):
        value = self._values
        for part in key.split("."):
            if not isinstance(value, dict) or part not in value:
                return default
            value = value[part]
        return value

    def require(self, key):
        value = self.get(key)
        if value is None:
            raise ValueError("missing configuration value: " + key)
        return value

    def database_conninfo(self):
        password = os.environ.get("KNOWLEDGE_DB_PASSWORD")
        if not password:
            raise ValueError("missing environment variable KNOWLEDGE_DB_PASSWORD")
        return {
            "host": self.require("database.host"),
            "port": int(self.get("database.port", 5432)),
            "dbname": self.require("database.name"),
            "user": self.require("database.user"),
            "password": password,
            "application_name": "mcp-server",
        }
