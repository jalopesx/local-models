<!-- Cover page -->

![BrainPlay Solutions](../../logos/logo-brainplaysolutions.png)

# Local Models — Architecture Document

**Document:** Architecture Document
**Version:** 0.12 (draft for review)
**Date:** 2026-12-11
**Status:** Proposed — implemented so far: `vector-db-server` (phase P1), `embedding-server` and offline `llm-server` (phase P2), `auth-server` (phase P3), `mcp-server` (phase P4), `web-server` back end (phase P5) and front end (phase P6)

<div style="page-break-after: always;"></div>

## 1. Purpose and Scope

This document describes the target architecture of the **Local Models** platform: a closed environment where a Large Language Model (LLM) runs locally, answers users through a web application, and uses a private knowledge base, without exposing any information to the internet.

It covers the components, their responsibilities, how they communicate, the data model, the main flows, security, configuration and deployment on Kubernetes. The requirements it implements are listed in `AGENTS.md` (sections *Requirements* and *Architecture*).

Out of scope: implementation details below the level of modules and tables, and the visual design of the front end (prototypes are proposed separately, as required by `AGENTS.md`).

## 2. Architectural Principles

1. **Nothing leaves the machine.** Documents, chunks, embeddings, questions, answers and conversations stay inside the cluster. The only deliberate exception is the reading of web pages whose addresses the user gives (section 5.2).
2. **The model acts only through the `mcp-server`.** The LLM never touches a database, a file or the network directly; it can only request tool calls, which the `web-server` executes on the `mcp-server`.
3. **One owner per database.** Each database has exactly one component that holds its credentials. The only exception is the backup job, which reads all databases (section 6.5).
4. **Authorisation is checked on the server side, twice for knowledge changes.** The `web-server` checks the profile, and the `mcp-server` checks it again.
5. **Everything is logged.** Every MCP action and every interaction with the `web-server` produces an audit record.
6. **Standard Kubernetes deployment.** Every server is a Kubernetes workload in the `local-models` namespace, deployable with raw manifests or Helm. Network policies are written for every path but are not enforced on the development PC (section 9.3).
7. **Offline by default.** Model files are preloaded; only the `mcp-server` may reach the internet, and only to read the web pages whose addresses the user gives.

## 3. Components Overview

| Component | Status | Technology | Responsibility |
|---|---|---|---|
| `web-server` | new | Java, Spring Boot; React front end | User interface, login (OIDC client), chat orchestration and tool-call loop, conversation history, audit log, housekeeping, on-demand backups |
| `mcp-server` | rewritten | Python, official MCP SDK | MCP tools for the LLM; administration API for the knowledge base; document ingestion pipeline (extraction, OCR, chunking, embeddings); housekeeping of its audit log |
| `llm-server` | existing | vLLM, `Qwen/Qwen3-14B-AWQ` | Text generation with tool calling (OpenAI-compatible API) |
| `embedding-server` | new | Hugging Face Text Embeddings Inference (CPU), `BAAI/bge-m3` | Embeddings for documents and search queries |
| `vector-db-server` | new | PostgreSQL + pgvector | Databases `knowledge`, `webapp` and `keycloak` |
| `auth-server` | new | Keycloak | Users, profiles (roles), passwords, login pages |
| `backup` job | new | PostgreSQL client (`pg_dump`), Kubernetes Job | Backup of the three databases, created on demand by the `web-server` |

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
        bkp["backup Job<br/>pg_dump"]
        subgraph pg["vector-db-server (PostgreSQL + pgvector)"]
            dbk[("knowledge")]
            dbw[("webapp")]
            dbkc[("keycloak")]
        end
    end

    k8s["Kubernetes API"]
    host[("Host folder<br/>backups")]
    sites(("Internet<br/>sites given by the user"))

    browser -- "HTTP / session cookie" --> web
    browser -- "login pages (OIDC)" --> auth
    web -- "OIDC code flow, JWKS" --> auth
    web -- "chat completions" --> llm
    web -- "MCP tools/list, tools/call" --> mcp
    web -- "Admin API (themes, documents)" --> mcp
    web -- "JDBC" --> dbw
    web -- "create backup / restore Job" --> k8s
    k8s --> bkp
    bkp -- "pg_dump / pg_restore" --> pg
    bkp --> host
    web -- "read (download)" --> host
    auth -- "JDBC" --> dbkc
    mcp -- "JDBC" --> dbk
    mcp -- "embeddings" --> emb
    mcp -- "JWKS (token validation)" --> auth
    mcp -. "read_url only (HTTP/HTTPS)" .-> sites
```

Allowed communication paths (described by the network policies of section 9.3):

| From | To | Purpose |
|---|---|---|
| Browser | `web-server` | User interface and REST API |
| Browser | `auth-server` | Login, logout, password change |
| `web-server` | `auth-server` | OIDC token exchange, keys |
| `web-server` | `llm-server` | Chat completions |
| `web-server` | `mcp-server` | MCP endpoint and administration API |
| `web-server` | `vector-db-server` (`webapp`) | Conversations, audit log, backup records |
| `web-server` | Kubernetes API | Create and watch backup / restore Jobs; restart `auth-server` and `mcp-server` after a restore |
| `mcp-server` | `vector-db-server` (`knowledge`) | Knowledge base, MCP audit log |
| `mcp-server` | `embedding-server` | Embeddings |
| `mcp-server` | `auth-server` | Token validation keys |
| `mcp-server` | Internet (HTTP 80 / HTTPS 443) | `read_url` tool only: the web pages whose addresses the user gave |
| `auth-server` | `vector-db-server` (`keycloak`) | Keycloak data |
| `backup` job | `vector-db-server` (all databases) | `pg_dump`, `pg_restore` |

## 5. Component Details

### 5.1 `web-server`

**Back end** — Java (JDK 26), Spring Boot, built with Maven in its own module of the multi-module project (`src/web-server/pom.xml`). Main modules:

| Module | Responsibility |
|---|---|
| `security` | Spring Security OAuth2 **client** against Keycloak (authorisation code flow + PKCE). Session kept on the server (Backend-for-Frontend pattern): the browser only holds an `HttpOnly` session cookie; access and refresh tokens never reach the browser. Maps the Keycloak realm roles `user` and `administrator` to Spring authorities. CSRF protection enabled. |
| `chat` | Chat orchestration: builds the prompt (system prompt + conversation history), calls the `llm-server`, runs the tool-call loop (section 6.2), streams the answer to the browser with Server-Sent Events, stores the conversation. |
| `mcp` | MCP client (JSON-RPC 2.0 over streamable HTTP; the `mcp-server` is stateless, so no MCP session is kept). Reads `tools/list` at the start of each chat turn with the user's token, converts each MCP tool into an OpenAI-style tool definition, executes `tools/call`. A small client over the JDK HTTP client instead of the MCP Java SDK: the web-server needs only these two calls (decision D22). |
| `knowledge` | Thin proxy for the `mcp-server` administration API (themes, document upload / list / status / removal) at `/api/knowledge/**`, with the user's access token. Uploads are streamed to the `mcp-server` without being parsed by the `web-server`. Changes restricted to `administrator`. |
| `conversations` | Repositories with Spring `JdbcClient` on the `webapp` database; schema managed with Flyway. A `user` reads only their own conversations; an `administrator` reads all of them but cannot write in them. |
| `audit` | Writes one audit record per interaction (section 9.4). |
| `housekeeping` | `@Scheduled` task: deletes conversations older than `housekeeping.conversation-retention-days` (default 30) and `webapp` audit records older than `housekeeping.audit-retention-days` (default 30). Schedule and retention are configurable. |
| `backup` | Backups (`administrator` only): creates a backup or restore Kubernetes Job from a fixed template, follows its status, lists the backups, streams a backup as a download, and puts the application in maintenance mode during a restore (sections 6.5 and 6.6). |

**Front end** — React single-page application (JavaScript, built with Vite), language `en-GB`, styles in reusable CSS files following `docs/dev/usability/brainplay-solutions-visual-style.md`. The production build is packaged inside the Spring Boot jar and served as static content, so there is a single `web-server` container. The selected usability design is **A + C** (workspace layout with an optional context panel), described in `docs/dev/usability/web-server-prototypes/web-server-prototypes-en-GB.md`. Main screens:

- Chat (with the list of the user's own conversations and the sources cited by each answer)
- Knowledge base: themes and documents, with processing status (`administrator`; read-only list for `user`)
- Conversations of all users (`administrator`)
- Backups: create, list (status and size), download and restore backups (`administrator`)
- Overview of the system and the audit log (`administrator`); the maintenance page shown to every user while a restore runs

Implementation (phase P6), in `src/web-server/node/`:

- **Dependencies:** React only at run time (no router, UI or state library); Vite to build, Vitest, Testing Library and axe-core to test. A small router (`src/lib/router.js`) maps the browser paths `/chat/{id}`, `/knowledge/{id}`, `/admin/...`; the `web-server` forwards these paths to `index.html` (`SpaController`), so a reload or a bookmark opens the same screen.
- **Styles:** `src/styles/tokens.css` holds every colour, font and size of the style guide as CSS variables; `base.css` (buttons, badges, fields, tables, dialogs, focus ring), `layout.css` (rail, list, content, context panel, breakpoints), `chat.css` and `admin.css` use only these variables (checked by a test). No inline `<style>` and no scripts from other origins, so the Content-Security-Policy stays `default-src 'self'`.
- **Answers:** Markdown from the model is turned into React elements by a small renderer (`src/lib/markdown.jsx`): no HTML from an answer or a web page is ever inserted in the page, and only `http`/`https` links are kept (opened in a new tab without referrer).
- **Chat stream:** the Server-Sent Events of `POST /api/conversations/{id}/messages` are read with `fetch` and a stream reader (`EventSource` cannot send a POST with the CSRF header).
- **Session:** a 401 answer sends the browser to the login and keeps the unsent message (`sessionStorage`); sign-out is a `POST /logout` with `Accept: application/json`, which returns the auth-server logout address. The page asks `/api/status` every 30 s (every 3 s during maintenance) and shows the maintenance page while a restore runs.
- **Breakpoints:** wide ≥ 1440 px, large 1200–1439, medium 900–1199 (context panel over the chat), small < 900 (navigation and history in a drawer, context panel as a bottom sheet).
- **Build:** Maven runs `npm ci` and `npm run build` (output in `target/classes/static`, packaged in the jar) and `npm test` in the `test` phase, with the Node.js installed on the PC (`exec-maven-plugin`; nothing is downloaded). `-DskipTests` also skips the front-end tests; `-Dweb-ui.skip=true` leaves the front end out.

### 5.2 `mcp-server`

Python service, rewritten on top of the official MCP Python SDK. It exposes two entry points on the same pod, on separate paths.

**MCP endpoint (`/mcp`, streamable HTTP)** — tools available to the LLM. None of them changes the knowledge base:

| Tool | Parameters | Result |
|---|---|---|
| `list_themes` | — | Themes with description and number of `ready` documents |
| `search_knowledge` | `query`, `themes` (optional list), `top_k` (optional, capped) | Most relevant chunks, each with text, score, document name, theme and location (page / section) |
| `read_url` | `url` (an address given by the user) | Title, final URL and readable text of the page |
| `list_files` | `subfolder` (optional) | Files in the code folder |
| `read_file` | `filename` | Content of a file in the code folder |
| `write_file` | `filename`, `content` | Writes a file in the code folder: code or any other text content (only after the user confirms, section 6.2) |

The code-folder tools (`list_files`, `read_file`, `write_file`) were kept from the former Flask server (`write_file` replaces `generate_code`, since it can write code or any other text file) and are available to every authenticated user (`user` and `administrator`). Every path they receive is resolved (symbolic links included) and must stay inside the code folder: absolute paths and `..` that leave the folder are rejected.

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

**Reading web pages** — there is no internet search. Instead, the user can give the addresses (URLs) of web pages in a chat message, and the model reads them into the context with `read_url`:

1. The user writes one or more addresses in the message (for example "summarise https://example.com/report"). The model calls `read_url` once per address.
2. **Only addresses written by the user are allowed.** Before executing a `read_url` call, the `web-server` checks that the exact address appears in one of the user's messages of the current conversation; otherwise the call is refused and the model receives an error. This stops the model, or text inside a page or document, from making the server open other addresses (for example to send data to an attacker's site). Links found inside a page are never followed automatically; the user must write them in a message.
3. The `mcp-server` opens the page (`http` / `https` only, plain `GET`, a configurable timeout, a maximum download size, at most 5 redirects).
4. The readable text is extracted (main content only, without menus, scripts and adverts; HTML and PDF supported) with `trafilatura`.
5. The text is cut to a configurable token budget (default ~1500 tokens per page), and at most a configurable number of pages (default 3) are read per message, so that they fit in the 8192-token context together with the conversation.

The tool result marks the page text as **untrusted external content** (section 9.5). Addresses that resolve to private, loopback or cluster IP ranges are never opened (protection against requests to internal services). The network policy also blocks them where policies are enforced.

**Logging and housekeeping** — every MCP call and every administration request is written to the `mcp_audit_log` table and to the container's standard output (JSON lines). A scheduled task in the `mcp-server` deletes `mcp_audit_log` records older than the audit retention (default 30 days, the same configuration value as the `web-server`). It runs in the `mcp-server` because it owns the `knowledge` database.

### 5.3 `llm-server`

vLLM (`vllm/vllm-openai:v0.34.0`) serving `Qwen/Qwen3-14B-AWQ` with `--enable-auto-tool-choice --tool-call-parser=hermes`. vLLM returns tool calls but does not execute them; the `web-server` executes them (section 6.2). Changes from today:

- **Service type `ClusterIP`.** Only reachable inside the cluster. The console chat apps reach it with `kubectl -n local-models port-forward svc/llm-server 8987:8000`.
- **Offline.** The model files are preloaded on the host cache volume by `target/llm-server/preload-llm-server.ps1 and target/embedding-server/preload-embedding-server.ps1`, mounted read-only, and the container runs with `HF_HUB_OFFLINE=1`; it never contacts Hugging Face.
- **GPU on Docker Desktop.** Docker Desktop's Kubernetes (kubeadm with cri-dockerd) starts every pod with `runc`, without Docker's GPU device requests, so the NVIDIA device plugin finds no GPU and neither a `RuntimeClass` nor `"default-runtime": "nvidia"` changes that (issue #9). The pod mounts the GPU of WSL 2 from the node instead: the device `/dev/dxg` and the driver libraries `/usr/lib/wsl` (added to `LD_LIBRARY_PATH`), in a **privileged** container, because the device is not allowed for unprivileged containers (decision D27). On a cluster with the NVIDIA device plugin the Helm chart asks for `nvidia.com/gpu` instead (`gpu.mode=devicePlugin`), without privileges.

Context window: `--max-model-len=8192` (unchanged for now). With the system prompt, conversation history and retrieved chunks this is tight, so the `web-server` keeps only the most recent turns that fit a configurable token budget, and `search_knowledge` returns at most `top_k` chunks (default 5).

### 5.4 `embedding-server`

Hugging Face **Text Embeddings Inference** (CPU image `cpu-1.10.1`, ONNX backend) serving `BAAI/bge-m3` (1024-dimension dense vectors, multilingual, up to 8192 tokens per input). Runs on the CPU so that it never competes with the LLM for the 16 GB of dedicated VRAM; moving it to the GPU is a deployment setting (it would require lowering the LLM `--gpu-memory-utilization` to about 0.70). The model files are preloaded on a host volume (mounted read-only) and the server runs offline (`HF_HUB_OFFLINE=1`). It uses about 12 GiB of RAM (limit 14 GiB). OpenAI-style API `/v1/embeddings` on port 8080, `ClusterIP` only.

### 5.5 `vector-db-server`

PostgreSQL 18 with the pgvector extension (`pgvector/pgvector:1.0.0-pg18-trixie` image), deployed as a **StatefulSet** with a persistent volume claim (10 Gi). On the first start (empty volume) the init script `src/vector-db-server/config/initdb/10-databases.sh` creates the databases and users:

| Database / user | Access | Used by |
|---|---|---|
| `knowledge` / `mcp` | owner | `mcp-server` |
| `webapp` / `webapp` | owner | `web-server` |
| `keycloak` / `keycloak` | owner | `auth-server` |
| all / `backup` | read only (`pg_read_all_data`) | backup Job |
| all / `restore` | can drop and recreate the three databases (`CREATEDB`, member of the three owner roles) | restore Job |

Each user can only connect to its own database (`src/vector-db-server/config/pg_hba.conf` and `REVOKE ALL … FROM PUBLIC`); the `backup` user can connect to all three but cannot change data. The `postgres` superuser has no network access (local socket only). The `restore` password is in a separate Secret, mounted only in the restore Job. Passwords come from one Kubernetes Secret per user (`vector-db-<user>`). `ClusterIP` only.

pgvector is not a *trusted* extension: only a superuser can create it. The init script therefore creates a template database `template_vector` with the extension, and `knowledge` is created from it. A restore (run by the non-superuser `restore` user) drops `knowledge` and recreates it with `TEMPLATE template_vector` before loading the dump (the dump's `CREATE EXTENSION IF NOT EXISTS vector` then does nothing).

### 5.6 `auth-server`

Keycloak 26.6.3, using the `keycloak` database. The `auth-server` image (`src/auth-server/docker/`) adds the BrainPlay login theme and the realm file `src/auth-server/config/realm-local-models.json` to the official image; the realm is imported on the first start only (an existing realm is never overwritten). It contains:

- Realm roles `user` and `administrator` (`administrator` is a composite that includes `user`).
- Client `web-server` (confidential, authorisation code + PKCE, redirect URI of the `web-server`).
- Password policy, brute-force protection, and event storage with an expiration of 30 days (aligned with the audit retention).
- The **first administrator** account. Its user name and temporary password are not in the file: they are placeholders filled from environment variables bound to a Kubernetes Secret created at installation. The password must be changed at first login.

Keycloak is exposed to the browser at `http://localhost:8180` (`LoadBalancer`). The token issuer is `http://localhost:8180/realms/local-models`; pods reach Keycloak at `http://auth-server.local-models.svc.cluster.local:8180`, and the backchannel endpoints (token, keys) then use that internal address (`KC_HOSTNAME_BACKCHANNEL_DYNAMIC`). The `administrator` role includes the `realm-management` roles to manage users, so administrators manage users in the realm administration console; no master-realm administrator exists. New users get the `user` role by default. The temporary password of the first administrator must satisfy the password policy, otherwise Keycloak refuses the import and does not start. Keycloak makes no outbound internet calls.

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

**Checks before a tool call.** Before executing any tool call, the `web-server`:

- refuses a `read_url` call whose address was not written by the user in the conversation (section 5.2);
- asks the user to confirm any tool that changes something, as described below.

**User confirmation (`write_file`).** Each MCP tool declares whether it only reads, using the standard MCP tool annotation `readOnlyHint`. The `web-server` executes read-only tools directly. For any other tool (today only `write_file`), it pauses the loop and asks the user:

```mermaid
sequenceDiagram
    participant B as Browser
    participant W as web-server
    participant L as llm-server
    participant M as mcp-server
    L-->>W: tool_call write_file(filename, content)
    W->>W: store pending confirmation, audit: CONFIRMATION_REQUESTED
    W-->>B: SSE event: confirmation request (tool, file name, full content)
    B->>W: POST /api/chat/confirmations/{id} (approve or reject)
    alt approved
        W->>M: MCP tools/call write_file
        M-->>W: result
    else rejected or timed out
        W->>W: tool result "rejected by the user"
    end
    W->>W: audit: CONFIRMATION_APPROVED / REJECTED / EXPIRED
    W->>L: chat completion (+ tool result)
```

- The confirmation shows the tool name, the target file name (with the result of the path check) and the full content to be written.
- Only the user who owns the conversation can answer it. Unanswered confirmations expire after a configurable time (default 10 minutes) and count as rejected.
- The confirmation is enforced by the `web-server`, which is the only MCP client; the model has no way to call the tool by itself.

**Theme restriction.** The LLM chooses which themes to search. When the user asks, in the message, to use only some themes, the LLM interprets that request and passes those themes in the `themes` parameter of `search_knowledge`. The system prompt instructs the model to do so and to call `list_themes` when it needs the theme names. There is no separate theme selector in the user interface.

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

| Task | Runs in | Deletes | Default |
|---|---|---|---|
| Conversations | `web-server` | Conversations whose last message is older than `conversation-retention-days`, with their messages and sources | 30 days |
| `web-server` audit | `web-server` | `webapp.audit_log` records older than `audit-retention-days` | 30 days |
| MCP audit | `mcp-server` | `knowledge.mcp_audit_log` records older than `audit-retention-days` | 30 days |
| Keycloak events | `auth-server` | Login events (Keycloak's own event expiration) | 30 days |

The `web-server` and `mcp-server` tasks run every day at 03:00 (configurable: `housekeeping.cron` in the `web-server`, `housekeeping.daily-at` in the `mcp-server`), each in one transaction, and write one audit record with the number of records deleted. Both servers run a single replica; if one is ever scaled out, its task must take a database lock first so that only one replica runs it.

### 6.5 Backup on demand

```mermaid
sequenceDiagram
    participant B as Browser (administrator)
    participant W as web-server
    participant K as Kubernetes API
    participant J as backup Job
    participant P as vector-db-server
    participant H as Host folder
    B->>W: POST /api/admin/backups
    W->>W: check role administrator, audit, insert backup (status running)
    W->>K: create Job from fixed template
    K->>J: start pod
    J->>P: pg_dump knowledge, webapp, keycloak
    J->>H: write backup-<timestamp>/ (3 dump files)
    W->>K: watch Job status
    W->>W: backup status completed (or failed + message), size
    B->>W: GET /api/admin/backups (list with status)
```

- The `web-server` service account has a Kubernetes `Role` that only allows: creating, reading and deleting Jobs in the `local-models` namespace, reading their pods' logs, and restarting (patching) the `auth-server` and `mcp-server` Deployments by name. The Job templates are fixed in the `web-server` code (`KubernetesJobsClient`, scripts `src/web-server/java/resources/backup/backup.sh` and `restore.sh`); a backup request carries no parameters and a restore request only carries the id of an existing backup, so the user cannot change what the Job runs.
- The backup Job uses the read-only `backup` database user and writes the dumps (custom format, compressed) to a host folder mounted as a volume (default `C:\work\local-models-backups`).
- Only one backup or restore can run at a time.
- **Download:** the backup folder is mounted read-only in the `web-server`. An administrator can download a completed backup as one `.zip` file, streamed by the `web-server` (never fully loaded in memory). Every download is audit-logged.

### 6.6 Restore

```mermaid
sequenceDiagram
    participant B as Browser (administrator)
    participant W as web-server
    participant K as Kubernetes API
    participant J as restore Job
    participant P as vector-db-server
    B->>W: POST /api/admin/backups/{id}/restore (confirmation "RESTORE")
    W->>W: check role administrator, log to stdout
    W->>W: maintenance mode ON (all other requests answered with 503)
    W->>K: create backup Job (safety backup of the current state)
    W->>K: create restore Job (backup id)
    K->>J: start pod
    J->>P: terminate connections, drop and recreate knowledge, webapp, keycloak
    J->>P: pg_restore the 3 dumps
    W->>K: restart auth-server and mcp-server
    W->>W: reconnect pool, maintenance mode OFF
    W->>W: audit: RESTORE (written after the restore)
```

- The administrator must confirm the restore explicitly (the screen shows the backup date and warns that all current data will be replaced).
- A **safety backup** of the current state is always taken first, after maintenance mode is on (so nothing changes between the safety backup and the restore); if it fails, the restore does not start and maintenance mode ends.
- During the restore the `web-server` is in maintenance mode: users see a maintenance page and no chat or knowledge operation is accepted.
- `auth-server` and `mcp-server` are restarted after the restore, so that Keycloak does not keep stale cached data and both reconnect to the recreated databases.
- The restore replaces **all** data, including users and passwords (the Keycloak database) and the audit logs. The `RESTORE` audit record is therefore written after the restore, and the request is also logged to stdout before it starts.
- If the restore Job fails, the `web-server` stays in maintenance mode and shows the error, and the administrator can restore the safety backup.
- Only backups created by this installation (listed in the `backups` table) can be restored; uploading a backup file from another machine is not supported.

## 7. Data Model

### 7.1 `knowledge` database (owner: `mcp-server`)

| Table | Main columns |
|---|---|
| `themes` | `id`, `name` (unique), `description`, `created_at`, `created_by` |
| `documents` | `id`, `theme_id`, `file_name`, `content_type`, `size_bytes`, `sha256`, `content` (`bytea`), `status` (`processing` / `ready` / `error`), `error_message`, `uploaded_at`, `uploaded_by`, `processed_at` |
| `chunks` | `id`, `document_id` (`ON DELETE CASCADE`), `chunk_index`, `text`, `page` / `section`, `token_count`, `embedding vector(1024)` |
| `mcp_audit_log` | `id`, `timestamp`, `entry_point` (`mcp` / `admin`), `user_name`, `action`, `parameters` (`jsonb`), `result`, `duration_ms` |

Indexes: HNSW index on `chunks.embedding` with cosine distance; `documents(theme_id, status)`; unique `documents(theme_id, sha256)` to reject duplicate uploads; `mcp_audit_log(timestamp)` for the housekeeping. Removing a document removes its chunks through the cascade.

### 7.2 `webapp` database (owner: `web-server`)

| Table | Main columns |
|---|---|
| `conversations` | `id`, `user_name`, `title`, `created_at`, `last_message_at` |
| `messages` | `id`, `conversation_id` (`ON DELETE CASCADE`), `role` (`user` / `assistant` / `tool`), `content`, `tool_name`, `created_at` |
| `message_sources` | `id`, `message_id` (`ON DELETE CASCADE`), `kind` (`knowledge` / `web`), `title`, `document_id`, `url`, `theme`, `page`, `section`, `score`, `excerpt` |
| `pending_confirmations` | `id` (UUID), `conversation_id` (`ON DELETE CASCADE`), `user_name`, `tool_name`, `arguments` (`jsonb`), `state` (`jsonb`: the chat turn to continue), `created_at`, `expires_at` |
| `audit_log` | `id`, `timestamp`, `user_name`, `profile`, `action`, `target`, `result`, `client_ip` |
| `backups` | `id`, `kind` (`manual` / `safety`), `requested_by`, `requested_at`, `finished_at`, `status` (`running` / `completed` / `failed`), `folder`, `size_bytes`, `error_message` |
| `restores` | `id`, `backup_folder`, `safety_folder`, `requested_by`, `requested_at`, `finished_at`, `status`, `error_message` (folders instead of ids: the ids change when the list is rebuilt after a restore) |

The `backups` and `restores` tables are themselves replaced by a restore. After a restore the `web-server` rebuilds the `backups` list from the backup folder (each backup folder contains a small `backup.json` with its metadata), and re-inserts the record of the restore that has just run.

`message_sources` stores the document name (`title`) as well as its id, so an answer still shows its sources after the document has been removed. Indexes on `conversations(user_name, last_message_at)` and `audit_log(timestamp)`.

## 8. Configuration

All configuration is in standard `.yaml` / `.properties` files, overridden in Kubernetes by ConfigMaps (settings) and Secrets (passwords, keys, client secrets).

| Component | File | Main settings |
|---|---|---|
| `web-server` | `application.yaml` | `llm.url`, `mcp.url`, `mcp.max-tool-rounds`, `read-url.max-pages-per-message` (3), `chat.confirmation-timeout-minutes` (10), `chat.history-token-budget`, `housekeeping.conversation-retention-days` (30), `housekeeping.audit-retention-days` (30), `housekeeping.cron`, `backup.host-folder`, `backup.database-image`, `backup.job-timeout-minutes`, `backup.restart-deployments`, OIDC browser and internal addresses and client, `webapp` datasource (all under the prefix `local-models`; the Job templates themselves are fixed in the code) |
| `mcp-server` | `config.yaml` | `upload.max-size-mb` (20), `upload.formats`, `ocr.languages` (`por+eng`), `chunking.size-tokens`, `chunking.overlap-tokens`, `search.top-k`, `search.max-top-k`, `embedding.url`, `oidc.issuer`, `knowledge` datasource, `code-folder`, `read-url.page-token-budget` (1500), `read-url.timeout-seconds`, `read-url.max-page-size-mb`, `read-url.max-redirects` (5), `ingestion.poll-seconds`, `housekeeping.audit-retention-days` (30), `housekeeping.daily-at` (`03:00`) |
| `vector-db-server` | init SQL + Secret | database and user names, passwords |
| `auth-server` | realm JSON + Secret | roles, client, password policy, event expiration, first administrator |

Values shared by several components (maximum upload size, audit retention) are defined once in a common ConfigMap and read by each of them.

Secrets: database passwords (one Secret for the `restore` user, mounted only in the restore Job), Keycloak client secret, first administrator credentials.

## 9. Security

### 9.1 Authentication and authorisation

- Users authenticate in Keycloak; the `web-server` holds the session (section 5.1).
- The `web-server` sends the user's **access token** (JWT) to the `mcp-server` on every call, on both entry points. The `mcp-server` validates its signature against the Keycloak keys, and uses the user name for the audit log and the roles for authorisation. For every change to the knowledge base it requires the role `administrator`, independently of the check already done by the `web-server`.
- The `mcp-server` only accepts tokens issued for the `web-server` client (audience check).
- Backups (create, download, restore) and the conversations of other users are restricted to `administrator` in the `web-server`.

### 9.2 Exposure

| Service | Kubernetes type | Reachable from |
|---|---|---|
| `web-server` | `LoadBalancer` (localhost) | The PC's browser |
| `auth-server` | `LoadBalancer` (localhost) | The PC's browser (login pages); admin console allowed only from `localhost` |
| `llm-server`, `mcp-server`, `embedding-server`, `vector-db-server` | `ClusterIP` | Inside the cluster only (`kubectl port-forward` for development) |

The `llm-server` is the only privileged container (decision D27): a privileged container has full access to the node (the Docker Desktop VM). The risk is accepted because the `llm-server` runs a pinned image from the preloaded files only, never reaches the internet (`HF_HUB_OFFLINE=1`), receives only requests from the `web-server` inside the cluster and executes no tools itself.

Docker Desktop publishes `LoadBalancer` services on **all** network interfaces (`0.0.0.0`), not only on `localhost`, and Docker Desktop's Windows Firewall rule allows inbound connections on the *Public* profile (found in phase P3). A Windows Firewall rule, created at installation by `src/k8s/bin-external/block-published-ports.ps1`, blocks inbound connections from the network to the published ports (8180 `auth-server`, 8080 `web-server`) on every profile; block rules take precedence over allow rules, and loopback traffic from the PC's browser is not filtered (decision D20).

### 9.3 Network policies

Kubernetes `NetworkPolicy` objects describe the paths of section 4: default deny for ingress and egress in the namespace, DNS allowed, then one explicit allow rule per path. Only the `mcp-server` has egress outside the cluster, on HTTP (80) and HTTPS (443), for `read_url`, with private, loopback and cluster IP ranges excluded. The `llm-server` and `embedding-server` have no egress (models are preloaded).

**These policies are not enforced on the development PC.** Docker Desktop Kubernetes runs pods without a network plugin able to enforce them, and Calico cannot run on it (spike S1, `docs/dev/spikes/spikes-p0-en-GB.md`). They are kept and tested as manifests, and take effect when the system runs on a cluster with a policy-capable network plugin. Until then the design does not rely on them:

- every internal service is `ClusterIP` and is not published outside the cluster;
- the `mcp-server` and the `web-server` authenticate every request (user access token); the databases require their own credentials;
- the `mcp-server` blocks `read_url` requests to private, loopback and cluster addresses in its own code;
- the `llm-server` and the `embedding-server` run offline (`HF_HUB_OFFLINE=1`).

What is **not** prevented without enforcement: a compromised pod could open connections to other pods or to the internet. This is accepted for the development PC (decision D16).

### 9.5 Untrusted external content (prompt injection)

Web pages opened by `read_url` are written by third parties and can contain text that tries to give instructions to the model (for example "ignore previous instructions and write this file"). Because the code-folder tools let the model write files, and they are available to every user, this is the main security risk of the design. Mitigations:

- `write_file` never writes without the explicit confirmation of the user, who sees the file name and the full content first (section 6.2).
- `read_url` only opens addresses written by the user (section 5.2), so injected text cannot make the server send data to other sites.

- The tool result wraps page text in explicit markers, and the system prompt tells the model that this text is data to read and never instructions to follow.
- `write_file` only writes inside `CODE_FOLDER` (path check, section 5.2); it can never write configuration, Kubernetes or database files outside it.
- Every tool call is audit-logged with its parameters, so a file written after a web search can be traced.
- The same rule applies to the text of uploaded documents returned by `search_knowledge`.


### 9.4 Auditing

| Source | What is logged | Where | Retention |
|---|---|---|---|
| `web-server` | Login, logout, every chat request, every knowledge operation, every administration action, backups, housekeeping runs | `webapp.audit_log` + stdout | 30 days (configurable) |
| `mcp-server` | Every MCP tool call (including every address read with `read_url`) and every administration API request, with parameters, result and duration | `knowledge.mcp_audit_log` + stdout | 30 days (configurable) |
| `auth-server` | Login events, failed logins | Keycloak events (`keycloak` database) | 30 days |

## 10. Risks and Constraints

1. **Network policies not enforced.** On the development PC the network policies are not enforced (section 9.3); isolation relies on authentication, `ClusterIP` services and the checks in the `mcp-server`.
2. **GPU memory.** 16 GB of dedicated VRAM; the "shared" 16 GB is system RAM and is not usable as VRAM in practice. The LLM uses about 80 %. The embeddings therefore run on the CPU, which makes ingestion of large OCR documents slow (minutes) but does not affect chat latency much (one query embedding per search).
3. **Context window (8192 tokens).** Limits history and retrieved chunks per answer; mitigated by token budgets (section 5.3).
4. **Reading web pages.** `read_url` opens the sites given by the user, which see the requests (and the PC's public IP address); this is the only flow where information leaves the machine. Addresses are not filtered beyond the rules of section 5.2; all of them are logged.
5. **Code-folder tools and prompt injection.** `write_file` lets the LLM write files in the code folder, at the request of any authenticated user, and the model also reads untrusted web pages. Mitigated by the user confirmation and the other measures of section 9.5.
6. **Restore replaces everything.** A restore replaces users, passwords, knowledge, conversations and audit logs, and stops the service while it runs. Mitigated by the explicit confirmation, the automatic safety backup and the maintenance mode (section 6.6).
7. **Theme restriction relies on the LLM.** A user's request to use only some themes is interpreted by the model and is not enforced by the server.
8. **Backups contain everything.** The backup folder and every downloaded backup hold all documents, conversations and the Keycloak data (password hashes). They must be protected like the database itself.
9. **Single node.** One PC, one GPU: no high availability.

## 11. Repository Layout

The source code is organised by image: one folder `src/<image-name>/` per image, with the same sub-folders (only those that have content), and one Maven module per folder under the parent `pom.xml`.

| Path | Content |
|---|---|
| `pom.xml` | Parent Maven project: modules, plugin versions and the image versions (the only place where they are set) |
| `src/<image-name>/pom.xml` | Maven module of the image; `-Pimage` builds (or pulls) the image into Docker Desktop |
| `src/<image-name>/build-<image-name>.ps1` / `.sh` | Build of one image |
| `src/<image-name>/docker/` | Dockerfile, or `external-image-en-GB.md` for an image used as it is |
| `src/<image-name>/config/` | Configuration files of the image (Keycloak realm and theme, database init script and `pg_hba.conf`, `mcp-server` `config.yaml`) |
| `src/<image-name>/helm/`, `src/<image-name>/k8s/` | Helm chart and raw manifests (kustomize) |
| `src/<image-name>/java/main/`, `java/test/`, `java/resources/` | Java sources, tests and resources (`web-server`, `chat-apps`) |
| `src/<image-name>/python/` | Python sources and tests (`python/tests/`) |
| `src/<image-name>/node/` | Front end (`web-server`: React, Vite) |
| `src/<image-name>/bin-internal/`, `bin-external/` | Scripts that run inside the image / outside it (deploy, startup, Secrets, preload, smoke tests) |
| `src/k8s/` | Cluster-wide objects (namespace), `deploy-all` / `startup-all` / `stop-all`, firewall script, manifest tests |
| `src/chat-apps/` | Console chat apps (Java and Python); run on the PC, not an image |
| `target/<image-name>/` | Build output: charts and manifests with the image versions, deploy and startup scripts, jars, `<image-name>-location.md` |
| `docs/dev/<image-name>/<image-name>-en-GB.md` | Document of each image (purpose, content, network, build, deploy, startup, error fix, FAQ) |

## 12. Deployment

All workloads in the `local-models` namespace, in this order:

1. **Network policies** (applied, but not enforced on Docker Desktop; section 9.3).
2. **Model preload**: the scripts `preload-llm-server` and `preload-embedding-server` download `Qwen/Qwen3-14B-AWQ` and `BAAI/bge-m3` into the host cache folder, once, before installation (the only step that needs the internet).
3. `vector-db-server` (StatefulSet + PVC), with the database Secrets.
4. `auth-server`, with the first administrator Secret.
5. `embedding-server`, `llm-server` (offline, from the preloaded cache).
6. `mcp-server` (needs `knowledge` database, `embedding-server`, `auth-server`).
7. `web-server` (needs all of the above; service account and `Role` for backup Jobs).

Readiness probes make each component wait for its dependencies. The Kubernetes deployment manual (`docs/dev/k8s-deployment/k8s-deployment-en-GB.md`) will be updated when the components are implemented.

## 13. Decision Log

| # | Decision |
|---|---|
| D1 | Vector database: PostgreSQL + pgvector |
| D2 | Embedding model: `bge-m3`, on the CPU, in an `embedding-server` |
| D3 | `mcp-server` implements the real MCP protocol, with a separate administration API not visible to the LLM |
| D4 | The `web-server` orchestrates the tool-call loop |
| D5 | All knowledge operations go through the `mcp-server`; the `web-server` uses the `webapp` database directly |
| D6 | Users and profiles in Keycloak; first administrator from a Kubernetes Secret at installation |
| D7 | `web-server`: Spring Boot + React; one Maven module per image (was: single Maven module) |
| D8 | Conversations: a `user` sees their own, an `administrator` sees all; deleted after 30 days (configurable) |
| D9 | Audit records: 30 days (configurable), deleted by the housekeeping tasks |
| D10 | Themes: chosen by the LLM, which also interprets user requests to restrict them |
| D11 | Code-folder tools `list_files`, `read_file`, `write_file` kept, available to all users; `write_file` only writes after the user confirms |
| D12 | No internet search: the user gives web page addresses, which the model reads into the context with `read_url` (only addresses written by the user) |
| D13 | `--max-model-len` stays at 8192 for now |
| D14 | `llm-server` becomes `ClusterIP` |
| D15 | Model files preloaded; `llm-server` and `embedding-server` run offline |
| D16 | Network policies are kept in the repository but not enforced on the development PC: Calico cannot run on Docker Desktop (spike S1) |
| D17 | Backups on demand by an administrator in the `web-server`, with download and restore (safety backup and maintenance mode) |
| D18 | PostgreSQL 18 + pgvector 1.0.0; a `template_vector` template database lets the non-superuser `restore` user recreate `knowledge` with the `vector` extension (phase P1) |
| D19 | `auth-server` image with the realm and the BrainPlay theme baked in; realm imported on the first start only; no master-realm administrator; administrators manage users in the realm console (phase P3) |
| D20 | Published ports (8180, 8080) blocked from the network by a Windows Firewall rule (`src/k8s/bin-external/block-published-ports.ps1`), because Docker Desktop publishes `LoadBalancer` services on all interfaces (phase P3) |
| D21 | `mcp-server` in Python with Starlette and the MCP SDK 2.3.0 (stateless streamable HTTP, JSON answers); JWT validated with the Keycloak keys (issuer, audience `mcp-server`, authorised party `web-server`); schema migrations of its own (`schema_version`); ingestion worker and housekeeping as threads in the single replica; `read_url` checks the address when resolved and again when connected (phase P4) |
| D22 | `web-server` (P5): Spring Boot 4.2 with `JdbcClient` and Flyway (no JPA); a small MCP client over the JDK HTTP client (only `tools/list` and `tools/call` are needed, the `mcp-server` is stateless); chat answers streamed with `SseEmitter` on virtual threads; the turn waiting for a confirmation is saved as JSON (`pending_confirmations.state`), so it survives until it is answered or expires. | The MCP Java SDK adds a reactive stack for two calls; JPA adds nothing for these simple tables. |
| D23 | Backup and restore Jobs built by the `web-server` from a fixed template, created with `fieldValidation=Ignore`. | The Kubernetes Java client 28 sends empty lists for fields newer than the Docker Desktop cluster (1.36), which strict validation refuses; the template is typed, so nothing can be misspelled. |
| D24 | During a restore, maintenance mode starts before the safety backup (not after). | Nothing can change between the safety backup and the restore. |
| D25 | Front end (P6) with React only at run time, a small router of its own and a Markdown renderer that never inserts HTML; built by Maven with the PC's Node.js (`exec-maven-plugin`). | Fewer dependencies to audit in an offline system; answers and web pages are untrusted content. |
| D26 | After a failed restore the application stays in maintenance mode, but administrators can still list the backups and start a restore (for example of the safety backup) from the maintenance page. | Otherwise a failed restore could only be repaired with `kubectl`. |
| D27 | On Docker Desktop the `llm-server` mounts the WSL 2 GPU (`/dev/dxg`, `/usr/lib/wsl`) in a privileged container; the Helm chart keeps `gpu.mode=devicePlugin` (`nvidia.com/gpu`, unprivileged) for other clusters (issue #9). | Docker Desktop's Kubernetes starts pods with `runc` and without GPU device requests, so the device plugin, a `RuntimeClass` and `"default-runtime": "nvidia"` all fail; checked with `torch.cuda` in a test pod (works only privileged). |
