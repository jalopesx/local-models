<!-- Cover page -->

![BrainPlay Solutions](../../logos/logo-brainplaysolutions.png)

# Local Models — Phase P0 Technical Spikes Report

**Document:** Technical Spikes Report (phase P0)
**Version:** 0.1
**Date:** 2026-12-11
**Status:** S2, S3, S4, S5 done (go); S1 waiting for Kubernetes to be enabled

<div style="page-break-after: always;"></div>

## 1. Summary

| Spike | Question | Result |
|---|---|---|
| S1 Calico on Docker Desktop | Can Calico enforce network policies on Docker Desktop Kubernetes? | **Not run.** Kubernetes is not enabled in Docker Desktop on this PC (no `kubectl` context). |
| S2 Java stack on JDK 26 | Spring Boot, OIDC login with Keycloak, MCP Java SDK, Flyway, Kubernetes client, JUnit 5 | **Go** |
| S3 Embeddings on CPU | `bge-m3` throughput with Text Embeddings Inference | **Go**, with a memory note |
| S4 OCR | Tesseract `por+eng` quality and time | **Go**, with one thread per worker |
| S5 MCP Python SDK | Streamable HTTP, `readOnlyHint`, REST route on the same app, token check | **Go**, on SDK 2.x (API changed) |

The spike code is in `tools/spikes/` (throwaway code, not part of the product build). Test credentials were generated locally in `spike.env` files, which are ignored by Git.

## 2. Environment

| Item | Value |
|---|---|
| CPU / RAM | Intel Core i7-14700F (20 cores, 28 threads), 32 GB |
| GPU | NVIDIA GeForce RTX 5060 Ti, 16 GB |
| Docker | Engine 29.8.0. Docker Desktop allocates **4 CPUs** and about 23.5 GB of RAM to its VM. |
| Java / Maven | JDK 26.0.1, Maven 3.9.16 |
| Python | 3.15 on the host; the spikes use the `python:3.12-slim-trixie` image |
| Node.js | **Not installed** (required from phase P6) |
| Kubernetes | **Not enabled** in Docker Desktop |

## 3. S2 — Java stack on JDK 26

Spike: `tools/spikes/s2-java-stack/`. A Spring Boot application run on JDK 26, with Keycloak 26.6.3, PostgreSQL 17 and the S5 MCP server in containers.

| Check | Result |
|---|---|
| Build on JDK 26 (`release 26`) with Spring Boot **4.2.0** | OK. The application starts in about 2 s. |
| JUnit 5 test (`spring-boot-starter-test`) | OK |
| OIDC login against Keycloak (authorisation code; the client requires PKCE S256) | OK. Spring Security sends PKCE for the confidential client without extra configuration. |
| Realm roles mapped to Spring authorities | OK: `administrator` gets `ROLE_administrator` and `ROLE_user` (composite role); `user` gets only `ROLE_user`. |
| Endpoint restricted to `administrator` | OK: 200 for the administrator, 403 for the user. |
| Realm import with values from environment variables (client secret, passwords) | OK. Confirms the "first administrator from a Kubernetes Secret" approach. |
| Flyway 13 migration on PostgreSQL 17 | OK |
| MCP Java SDK **2.2.1** client (streamable HTTP, bearer header) against the Python server | OK: `tools/list` returns `readOnlyHint` true / false; `tools/call` works. |
| Kubernetes Java client **28.0.0** | Loads and creates a client on JDK 26. Calls against a cluster are not tested (no cluster). |

Findings for the implementation:
- The authenticated principal name is the Keycloak user id. Set `user-name-attribute: preferred_username`, so that audit logs and conversations store the user name.
- Realm roles must be added to the ID token with a protocol mapper (included in the spike realm).

## 4. S3 — Embeddings on CPU

Spike: `tools/spikes/s3-embeddings/`. Text Embeddings Inference `cpu-1.10.1` with `BAAI/bge-m3`.

| Measure | Result | Criterion |
|---|---|---|
| Vector size | 1024 | 1024 |
| 100 chunks of about 500 tokens (a 40-page document) | 89 – 93 s | under 2 minutes ✓ |
| Single query | median 48 ms, max 53 ms | under 1 s ✓ |
| Memory used by the container | **about 10 GB** | — |

Findings:
- Throughput is limited by the **4 CPUs** that Docker Desktop gives its VM, not by the PC. Raising the Docker Desktop CPU limit (for example to 12) should speed up ingestion in proportion.
- TEI on CPU accepts at most 8 requests per batch (it forces `max_batch_requests=8`).
- The memory use (about 10 GB) must be limited in the Kubernetes manifest (memory limit and a lower `--max-batch-tokens`) and checked again in P2.
- The first start downloaded about 2.3 GB of model files into `%USERPROFILE%\.cache\huggingface\hub`. P2 must preload them; the server then runs offline.

## 5. S4 — OCR

Spike: `tools/spikes/s4-ocr/`. Tesseract 5.5.0 with `por` and `eng`, on a generated 40-page image-only PDF (text rendered at 200 dpi, slightly rotated and blurred), OCR at 300 dpi.

| Measure | Result | Criterion |
|---|---|---|
| Time per page, one process | 0.8 s | — |
| 40 pages, 4 parallel workers, `OMP_THREAD_LIMIT=1` | **9 s** | 5 minutes or less ✓ |
| Text similarity with the original (Portuguese and English, accents included) | mean 1.000, minimum 0.997 | readable text ✓ |

Findings:
- **Thread over-subscription.** A first run with 4 parallel workers and Tesseract's default threading kept the 4 CPUs at 100 % for more than 10 minutes without finishing: each Tesseract process starts its own threads. The ingestion worker must set `OMP_THREAD_LIMIT=1` and size its worker pool to the CPUs available.
- PyMuPDF must not be shared across forked processes; the worker pool uses the `spawn` start method.
- The test pages are clean and generated; real scans (skewed, stained, low resolution) will give lower quality. A small set of real scanned documents should be checked in P4b.
- The generated image-only PDF was 155 MB for 40 pages. Real scanned PDFs are often compressed much better, but some will exceed the 20 MB upload limit; the error message must say so clearly.

## 6. S5 — MCP Python SDK

Spike: `tools/spikes/s5-mcp-python/`. MCP Python SDK **2.3.0**.

| Check | Result |
|---|---|
| Streamable HTTP endpoint mounted at `/mcp` in a Starlette application | OK |
| Tool annotations `readOnlyHint: true` (`search_knowledge`) and `false` (`write_file`) seen by the client | OK (Python and Java clients) |
| REST route (`/admin/api/ping`) on the same application | OK |
| Bearer token checked on every request (MCP and REST); missing token → 401 | OK |

Findings:
- **SDK 2.x changed its API.** `FastMCP` is now `MCPServer` (`mcp.server.mcpserver`); the client transport is `streamable_http_client`, which takes an `httpx2.AsyncClient`; Python attributes are in snake case (`read_only_hint`), while the JSON on the wire keeps camel case (`readOnlyHint`). Examples written for SDK 1.x no longer work. The version must be pinned in `requirements.txt`.
- Tools that return a dictionary come back as text content (JSON); the `web-server` must parse it.

## 7. S1 — Calico on Docker Desktop

Not run: Kubernetes is not enabled in Docker Desktop on this PC (`kubectl` has no context). The previous deployment manual assumes Docker Desktop Kubernetes in **kubeadm** mode.

To run S1:
1. Docker Desktop → Settings → Kubernetes → *Enable Kubernetes*, provisioning method **kubeadm**.
2. Then the spike installs the `tigera-operator` Helm chart and checks that a deny-all policy blocks traffic between two test pods. Installing a network plugin changes the cluster's networking. If the test fails, the cluster can be reset from Docker Desktop (*Reset Kubernetes cluster*), which deletes all workloads in it.

## 8. Recommendations

1. Pin the versions validated here: Spring Boot 4.2.0, MCP Java SDK 2.2.1, MCP Python SDK 2.3.0, Kubernetes Java client 28.0.0, Flyway 13, Keycloak 26.6.3, TEI `cpu-1.10.1`.
2. Raise the CPUs allocated to Docker Desktop (embeddings and OCR scale with them), and set `OMP_THREAD_LIMIT=1` in the OCR workers.
3. Install Node.js (LTS) before phase P6.
4. Enable Kubernetes (kubeadm) and run S1 before phase P7. Phases P1 to P3 also need the cluster.

*This document belongs to BrainPlay Solutions and all information included is strictly confidential all rights reserved, no part of this publication may be produced, stored in a retrieval system, or transmitted in any form or by any means electronic, mechanical photocopying or otherwise.*
