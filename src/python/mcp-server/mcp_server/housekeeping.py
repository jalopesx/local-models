"""Housekeeping: deletes the audit records older than the retention, every day at a fixed time."""

import datetime
import threading
import time

from .audit import log


class Housekeeping:

    def __init__(self, store, audit, retention_days=30, daily_at="03:00"):
        self._store = store
        self._audit = audit
        self._retention = retention_days
        hour, minute = (int(x) for x in daily_at.split(":"))
        self._time = datetime.time(hour, minute)

    @classmethod
    def from_config(cls, config, store, audit):
        return cls(store, audit, int(config.get("housekeeping.audit-retention-days", 30)), str(config.get("housekeeping.daily-at", "03:00")))

    def run_once(self):
        started = time.monotonic()
        deleted = self._store.delete_audit_records_older_than(self._retention)
        self._audit.record("system", None, "housekeeping", {"audit_retention_days": self._retention}, "deleted {} audit records".format(deleted),
                           int((time.monotonic() - started) * 1000))
        return deleted

    def seconds_until_next_run(self, now=None):
        now = now or datetime.datetime.now()
        next_run = datetime.datetime.combine(now.date(), self._time)
        if next_run <= now:
            next_run += datetime.timedelta(days=1)
        return (next_run - now).total_seconds()

    def run_forever(self, stop):
        while not stop.wait(self.seconds_until_next_run()):
            try:
                self.run_once()
            except Exception as error:
                log("error", "housekeeping failed", error=str(error))

    def start(self, stop):
        thread = threading.Thread(target=self.run_forever, args=(stop,), name="housekeeping", daemon=True)
        thread.start()
        return thread
