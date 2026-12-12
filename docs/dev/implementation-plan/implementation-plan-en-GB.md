<!-- Cover page -->

![BrainPlay Solutions](../../logos/logo-brainplaysolutions.png)

# Local Models — Implementation Plan

**Document:** Implementation Plan
**Version:** 0.2
**Date:** 2026-12-11
**Status:** Approved — phases P0 (report: `docs/dev/spikes/spikes-p0-en-GB.md`) and P1 complete; P2 complete (the `llm-server` on the GPU in Kubernetes followed with issue #9); P3 complete except applying the firewall rule on the development PC (issue #11); P4 complete; P5 complete; P6 complete.

<div style="page-break-after: always;"></div>

## 1. Purpose

This plan orders the implementation of the architecture described in `docs/dev/architecture/architecture-en-GB.md` and of the selected usability design (A + C) described in `docs/dev/usability/web-server-prototypes/web-server-prototypes-en-GB.md`. It defines phases, deliverables, tests, acceptance criteria and dependencies.

## 2. Working Rules (from `AGENTS.md`)

- **One feature branch per phase or sub-phase**, named `<short-name>_cc`, created from an up-to-date `main`. Each one is merged through a pull request before dependent work starts.
- **Tests for every new feature.** The code must compile and **all** tests must pass before a merge is proposed, and `spotless:check` must pass for Java.
- **Configuration** goes in `.yaml` / `.properties` files. Infrastructure is delivered both as raw manifests (`src/<image-name>/k8s/`) and as a Helm chart (`src/<image-name>/helm/`).
- **Documentation:** the Kubernetes deployment manual (`docs/dev/k8s-deployment/`) is updated in every phase that changes the deployment. Manuals are written in `pt-PT` and `en-GB`.
- **Browser testing** is done only by the `custom-qa-tester`, with its reports in `docs/qa/`.
- **Before any `mvn clean`**, check that `target/` contains no links.

## 3. Phase Overview

```mermaid
flowchart LR
    P0["P0 Technical spikes"] --> P1["P1 vector-db-server"]
    P0 --> P2["P2 Models offline<br/>embedding-server, llm-server"]
    P0 --> P3["P3 auth-server"]
    P1 --> P4["P4 mcp-server"]
    P2 --> P4
    P3 --> P4
    P1 --> P5["P5 web-server back end"]
    P3 --> P5
    P4 --> P5
    P5 --> P6["P6 web-server front end"]
    P0 --> P7["P7 Network policies"]
    P6 --> P8["P8 Integration, QA, deployment"]
    P7 --> P8
    P8 --> P9["P9 Manuals and PDF export"]
```

| Phase | Branch | Size | Can run in parallel with |
|---|---|---|---|
| P0 Technical spikes | `spikes_cc` | S | — |
| P1 `vector-db-server` | `vector-db-server_cc` | S | P2, P3, P7 |
| P2 Offline models: `embedding-server`, `llm-server` | `offline-models_cc` | S | P1, P3, P7 |
| P3 `auth-server` (Keycloak) | `auth-server_cc` | M | P1, P2, P7 |
| P4 `mcp-server` rewrite (4a–4c) | `mcp-core_cc`, `mcp-knowledge_cc`, `mcp-read-url_cc` | L | P6 skeleton |
| P5 `web-server` back end (5a–5d) | `web-core_cc`, `web-chat_cc`, `web-admin_cc`, `web-backup_cc` | L | P6 (against mocks) |
| P6 `web-server` front end | `web-ui_cc` | L | P5 (against mocks) |
| P7 Network policies (not enforced on Docker Desktop) | `network-policies_cc` | S | P1, P2, P3 |
| P8 Integration, QA, deployment | `integration_cc` | M | — |
| P9 Manuals and PDF export | `manuals_cc` | M | (PDF export can start any time) |

Size: S = up to 2 days, M = 3 to 5 days, L = more than 5 days (indicative, for one developer).

## 4. Phases

### P0 — Technical spikes

Goal: remove the main technical uncertainties before building on them. Spikes run in a disposable environment and produce a short report in `docs/dev/spikes/` (no production code).

| Spike | Question to answer | Go / no-go criterion |
|---|---|---|
| S1 Calico on Docker Desktop | Can Calico be installed with the `tigera-operator` Helm chart on Docker Desktop Kubernetes (kubeadm mode) and enforce a deny-all policy? | A pod cannot reach another pod after a deny policy; GPU workloads still start. If no-go: decide between another Kubernetes distribution (for example k3s with Calico) and running without enforced policies. |
| S2 Java stack on JDK 26 | Do Spring Boot (4.x), Spring Security OAuth2 client, the MCP Java SDK, Flyway and the Kubernetes Java client run on JDK 26? | Hello-world app: OIDC login against Keycloak, MCP `tools/list` against a sample server. |
| S3 Embeddings on CPU | `bge-m3` throughput on CPU with Text Embeddings Inference | Time to embed a 40-page document (about 100 chunks) under 2 minutes; query embedding under 1 second. |
| S4 OCR | Tesseract `por+eng` quality and time on a sample of scanned PDFs | Readable text; about 40 pages processed in 5 minutes or less. |
| S5 MCP Python SDK | Streamable HTTP server with two tool types (`readOnlyHint` true / false), custom authentication on requests, plus REST routes on the same app | Working sample called from the S2 client. |

### P1 — `vector-db-server`

Deliverables:
- **Workload:** a `pgvector/pgvector` StatefulSet with a persistent volume claim, as a `ClusterIP` Service, delivered as manifests and a Helm chart.
- **Init SQL in `config/`:** creates the databases `knowledge`, `webapp` and `keycloak`; the users `mcp`, `webapp`, `keycloak`, `backup` (read-only) and `restore`; enables the `vector` extension in `knowledge`; and sets `REVOKE CONNECT … FROM PUBLIC` and `pg_hba` rules.
- **Secrets:** one Kubernetes Secret per database user. Values are not stored in Git; the manual explains how to create them.

Tests:
- Manifest tests, extending `src/k8s/python/tests/test_k8s_manifests.py`.
- An integration test against a disposable container:
  - each user can only connect to its own database;
  - `backup` can read all databases and cannot write;
  - the `vector` extension is available.

Acceptance: deployed in the cluster; data survives a pod deletion.

Done (branch `vector-db-server_cc`): PostgreSQL 18 + pgvector 1.0.0; integration test `src/vector-db-server/python/tests/itest_vector_db.py`; Secrets created by `src/vector-db-server/bin-external/create-vector-db-secrets.ps1`; a `template_vector` template database lets the `restore` user recreate `knowledge` with the `vector` extension (needed in P5d).

### P2 — Offline models: `embedding-server` and `llm-server`

Deliverables:
- **Model preload:** a script in `src/<image-name>/bin-external/` that downloads `Qwen/Qwen3-14B-AWQ` and `BAAI/bge-m3` into the host cache folder.
- **`embedding-server`:** Text Embeddings Inference (CPU image), running offline from the cache, exposed as `ClusterIP`.
- **`llm-server`:** changed to `ClusterIP`, with `HF_HUB_OFFLINE=1`.
- **Console chat apps:** the documentation explains how to reach the model with `kubectl port-forward`.

Tests:
- Manifest tests.
- A smoke script that calls `/v1/embeddings` and `/v1/models` through a port-forward.

Acceptance: both servers start with no internet access; embedding a sentence returns 1024 values.

Done (branch `offline-models_cc`): images pinned (`vllm/vllm-openai:v0.34.0`, TEI `cpu-1.10.1`); model cache mounted read-only with `HF_HUB_OFFLINE=1`; both servers checked in containers with no network (`docker run --network none`); the `embedding-server` checked in the cluster with `smoke-test-llm-server / smoke-test-embedding-server`. The embedding-server needs about 12 GiB of RAM.

Issue #9 (fixed after P6): the NVIDIA device plugin finds no GPU on Docker Desktop, because its Kubernetes starts every pod with `runc` (also with `"default-runtime": "nvidia"`, which was tried). The `llm-server` now mounts the WSL 2 GPU (`/dev/dxg`, `/usr/lib/wsl`) in a privileged container (decision D27); it loads the model in about 4 minutes and answers with tool calls in the cluster.

### P3 — `auth-server` (Keycloak)

Deliverables:
- **Workload:** a Keycloak Deployment using the `keycloak` database, delivered as manifests and a Helm chart.
- **Realm `local-models` in `config/`:**
  - roles `user` and `administrator` (composite, including `user`);
  - client `web-server` (confidential, authorisation code + PKCE);
  - password policy, brute-force protection and a 30-day event expiration;
  - the first administrator, filled from a Secret, with a temporary password.
- **BrainPlay login theme:** logo, colours, fonts, English.
- **Access:** exposed on localhost for the login pages; the admin console is restricted.

Tests:
- Manifest tests.
- A realm import test in a disposable Keycloak: roles, client and first administrator exist, and the administrator must change the password at first login.

Acceptance: an administrator can sign in, change the password and create a `user`.

Done (branch `auth-server_cc`): image `auth-server:1.0` (Keycloak 26.6.3 with the realm and the theme baked in); Secrets created by `src/auth-server/bin-external/create-auth-server-secrets.ps1`; integration test `src/auth-server/python/tests/itest_auth_server.py` covers the realm import, the theme and the acceptance flow (sign in with the temporary password, change it, create a user who gets the `user` role); deployed in the cluster with Helm (realm imported once, skipped on restart). Docker Desktop publishes the `LoadBalancer` port 8180 on all interfaces: a Windows Firewall rule (`src/k8s/bin-external/block-published-ports.ps1`, run once as administrator) blocks it from the network (decision D20). Not yet applied on the development PC: issue #11.

### P4 — `mcp-server` rewrite

Replaces the current Flask server, keeping the code-folder tools (with `write_file` replacing `generate_code`). Python, official MCP SDK, Tesseract (`por+eng`) in the image.

**P4a — Core** (`mcp-core_cc`):
- **Application skeleton:** `config.yaml`, the MCP endpoint `/mcp` and the administration API `/admin/api` in one application.
- **Authentication:** the user's access token is validated against the Keycloak keys (signature, issuer, audience), and the user name and roles are extracted from it.
- **Audit log:** `knowledge` schema managed with migrations, `mcp_audit_log` table, JSON logs on stdout.
- **Housekeeping:** a scheduled task deletes audit records older than 30 days (configurable).
- **Code-folder tools:**
  - `list_files`, `read_file` and `write_file`;
  - every path is resolved and must stay inside `CODE_FOLDER` (no `..`, no absolute paths);
  - `write_file` is declared with `readOnlyHint: false`.

**P4b — Knowledge** (`mcp-knowledge_cc`):
- **Data:** tables `themes`, `documents` and `chunks` (`vector(1024)`, HNSW index).
- **Administration API:** themes CRUD and document upload, list, status and removal. Changes require the `administrator` role.
- **Upload checks:** size (20 MB), format, and duplicate detection (theme + SHA-256).
- **Ingestion worker:**
  - picks pending documents with `FOR UPDATE SKIP LOCKED`;
  - extracts text from PDF, DOCX, HTML, TXT and MD, using OCR for pages without a text layer;
  - splits the text into chunks, requests embeddings in batches and stores them in one transaction;
  - sets the status to `ready`, or `error` with a message.
- **Tools:** `list_themes` and `search_knowledge` (theme filter, `top_k` cap, only `ready` documents).

**P4c — Web pages** (`mcp-read-url_cc`):
- **`read_url` fetching:** `http` / `https` only, timeout, size limit and at most 5 redirects.
- **Blocking:** addresses that resolve to private, loopback or cluster IP ranges are blocked, including after redirects.
- **Content:** text extraction with `trafilatura` (HTML and PDF), cut to the token budget, and wrapped in "untrusted content" markers.

Tests (Python `unittest`):
- **Authentication and permissions:** tokens are validated (expired, wrong audience, missing role); administration changes are refused for `user`.
- **Code folder:** paths that try to leave the folder are rejected.
- **Ingestion:** each format extracts text, including OCR on a small scanned sample, and chunking is correct. The embedding server is replaced by a fake.
- **Search:** results are filtered by theme and exclude documents that are not `ready`.
- **`read_url`:** fetching is tested against a local test server, including the blocking of private addresses and redirects.
- **Housekeeping:** old audit records are deleted.

Acceptance: from an MCP client, an administrator token can upload a document and `search_knowledge` finds it. A `user` token cannot upload. Every call appears in the audit log.

Done (one branch, `mcp-server_cc`, for P4a, P4b and P4c): package `src/mcp-server/python/mcp_server/`, image `mcp-server:2.0` (Python 3.12, Tesseract `por+eng`), ConfigMap `mcp-server-config`. Unit tests `src/mcp-server/python/tests/test_mcp_*.py` (fakes for the database and the embedding-server). Integration test `src/mcp-server/python/tests/itest_mcp_server.py`: real database and auth-server, users signed in with the authorisation code flow of the web-server client; covers the acceptance above, OCR, search by theme, a document in error, audit and housekeeping. In the cluster: keys read from the auth-server, a document embedded by the real `bge-m3` and found by search. Changes from the plan: the housekeeping runs at a fixed daily time (`housekeeping.daily-at`) instead of a cron expression; the number of pages read per message is a `web-server` setting, because only the `web-server` sees the messages.

### P5 — `web-server` back end

Spring Boot in the single Maven module (`src/web-server/java/main/org/jalopesx/web/…`), packaged as its own jar next to the console chat jar.

**P5a — Core** (`web-core_cc`):
- **Tests:** the existing Java tests move from JUnit 4 to JUnit 5 (Jupiter), in `pom.xml` and in `src/web-server/java/test`.
- **Build:** Maven configuration for Spring Boot.
- **Configuration and data:** `application.yaml`, `webapp` datasource with Flyway (`conversations`, `messages`, `message_sources`, `audit_log`, `backups`, `restores`).
- **Security:** OIDC login against Keycloak, session kept on the server (Backend-for-Frontend), CSRF protection, role mapping.
- **Audit and housekeeping:** audit service; housekeeping for conversations and audit records (30 days each, configurable).

**P5b — Chat** (`web-chat_cc`):
- **MCP client:** reads `tools/list` and converts the tools for vLLM.
- **Chat loop:** orchestration with tool calls (limit of 5 rounds), history token budget, and answers streamed with Server-Sent Events.
- **`read_url` check:** only addresses written by the user in the conversation are allowed.
- **Confirmation:** tools with `readOnlyHint: false` wait for the user's decision; unanswered requests expire after 10 minutes; only the owner of the conversation can answer.
- **Conversations:** a `user` sees their own; an `administrator` sees all.

**P5c — Administration** (`web-admin_cc`):
- **Knowledge proxy:** forwards themes and documents to the `mcp-server` administration API with the user's token.
- **Overview data:** for the control room.
- **Audit log query:** for administrators.

**P5d — Backups** (`web-backup_cc`):
- **Kubernetes access:** service account and `Role` (Jobs; restart of `auth-server` and `mcp-server`); fixed Job templates; image with the PostgreSQL client tools.
- **Backup:** creation and download as a streamed `.zip`.
- **Restore:**
  - takes a safety backup first;
  - switches maintenance mode on, runs the restore Job and restarts the services;
  - rebuilds the backups list from `backup.json` files.

Tests (JUnit 5):
- **Unit:** tool-call loop with a fake vLLM and a fake MCP server; `read_url` address check; confirmation flow (approve, reject, expire, other user); role checks on every endpoint; housekeeping; backup and restore orchestration with a fake Kubernetes client.
- **Integration:** with disposable PostgreSQL and Keycloak containers.

Acceptance: through the REST API, a user can have a full chat with knowledge search, a confirmed `write_file` and a blocked address that the user did not write.

Done (one branch, `web-server_cc`, instead of the four sub-branches): Spring Boot 4.2.0 in the single Maven module (`org.jalopesx.web`, executable jar `target/web-server/web-server.jar`, image `web-server:1.0`); Java tests moved to JUnit 5. Changes from the plan:
- **No MCP Java SDK and no JPA:** a small JSON-RPC client and `JdbcClient` (architecture D22).
- **API paths:** backups under `/api/admin/backups`, the knowledge proxy under `/api/knowledge/**`.
- **Integration tests:** the `webapp` database tests use Testcontainers (PostgreSQL, skipped without Docker); the Keycloak part is covered by `src/web-server/python/tests/itest_web_server.py`, which starts the whole stack with a scripted fake model and runs the acceptance through the REST API only. The backup and restore scripts are tested against a real vector-db-server by `src/web-server/python/tests/itest_backup_jobs.py`.
- **Restore:** maintenance mode starts before the safety backup (architecture D24); Jobs are created with `fieldValidation=Ignore` (D23).
- **In the cluster:** installed with Helm; the backup Job was run with the `web-server` service account and wrote the three dumps to `C:\work\local-models-backups`; a restore was not run in the cluster (it replaces all data) but is covered by the tests. The chat answers "model not available" until the `llm-server` runs in Kubernetes (issue #9).

### P6 — `web-server` front end

React (Vite) in `src/web-server/node/`, built by Maven with the Node.js installed on the PC (the build does not download Node.js) and packaged in the `web-server` jar. Styles in reusable CSS files based on the prototype tokens. Language `en-GB`.

Deliverables — the screens of the selected design:
- **Chat:**
  - AC1 chat with the context panel;
  - AC2 empty states;
  - AC3 errors;
  - A2 confirmation card.
- **Administration:**
  - A3 knowledge base;
  - AC4 overview;
  - conversations of all users;
  - A4 backups and restore;
  - B4 maintenance page.
- **Small screens:** breakpoints as in section 8.3 of the prototypes document (AC5).

Work can start against mock APIs while P5 is in progress.

Tests: component tests (Vitest + Testing Library), including role-based visibility, the confirmation card, and that status is never shown by colour alone. Accessibility checks with axe in the component tests.

Acceptance: all screens implemented as in the prototypes; keyboard navigation and focus ring on every interactive element.

**Done.** Changes from the plan:
- The *Users* entry of the rail opens the auth-server console (user management stays in Keycloak, decision D19), not a screen of its own.
- Added an audit log screen and `GET /api/admin/conversations` (summary per conversation), needed by the overview and the conversations screen.
- After a failed restore, administrators can restore again from the maintenance page (decision D26).
- Colour contrast is checked against the style guide, not by axe (jsdom has no layout); a test checks that every colour comes from the tokens.

### P7 — Network policies

Calico is not installed: spike S1 showed it cannot run on Docker Desktop Kubernetes, and policies are not enforced there (decision D5). The policies are still written, so that they take effect on a cluster with a policy-capable network plugin.

Deliverables:
- **Network policies** (manifests and a Helm chart):
  - default deny;
  - DNS allowed;
  - one allow rule per path in the architecture document (section 4);
  - `mcp-server` egress on 80/443, excluding private ranges;
  - no egress for `llm-server` and `embedding-server`.

Tests: manifest tests that check every path of the architecture has a rule, and that only the `mcp-server` has egress outside the cluster.

Acceptance: the policies apply without errors; the deployment manual states that they are not enforced on Docker Desktop.

### P8 — Integration, QA, deployment

Deliverables:
- Helm charts and raw manifests for all components, and an updated `deploy.bat`.
- Start order and readiness probes.
- The updated Kubernetes deployment manual.
- End-to-end test script (API level):
  - administrator login;
  - theme creation and document upload with OCR;
  - user chat with a citation;
  - `read_url`;
  - confirmed `write_file`;
  - backup and restore.
- A QA campaign by the `custom-qa-tester` in the browser against the prototypes, with its report in `docs/qa/`.

Acceptance: a clean installation on the PC following only the manual; the end-to-end script and the QA report pass.

### P9 — Manuals and PDF export

Deliverables:
- **End-user manual:** `docs/manuals/manual-end-user/…-pt-PT.md` and `…-en-GB.md`.
- **Administrator manual:** themes, documents, conversations, backups and restore, users in Keycloak; `pt-PT` and `en-GB`.
- **PDF export in the Maven build, with a Java library (no Pandoc or LaTeX):** every document under `docs/` (except `docs/logos` and `docs/external-documents`) is exported to `target/documentation`, with:
  - a cover page with the document name, the logo and the generation date;
  - the logo in the header of the following pages;
  - the image logo and the confidentiality disclaimer in the footer.

Tests: a build test checks that every eligible document produces a PDF.

## 5. Cross-cutting Concerns

| Concern | Approach |
|---|---|
| Secrets | Never in Git. The manual lists every Secret and the command to create it. |
| Logging | JSON lines on stdout in every server; audit tables as in the architecture. |
| Configuration | Shared values (upload size, audit retention) in one common ConfigMap. |
| Versioning | Container images tagged with the project version; no `latest` for images built locally. |
| Security review | Before P8 ends: review of the authentication, `read_url`, `write_file`, backup and restore paths. |

## 6. Risks to the Plan

| Risk | Mitigation |
|---|---|
| Calico does not work on Docker Desktop (S1: confirmed) | Decided: policies kept but not enforced on the development PC (decision D5). |
| Java libraries not ready for JDK 26 (S2) | Found in P0; fallback is to compile for the latest supported release while still running on JDK 26. |
| Slow OCR and embeddings on CPU (S3, S4) | Ingestion is asynchronous; limits are configurable; the GPU option is documented. |
| 8192-token context too small with 3 web pages | Budgets configurable; revisit `--max-model-len` after P5b measurements. |

## 7. Decisions Before Starting

| # | Decision |
|---|---|
| D1 | All Java tests use **JUnit 5** (Jupiter); the existing JUnit 4 tests are migrated in P5a. |
| D2 | **Node.js** is preinstalled on the PC; the Maven build uses it and never downloads it. |
| D3 | **PDF export** with a Java library inside the Maven build. |
| D4 | Implementation starts with **P0** (technical spikes). |
| D5 | After spike S1 (no-go): **no Calico**. Network policies are kept in the repository but not enforced on the development PC. |

*This document belongs to BrainPlay Solutions and all information included is strictly confidential all rights reserved, no part of this publication may be produced, stored in a retrieval system, or transmitted in any form or by any means electronic, mechanical photocopying or otherwise.*
