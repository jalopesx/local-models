"""Background ingestion: extract, OCR, chunk, embed and store the documents waiting to be processed."""

import threading
import time

from .audit import log
from .chunking import chunk_blocks
from .extraction import CONTENT_TYPES
from .knowledge import DocumentFailed

FORMATS_BY_CONTENT_TYPE = {v: k for k, v in CONTENT_TYPES.items()}


class IngestionWorker:

    def __init__(self, store, extractor, embedder, audit, size_tokens=500, overlap_tokens=50, poll_seconds=5):
        self._store = store
        self._extractor = extractor
        self._embedder = embedder
        self._audit = audit
        self._size = size_tokens
        self._overlap = overlap_tokens
        self._poll = poll_seconds

    @classmethod
    def from_config(cls, config, store, extractor, embedder, audit):
        return cls(store, extractor, embedder, audit, int(config.get("chunking.size-tokens", 500)), int(config.get("chunking.overlap-tokens", 50)),
                   float(config.get("ingestion.poll-seconds", 5)))

    def handle(self, document, content):
        fmt = FORMATS_BY_CONTENT_TYPE[document["content_type"]]
        chunks = chunk_blocks(self._extractor.extract(fmt, content), self._size, self._overlap)
        vectors = self._embedder.embed([c.text for c in chunks])
        return list(zip(chunks, vectors))

    def run_once(self):
        """Processes one waiting document. Returns its id, or None when nothing waits."""
        started = time.monotonic()
        try:
            document_id = self._store.process_next(self.handle)
        except DocumentFailed as failure:
            self._audit.record("system", None, "ingest_document", {"document_id": failure.document_id}, "error: " + str(failure), _ms(started))
            return failure.document_id
        if document_id is not None:
            self._audit.record("system", None, "ingest_document", {"document_id": document_id}, "ready", _ms(started))
        return document_id

    def run_forever(self, stop):
        log("info", "ingestion worker started")
        while not stop.is_set():
            try:
                if self.run_once() is not None:
                    continue  # more documents may be waiting
            except Exception as error:  # database unavailable: try again later
                log("error", "ingestion worker error", error=str(error))
            stop.wait(self._poll)

    def start(self, stop):
        thread = threading.Thread(target=self.run_forever, args=(stop,), name="ingestion", daemon=True)
        thread.start()
        return thread


def _ms(started):
    return int((time.monotonic() - started) * 1000)
