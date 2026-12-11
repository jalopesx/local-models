"""Client of the embedding-server (Text Embeddings Inference, BAAI/bge-m3, 1024 dimensions)."""

import json
import urllib.request

DIMENSIONS = 1024


class EmbeddingError(Exception):
    pass


class EmbeddingClient:

    def __init__(self, url, batch_size=16, timeout_seconds=300):
        self._url = url.rstrip("/") + "/embed"
        self._batch_size = max(1, batch_size)
        self._timeout = timeout_seconds
        # The embedding-server is inside the cluster: never through a proxy.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    @classmethod
    def from_config(cls, config):
        return cls(config.require("embedding.url"), int(config.get("embedding.batch-size", 16)), int(config.get("embedding.timeout-seconds", 300)))

    def embed(self, texts):
        vectors = []
        for start in range(0, len(texts), self._batch_size):
            vectors.extend(self._request(texts[start:start + self._batch_size]))
        return vectors

    def _request(self, texts):
        body = json.dumps({"inputs": texts, "truncate": True, "normalize": True}).encode()
        request = urllib.request.Request(self._url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                vectors = json.loads(response.read())
        except Exception as error:
            raise EmbeddingError("the embedding-server did not answer: " + str(error))
        if len(vectors) != len(texts) or any(len(v) != DIMENSIONS for v in vectors):
            raise EmbeddingError("unexpected answer from the embedding-server")
        return vectors


def to_pgvector(vector):
    """Text form of a vector, cast to the vector type in SQL (%s::vector)."""
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"
