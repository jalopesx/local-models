<!-- Cover page -->

![BrainPlay Solutions](../../logos/logo-brainplaysolutions.png)

# Local Models — Architecture Document

**Document:** Architecture Document
**Version:** 0.1 (draft for review)
**Date:** 2026-12-11
**Status:** Proposed — no code has been written for the components marked *new*

<div style="page-break-after: always;"></div>

## 1. Purpose and Scope

This document describes the target architecture of the **Local Models** platform: a closed environment where a Large Language Model (LLM) runs locally, answers users through a web application, and uses a private knowledge base, without exposing any information to the internet.

It covers the components, their responsibilities, how they communicate, the data model, the main flows, security, configuration and deployment on Kubernetes. The requirements it implements are listed in `AGENTS.md` (sections *Requirements* and *Architecture*).

Out of scope: implementation details below the level of modules and tables, and the visual design of the front end (prototypes are proposed separately, as required by `AGENTS.md`).

## 2. Architectural Principles

1. **Nothing leaves the machine.** Documents, chunks, embeddings, questions, answers and conversations stay inside the cluster. The only deliberate exception is the internet search tool (section 10.3).
2. **The model acts only through the `mcp-server`.** The LLM never touches a database, a file or the network directly; it can only request tool calls, which the `web-server` executes on the `mcp-server`.
3. **One owner per database.** Each database has exactly one component that holds its credentials.
4. **Authorisation is checked on the server side, twice for knowledge changes.** The `web-server` checks the profile, and the `mcp-server` checks it again.
5. **Everything is logged.** Every MCP action and every interaction with the `web-server` produces an audit record.
6. **Standard Kubernetes deployment.** Every server is a Kubernetes workload in the `local-models` namespace, deployable with raw manifests or Helm.

## 3. Components Overview

| Component | Status | Technology | Responsibility |
|---|---|---|---|
| `web-server` | new | Java, Spring Boot; React front end | User interface, login (OIDC client), chat orchestration and tool-call loop, conversation history, audit log, housekeeping |
| `mcp-server` | rewritten | Python, official MCP SDK | MCP tools for the LLM; administration API for the knowledge base; document ingestion pipeline (extraction, OCR, chunking, embeddings) |
| `llm-server` | existing | vLLM, `Qwen/Qwen3-14B-AWQ` | Text generation with tool calling (OpenAI-compatible API) |
| `embedding-server` | new | Hugging Face Text Embeddings Inference (CPU), `BAAI/bge-m3` | Embeddings for documents and search queries |
| `vector-db-server` | new | PostgreSQL + pgvector | Databases `knowledge`, `webapp` and `keycloak` |
| `auth-server` | new | Keycloak | Users, profiles (roles), passwords, login pages |

## 4. Architecture Diagram

```mermaid
flowchart LR
    browser["Browser<br/>(React UI)"]

    subgraph cluster["Kubernetes namespace: local-models"]
        web["web-server<br/>Spring Boot"]
        auth["auth-server<br/>Keycloak"]
        llm["llm-server<br/>vLLM + Qwen3-14B-AWQ"]
        mcp["mcp-server<br/>MCP + Admin API"]
        emb["embedding-server<br/>TEI + bge-m3"]
        subgraph pg["vector-db-server (PostgreSQL + pgvector)"]
            dbk[("knowledge")]
            dbw[("webapp")]
            dbkc[("keycloak")]
        end
    end

    internet(("Internet"))

    browser -- "HTTPS / session cookie" --> web
    browser -- "login pages (OIDC)" --> auth
    web -- "OIDC code flow, JWKS" --> auth
    web -- "chat completions" --> llm
    web -- "MCP tools/list, tools/call" --> mcp
    web -- "Admin API (themes, documents)" --> mcp
    web -- "JDBC" --> dbw
    auth -- "JDBC" --> dbkc
    mcp -- "JDBC" --> dbk
    mcp -- "embeddings" --> emb
    mcp -- "JWKS (token validation)" --> auth
    mcp -. "web_search only" .-> internet
```

Allowed communication paths (all other paths are blocked, see section 9.3):

| From | To | Purpose |
|---|---|---|
| Browser | `web-server` | User interface and REST API |
| Browser | `auth-server` | Login, logout, password change |
| `web-server` | `auth-server` | OIDC token exchange, keys |
| `web-server` | `llm-server` | Chat completions |
| `web-server` | `mcp-server` | MCP endpoint and administration API |
| `web-server` | `vector-db-server` (`webapp`) | Conversations, audit log |
| `mcp-server` | `vector-db-server` (`knowledge`) | Knowledge base |
| `mcp-server` | `embedding-server` | Embeddings |
| `mcp-server` | `auth-server` | Token validation keys |
| `mcp-server` | Internet | Internet search tool only |
| `auth-server` | `vector-db-server` (`keycloak`) | Keycloak data |

## 5. Component Details

### 5.1 `web-server`

**Back end** — Java (JDK 26), Spring Boot, built with Maven. Main modules:

| Module | Responsibility |
|---|---|
| `security` | Spring Security OAuth2 **client** against Keycloak (authorisation code flow + PKCE). Session kept on the server (Backend-for-Frontend pattern): the browser only holds an `HttpOnly` session cookie; access and refresh tokens never reach the browser. Maps the Keycloak realm roles `user` and `administrator` to Spring authorities. CSRF protection enabled. |
| `chat` | Chat orchestration: builds the prompt (system prompt + conversation history), calls the `llm-server`, runs the tool-call loop (section 6.2), streams the answer to the browser with Server-Sent Events, stores the conversation. |
| `mcp` | MCP client using the official MCP Java SDK (streamable HTTP). Reads `tools/list` at start-up and on demand, converts each MCP tool into an OpenAI-style tool definition, executes `tools/call`. |
| `knowledge` | Thin proxy for the `mcp-server` administration API (themes, document upload / list / status / removal). Restricted to `administrator`, except document and theme listing. |
| `conversations` | JPA repositories on the `webapp` database; schema managed with Flyway. A `user` reads only their own conversations; an `administrator` reads all. |
| `audit` | Writes one audit record per interaction (section 9.4). |
| `housekeeping` | `@Scheduled` task: deletes conversations older than `housekeeping.retention-days` (default 30). Schedule and retention are configurable. |

**Front end** — React single-page application (JavaScript, built with Vite), language `en-GB`, styles in reusable CSS files following `docs/dev/usability/brainplay-solutions-visual-style.md`. The production build is packaged inside the Spring Boot jar and served as static content, so there is a single `web-server` container. Main screens (to be prototyped before implementation):

- Chat (with the list of the user's own conversations and the sources cited by each answer)
- Knowledge base: themes and documents, with processing status (`administrator`; read-only list for `user`)
- Conversations of all users (`administrator`)

### 5.2 `mcp-server`

Python service, rewritten on top of the official MCP Python SDK. It exposes two entry points on the same pod, on separate paths:

**MCP endpoint (`/mcp`, streamable HTTP)** — tools available to the LLM. All are read-only regarding the knowledge base:

| Tool | Parameters | Result |
|---|---|---|
| `list_themes` | — | Themes with description and number of `ready` documents |
| `search_knowledge` | `query`, `themes` (optional list), `top_k` (optional, capped) | Most relevant chunks, each with text, score, document name, theme and location (page / section) |
| `web_search` | `query` | Search results (title, URL, snippet) |

**Administration API (`/admin/api`, REST/JSON)** — used only by the `web-server`, never listed in `tools/list`:

| Method | Path | Profile |
|---|---|---|
| `GET` | `/themes` | user, administrator |
| `POST` / `PUT` / `DELETE` | `/themes[/{id}]` | administrator |
| `GET` | `/documents?theme=` | user, administrator |
| `GET` | `/documents/{id}` (includes status and error) | user, administrator |
| `POST` | `/documents` (multipart: file + theme) | administrator |
| `DELETE` | `/documents/{id}` (removes the document and all its chunks) | administrator |

**Ingestion pipeline** — asynchronous, inside the `mcp-server`:

1. Upload received: size and format checked (`max-upload-size`, default 20 MB; PDF, DOCX, TXT, MD, HTML). The file is stored as `bytea` in the `documents` table with status `processing`, and the request returns immediately.
2. A background worker picks pending documents from the database (`SELECT … FOR UPDATE SKIP LOCKED`), so no message broker is needed and work survives restarts.
3. Text extraction by format: PDF with PyMuPDF; pages without a text layer go through **Tesseract OCR** (languages `por+eng`); DOCX with `python-docx`; HTML with BeautifulSoup (scripts and styles removed); TXT and MD read as UTF-8.
4. Chunking by structure (headings, paragraphs), with a configurable size (default ~500 tokens) and overlap (default ~50 tokens); each chunk keeps its page or section.
5. Embeddings requested in batches from the `embedding-server`.
6. Chunks and embeddings written in one transaction; status set to `ready`. Any failure sets status `error` with the message, and partial chunks are discarded.

**Logging** — every MCP call and every administration request is written to the `mcp_audit_log` table and to the container's standard output (JSON lines).

The current Flask tools (`list_files`, `read_file`, `generate_code`) are not part of this architecture; see open question Q1.

### 5.3 `llm-server`

Unchanged: vLLM serving `Qwen/Qwen3-14B-AWQ` with `--enable-auto-tool-choice --tool-call-parser=hermes`. vLLM returns tool calls but does not execute them; the `web-server` executes them (section 6.2).

Context window: `--max-model-len=8192`. With the system prompt, conversation history and retrieved chunks this is tight. The `web-server` therefore keeps only the most recent turns that fit a configurable token budget, and `search_knowledge` returns at most `top_k` chunks (default 5). See open question Q3.

The service is currently a `LoadBalancer` on `localhost:8987`, used by the console chat apps. In the target architecture only the `web-server` needs it; see open question Q4.

### 5.4 `embedding-server`

Hugging Face **Text Embeddings Inference** (CPU image) serving `BAAI/bge-m3` (1024-dimension dense vectors, multilingual, up to 8192 tokens per input). Runs on the CPU by default so that it never competes with the LLM for the 16 GB of dedicated VRAM; moving it to the GPU is a deployment setting (it would require lowering the LLM `--gpu-memory-utilization` to about 0.70). The model files are cached on a host volume, like the LLM cache. `ClusterIP` only.

### 5.5 `vector-db-server`

PostgreSQL with the pgvector extension (`pgvector/pgvector` image), deployed as a **StatefulSet** with a persistent volume claim. An init script creates the three databases and their users:

| Database | Owner user | Used by |
|---|---|---|
| `knowledge` | `mcp` | `mcp-server` |
| `webapp` | `webapp` | `web-server` |
| `keycloak` | `keycloak` | `auth-server` |

Each user can only connect to its own database (`pg_hba.conf` and `REVOKE CONNECT … FROM PUBLIC`). Passwords come from Kubernetes Secrets. `ClusterIP` only.

### 5.6 `auth-server`

Keycloak, using the `keycloak` database. The realm `local-models` is imported at start-up from a versioned JSON file (without passwords), containing:

- Realm roles `user` and `administrator` (`administrator` is a composite that includes `user`).
- Client `web-server` (confidential, authorisation code + PKCE, redirect URI of the `web-server`).
- Password policy and brute-force protection.

The first administrator account is created at installation from a Kubernetes Secret (see open question Q5). Keycloak is exposed to the browser for the login pages only; its administration console is restricted (see section 9.2). Keycloak makes no outbound internet calls.

## 6. Main Flows

### 6.1 Login

```mermaid
sequenceDiagram
    participant B as Browser
    participant W as web-server
    participant K as auth-server
    B->>W: GET / (no session)
    W-->>B: redirect to Keycloak login
    B->>K: credentials
    K-->>B: redirect with authorisation code
    B->>W: callback with code
    W->>K: exchange code (+ PKCE) for tokens
    K-->>W: ID, access and refresh tokens
    W-->>B: HttpOnly session cookie
    W->>W: audit: LOGIN
```

### 6.2 Chat with a tool call

```mermaid
sequenceDiagram
    participant B as Browser
    participant W as web-server
    participant L as llm-server
    participant M as mcp-server
    participant E as embedding-server
    participant D as knowledge DB
    B->>W: POST /api/chat (message)
    W->>W: audit: CHAT_REQUEST
    W->>L: chat completion (history + tools from tools/list)
    L-->>W: tool_call search_knowledge(query, themes)
    W->>M: MCP tools/call (user access token)
    M->>E: embed(query)
    M->>D: vector search (ready documents, themes)
    M-->>W: chunks + sources
    M->>M: mcp_audit_log
    W->>L: chat completion (+ tool result)
    L-->>W: final answer (streamed)
    W-->>B: SSE stream (answer + sources)
    W->>W: store conversation and sources
```

The loop repeats while the LLM returns tool calls, up to a configurable limit (default 5 rounds), to avoid endless loops.

**Theme restriction.** The LLM chooses which themes to search. When the user asks for a subset of themes, the system prompt tells the model to pass exactly those themes in `themes`. As a safeguard, the `web-server` records the restriction for the conversation and checks every `search_knowledge` call before running it; a call outside the allowed themes is narrowed to them (see open question Q6 on how the restriction is captured).

### 6.3 Document upload

```mermaid
sequenceDiagram
    participant B as Browser (administrator)
    participant W as web-server
    participant M as mcp-server
    participant D as knowledge DB
    B->>W: POST /api/documents (file, theme)
    W->>W: check role administrator, audit
    W->>M: POST /admin/api/documents (user access token)
    M->>M: validate token + role, size, format
    M->>D: insert document (status processing)
    M-->>W: 202 Accepted (document id)
    W-->>B: document id, status processing
    Note over M,D: background worker: extract, OCR, chunk, embed, store
    M->>D: status ready (or error + message)
    B->>W: GET /api/documents/{id} (polling)
```

### 6.4 Housekeeping

A scheduled task in the `web-server` (default cron `0 0 3 * * *`, every day at 03:00) deletes, in one transaction, the conversations whose last message is older than `housekeeping.retention-days` (default 30), with their messages and sources. It writes one audit record with the number of conversations deleted. The web-server runs a single replica; if it is ever scaled out, the task must take a database lock first so only one replica runs it.

## 7. Data Model

### 7.1 `knowledge` database (owner: `mcp-server`)

| Table | Main columns |
|---|---|
| `themes` | `id`, `name` (unique), `description`, `created_at`, `created_by` |
| `documents` | `id`, `theme_id`, `file_name`, `content_type`, `size_bytes`, `sha256`, `content` (`bytea`), `status` (`processing` / `ready` / `error`), `error_message`, `uploaded_at`, `uploaded_by`, `processed_at` |
| `chunks` | `id`, `document_id` (`ON DELETE CASCADE`), `chunk_index`, `text`, `page` / `section`, `token_count`, `embedding vector(1024)` |
| `mcp_audit_log` | `id`, `timestamp`, `entry_point` (`mcp` / `admin`), `user_name`, `action`, `parameters` (`jsonb`), `result`, `duration_ms` |

Indexes: HNSW index on `chunks.embedding` with cosine distance; `documents(theme_id, status)`; unique `documents(theme_id, sha256)` to reject duplicate uploads. Removing a document removes its chunks through the cascade.

### 7.2 `webapp` database (owner: `web-server`)

| Table | Main columns |
|---|---|
| `conversations` | `id`, `user_name`, `title`, `created_at`, `last_message_at`, `theme_restriction` (`jsonb`, nullable) |
| `messages` | `id`, `conversation_id` (`ON DELETE CASCADE`), `role` (`user` / `assistant` / `tool`), `content`, `created_at` |
| `message_sources` | `id`, `message_id` (`ON DELETE CASCADE`), `document_id`, `document_name`, `theme`, `page`, `score` |
| `audit_log` | `id`, `timestamp`, `user_name`, `profile`, `action`, `target`, `result`, `client_ip` |

`message_sources` stores the document name as well as its id, so an answer still shows its sources after the document has been removed.

## 8. Configuration

All configuration is in standard `.yaml` / `.properties` files, overridden in Kubernetes by ConfigMaps (settings) and Secrets (passwords, client secrets).

| Component | File | Main settings |
|---|---|---|
| `web-server` | `application.yaml` | `llm.url`, `mcp.url`, `mcp.max-tool-rounds`, `chat.history-token-budget`, `housekeeping.retention-days` (30), `housekeeping.cron`, OIDC issuer and client, `webapp` datasource |
| `mcp-server` | `config.yaml` | `upload.max-size-mb` (20), `upload.formats`, `ocr.languages` (`por+eng`), `chunking.size-tokens`, `chunking.overlap-tokens`, `search.top-k`, `search.max-top-k`, `embedding.url`, `oidc.issuer`, `knowledge` datasource, `web-search` provider |
| `vector-db-server` | init SQL + Secret | database and user names, passwords |
| `auth-server` | realm JSON | roles, client, password policy |

The maximum upload size must be the same in the `web-server` (Spring multipart limit) and the `mcp-server`; both read it from the same ConfigMap value.

## 9. Security

### 9.1 Authentication and authorisation

- Users authenticate in Keycloak; the `web-server` holds the session (section 5.1).
- The `web-server` sends the user's **access token** (JWT) to the `mcp-server` on every call, on both entry points. The `mcp-server` validates its signature against the Keycloak keys, and uses the user name for the audit log and the roles for authorisation. For every change to the knowledge base it requires the role `administrator`, independently of the check already done by the `web-server`.
- The `mcp-server` only accepts tokens issued for the `web-server` client (audience check).

### 9.2 Exposure

| Service | Kubernetes type | Reachable from |
|---|---|---|
| `web-server` | `LoadBalancer` (localhost) | The PC's browser |
| `auth-server` | `LoadBalancer` (localhost) | The PC's browser (login pages); admin console allowed only from `localhost` |
| `llm-server` | `LoadBalancer` today (see Q4) | The PC (console chat apps) |
| `mcp-server`, `embedding-server`, `vector-db-server` | `ClusterIP` | Inside the cluster only |

Docker Desktop binds `LoadBalancer` services to `localhost`, so nothing is published on the local network unless explicitly configured.

### 9.3 Network policies

Kubernetes `NetworkPolicy` objects enforce the paths of section 4: default deny for ingress and egress in the namespace, then explicit allow rules per path. Only the `mcp-server` has egress to the internet (for `web_search`), and the `llm-server` / `embedding-server` only while downloading models (see Q7). Note: the Docker Desktop default network plugin does not enforce NetworkPolicies; enforcing them requires a plugin such as Calico (see Q8).

### 9.4 Auditing

| Source | What is logged | Where |
|---|---|---|
| `web-server` | Login, logout, every chat request, every knowledge operation, every administration action, housekeeping runs | `webapp.audit_log` + stdout |
| `mcp-server` | Every MCP tool call and every administration API request, with parameters, result and duration | `knowledge.mcp_audit_log` + stdout |
| `auth-server` | Login events, failed logins | Keycloak events (stored in `keycloak`) |

Audit records are not affected by the conversation housekeeping. Their retention is open question Q9.

## 10. Risks and Constraints

1. **GPU memory.** 16 GB of dedicated VRAM; the "shared" 16 GB is system RAM and is not usable as VRAM in practice. The LLM uses about 80 %. The embeddings therefore run on the CPU, which makes ingestion of large OCR documents slow (minutes) but does not affect chat latency much (one query embedding per search).
2. **Context window (8192 tokens).** Limits history and retrieved chunks per answer; mitigated by token budgets (section 5.3).
3. **Internet search.** The `web_search` tool sends the query text to an external search provider; this is the only flow where information leaves the machine. Queries are currently not filtered (decision of the product owner); all of them are logged.
4. **Single node.** One PC, one GPU: no high availability. The database volume must be backed up (see Q10).
5. **Theme restriction relies partly on the LLM.** Mitigated by the server-side check in section 6.2.

## 11. Repository Layout (proposed)

| Path | Content |
|---|---|
| `src/java/org/jalopesx/web/…` | `web-server` back end (Spring Boot) |
| `src/main/resources/` | `application.yaml`, built React assets, HTML/JS snippets |
| `src/web-ui/` | React front-end sources (Vite project) |
| `src/python/mcp-server/` | `mcp-server` (MCP endpoint, admin API, ingestion worker) |
| `src/infra/k8s/<server>/`, `src/infra/helm/<server>/` | Manifests and charts for `web-server`, `mcp-server`, `embedding-server`, `vector-db-server`, `auth-server`, `llm-server` |
| `src/infra/docker/<server>/` | Dockerfiles for the images built locally |
| `config/` | Keycloak realm JSON, database init SQL, default configuration files |
| `src/test/java/…`, `src/python/test_*.py` | Automated tests |

The existing console chat apps (`src/java/org/jalopesx/chat`, `src/python/chat_app.py`) stay unchanged. Moving to Spring Boot changes `pom.xml` (packaging as a Spring Boot jar alongside the existing chat jar); see Q11.

## 12. Deployment

All workloads in the `local-models` namespace, in this start order:

1. `vector-db-server` (StatefulSet + PVC)
2. `auth-server` (needs `keycloak` database)
3. `embedding-server`, `llm-server` (model downloads on first start)
4. `mcp-server` (needs `knowledge` database, `embedding-server`, `auth-server`)
5. `web-server` (needs all of the above)

Readiness probes make each component wait for its dependencies. The Kubernetes deployment manual (`docs/dev/k8s-deployment/k8s-deployment-en-GB.md`) will be updated when the components are implemented.

## 13. Open Questions

| # | Question |
|---|---|
| Q1 | The current `mcp-server` tools `list_files`, `read_file` and `generate_code` read and write the repository's `src` folder. Keep them as MCP tools (they let the LLM change files) or remove them? |
| Q2 | Which internet search provider for `web_search`? Options: a self-hosted SearXNG instance in the cluster (queries go out from SearXNG to several engines), or a search API (needs an API key and sends queries to that company). |
| Q3 | Raise `--max-model-len` (e.g. to 16384) if VRAM allows, to give more room for history and knowledge? |
| Q4 | Keep `llm-server` as a `LoadBalancer` for the console chat apps, or make it `ClusterIP` so only the `web-server` can reach it? |
| Q5 | Creation of the first administrator: from a Kubernetes Secret at installation (proposed), or manually in the Keycloak console? |
| Q6 | How the user restricts themes: only in the message text (the LLM interprets it), or also with a theme selector in the chat screen that the `web-server` enforces? |
| Q7 | Models are downloaded from Hugging Face on first start. Allow that egress, or pre-load the model files on the host volume so the cluster never needs the internet (except `web_search`)? |
| Q8 | Install Calico (or similar) so that NetworkPolicies are enforced on Docker Desktop? |
| Q9 | Retention period for audit logs (MCP and `web-server`)? |
| Q10 | Backups of the PostgreSQL volume: scheduled `pg_dump` to a host folder? |
| Q11 | One Maven module for both the console chat apps and the `web-server`, or a separate Maven module for the `web-server`? |

*This document belongs to BrainPlay Solutions and all information included is strictly confidential all rights reserved, no part of this publication may be produced, stored in a retrieval system, or transmitted in any form or by any means electronic, mechanical photocopying or otherwise.*
