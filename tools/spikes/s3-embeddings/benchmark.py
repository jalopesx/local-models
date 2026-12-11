"""Spike S3: bge-m3 embedding throughput on CPU with Text Embeddings Inference (TEI).

Measures: time to embed ~100 chunks of ~500 tokens (a 40-page document) and single-query latency.
Throwaway code. Usage: python benchmark.py [http://localhost:8090]
"""

import json
import random
import statistics
import sys
import time
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8090"
WORDS = ("the employee policy allowance procedure calibration quality supplier audit training record remote work equipment "
         "o colaborador política subsídio procedimento calibração qualidade fornecedor auditoria formação registo trabalho remoto equipamento").split()


def embed(texts):
    body = json.dumps({"inputs": texts, "truncate": True}).encode()
    request = urllib.request.Request(BASE + "/embed", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.loads(response.read())


def chunk(rng, words=380):
    return " ".join(rng.choice(WORDS) for _ in range(words)) + "."


def main():
    rng = random.Random(7)
    chunks = [chunk(rng) for _ in range(100)]
    vectors = embed(["warm-up"])
    print(f"dimensions: {len(vectors[0])}")

    for batch_size in (8, 16):
        start = time.perf_counter()
        for i in range(0, len(chunks), batch_size):
            embed(chunks[i:i + batch_size])
        elapsed = time.perf_counter() - start
        print(f"100 chunks (~500 tokens each), batch {batch_size}: {elapsed:.1f} s ({len(chunks) / elapsed:.2f} chunks/s)")

    latencies = []
    for question in ["How much is the monthly remote work allowance?", "Qual é o procedimento de calibração dos equipamentos?"] * 5:
        start = time.perf_counter()
        embed([question])
        latencies.append(time.perf_counter() - start)
    print(f"query latency: median {statistics.median(latencies) * 1000:.0f} ms, max {max(latencies) * 1000:.0f} ms")


main()
