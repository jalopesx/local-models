"""Audit log: every MCP call and administration request, in mcp_audit_log and on stdout (JSON lines)."""

import datetime
import json
import sys
import threading

MAX_TEXT = 2000


def _shorten(value):
    """Keeps the audit record small: long strings are cut (the length is kept)."""
    if isinstance(value, str) and len(value) > MAX_TEXT:
        return value[:MAX_TEXT] + "... ({} characters)".format(len(value))
    if isinstance(value, dict):
        return {k: _shorten(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_shorten(v) for v in value]
    return value


class AuditLog:

    def __init__(self, pool=None, stream=None):
        self._pool = pool
        self._stream = stream or sys.stdout
        self._lock = threading.Lock()

    def record(self, entry_point, user_name, action, parameters, result, duration_ms):
        parameters = _shorten(parameters or {})
        line = {"timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(), "type": "audit", "entry_point": entry_point,
                "user": user_name, "action": action, "parameters": parameters, "result": result, "duration_ms": duration_ms}
        with self._lock:
            self._stream.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
            self._stream.flush()
        if self._pool is None:
            return
        try:
            with self._pool.connection() as conn:
                conn.execute("INSERT INTO mcp_audit_log (entry_point, user_name, action, parameters, result, duration_ms) VALUES (%s, %s, %s, %s, %s, %s)",
                             (entry_point, user_name, action, json.dumps(parameters, ensure_ascii=False, default=str), result[:1000], duration_ms))
        except Exception as error:  # the stdout line above is still there
            log("error", "audit record not stored in the database", error=str(error))


def log(level, message, **fields):
    """Operational log line (JSON) on stdout."""
    line = {"timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(), "type": "log", "level": level, "message": message}
    line.update(fields)
    sys.stdout.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
    sys.stdout.flush()
