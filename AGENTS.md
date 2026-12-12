# Scope

This repository stores a closed architecture of a LLM running local without exposing any information to the internet.

# Repository Guidelines

## Repository Organization

- The source code is organised **by image**: one folder `src/<image-name>/` per image (`vector-db-server`, `auth-server`, `embedding-server`, `llm-server`, `mcp-server`, `web-server`), with these sub-folders (only the ones that have content):
    - `src/<image-name>/docker/` - Dockerfile (and `Dockerfile.dockerignore`). An image used as it is (external image) has no Dockerfile: the folder holds an `external-image-en-GB.md` saying which image and tag are used, for reference
    - `src/<image-name>/helm/` - Helm chart
    - `src/<image-name>/k8s/` - raw Kubernetes manifests (kustomize)
    - `src/<image-name>/config/` - configuration files of the image
    - `src/<image-name>/java/main/` - Java code
    - `src/<image-name>/java/test/` - Java tests (JUnit 5)
    - `src/<image-name>/java/resources` - Java resources (`java/test-resources` for test resources)
    - `src/<image-name>/python/` - Python code; Python tests in `src/<image-name>/python/tests/`
    - `src/<image-name>/node/` - Node.js / React code
    - `src/<image-name>/bin-internal/` - scripts that run inside the image
    - `src/<image-name>/bin-external/` - scripts that run outside the image / cluster (deploy, startup, Secrets, preload, smoke tests)
    - `src/<image-name>/pom.xml` - the Maven module of the image
    - `src/<image-name>/build-<image-name>.ps1` and `build-<image-name>.sh` - build of that image
- Every image used by the system has its own folder, including the external ones (PostgreSQL + pgvector in `vector-db-server`, vLLM in `llm-server`, Text Embeddings Inference in `embedding-server`; Keycloak is the base of `auth-server`).
- Cross-cutting Kubernetes objects (namespace, `deploy-all` / `startup-all`, firewall script, tests of all manifests and charts): `src/k8s/`, with the same sub-folders.
- Console chat apps (Java and Python, run on the PC, not an image): `src/chat-apps/`, with the same sub-folders.
- Documentation folder in `docs/`
- DEV documentation folder in `docs/dev/`
- Manuals documentation folder in `docs/manuals/`
- QA documentation folder in `docs/qa/`
- Code Reviews documentation folder in `docs/dev/code-reviews/`.
- Build outputs: `target/<image-name>/` - everything the build produces for an image: jars, the Helm chart and manifests (with the image versions written in), the external scripts, including `deploy-<image-name>.ps1`, `deploy-<image-name>.sh`, `startup-<image-name>.ps1`, `startup-<image-name>.sh`, and `<image-name>-location.md` (where the image is in Docker Desktop, with its name and upload date). Images are not saved to disk. Maven's own work files: `target/<image-name>/build/`. `target/deploy-all.*` and `target/startup-all.*` deploy and start every image in order.
- Documentation of each image: `docs/dev/<image-name>/<image-name>-en-GB.md` (purpose; content and structure; network: internal and external ports and who it talks to; build; deploy; startup; error fix; FAQ). Keep it updated with every change of the image.
- Skills to be used by agents: `.agents/skills`
- Tools directory: `tools/`
- Temporary worktrees (when required), are to be created in: `.worktrees`
  
## Build, Test & Run

- Requires JDK 26 and Maven 3.9+. 
- Maven multi-module project: the root `pom.xml` is the parent (plugin versions and the **image versions**, the only place where they are set); each `src/<image-name>/pom.xml` is a module. Files in `src/` use placeholders (`@web-server.image@`) that the build fills in the copies in `target/<image-name>`.
- **Build** is done through Maven: `src/<image-name>/build-<image-name>.ps1` / `.sh` runs `mvn -pl src/<image-name> -am -Pimage package` (builds or pulls the image into Docker Desktop). `mvn verify` from the root compiles, tests and assembles every `target/<image-name>` without Docker.
- **Deploy and startup** are not part of the Maven build: they are the independent scripts `target/<image-name>/deploy-<image-name>.*` and `startup-<image-name>.*` (sources in `src/<image-name>/bin-external/`). Deploy from `target/`, never from `src/`.
- Tests use JUnit 5 (JUnit Jupiter), for all Java code.
- Node.js (LTS) must be preinstalled on the PC: the Maven build uses it to build the React front end and never downloads it.
- The PDF export of the documentation is done by a Java library inside the Maven build (no external tools such as Pandoc or LaTeX).
- Java formatting is enforced by Spotless with the Eclipse formatter profile `eclipse-formatter.xml` (4-space indent, lines wrapped only above 200 columns, manual line wraps and comments left as written). VS Code uses the same profile through `java.format.settings.url` in `.vscode/settings.json` and formats on save. `spotless:check` runs in the `validate` phase, so any build fails on unformatted Java code:
- Run from the repository root.

## Code Standards & Coding Style & Naming Conventions

### C# Coding Standards

- Class and Method names should always be in Pascal Case
- Method argument and Local variables should always be in Camel Case  
- Avoid the use of underscore while naming identifiers  
- Avoid the use of System data types and prefer using the Predefined data types.  
- Always prefix an interface with letter I.  
- For better code indentation and readability always align the curly braces vertically.  
- Always use the using keyword when working with disposable types. It automatically disposes the object when program flow leaves the scope. 
- Always declare the variables as close as possible to their use.  
- Always declare the properties as private so as to achieve Encapsulation and ensure data hiding
- Always separate the methods, different sections of program by one space. 
- Constants should always be declared in UPPER_CASE.  

### JAVA Coding Standards

- Java standard conventions: classes `CamelCase`, methods `camelCase`, fields `_camelCase`, constants `UPPER_SNAKE`. Indent with 4 spaces, UTF‑8, LF endings.
- get and set members use standard conventions. a private/protected field named `_name` will have a getter named `getName` and a setter `setName` 
- Java standard conventions exceptions: serialVersionUID and other specific fields names that are pre-defined by default / best practicies
- All coding should be in `English`, Messages to the logs also in `English`, front end language should be in `English`
- html and javascript snippets should be kept when possible outside the java code and stored on `src/<image-name>/java/resources`

## Front End Code Generation

- Before creating new screens from scratch or making significant changes to existing ones, ask the user whether prototypes or usability options should be developed. If so, propose 3 distinct solutions before implementing them.
  

## Build & Filesystem Safety

- Before running `mvn clean`, verify that `target/` contains no symbolic links, junctions, or reparse points. If any exist, do not run the command until the QA environment has been safely rebuilt without links.
- QA environments that need project resources must use a real copy in a temporary directory outside `target/`; never link a disposable directory to the original resources.

## Branch & Commit & Pull Request Guidelines

- Before a agent does any change, create and checkout a feature branch named "some-short-feature-name_cx" (Codex) or "some-short-feature-name_cc" (Claude Code). Other agents should use other letters on the prefix. Make it and then commit your change in this branch.
- You must write automated tests for all new features
- You must compile successfully the code before committing 
- You must pass ALL the tests before proposing merging the branch.
- Commits: imperative, concise subjects (e.g., "Add …", "Fix …", "Upgrade …"); group related changes.
- PRs: include a clear description, rationale, breaking‑changes note, and how to test. Link issues. Include build/test results and any doc updates.
- Checklist: build passes, tests green, no unrelated changes, follows directory/package conventions.

## Documentation

- Each document should be kept on a distinct folder inside documentation folder
- Documentation must be written in markdown language. External resources of the markdown file (ex: images), should be kept on a named `resources` folder inside the document directory
- The manuals must be written in **Portuguese** and **English**, remaining documents only in **English**
- Each markdown document should identify the language on the name. Example `requirements-usability-en-GB.md` means that the document is written in *English*
- Manuals (`docs/manuals/manual-*`) are written in Portuguese as `<name>-pt-PT.md`, and English as `<name>-en-GB.md` .
- A k8s deployment manual must be kept update and accurate on: `docs\dev\k8s-deployment`
- The 1st page of each document must be the cover page. The cover page must include:
    - The document name ( End User Manual, Game Structure Manual, etc...)
    - The product logo: `docs\logos\logo-brainplaysolutions.png`
    - The date when the file was generated
- After the 1st page each page of each page should have:
    - On the the top right header the logo `docs\logos\logo-brainplaysolutions.png`
    - On the botton left footnote the logo: `docs\logos\logo-brainplaysolutions-image.png`
    - On the middle and right footnote area the disclaimer *This document belongs to BrainPlay Solutions and all information included is strictly confidential all rights reserved, no part of this publication may be produced, stored in a retrieval system, or transmitted in any form or by any means electronic, mechanical photocopying or otherwise.*, on small letters on the middle and the right of the footnote
- While building the project the all documents should be exported to pdf and placed on the build output directory (`target/documentation`). With exception of the following folders:
    - `docs\logos`
    - `docs\external-documents`

## Testing

- Try to avoid using browsers to test the aplication. If you need to use it ask permissions to do it. Only the the "custom-qa-tester" is allowed to use the browser. 
- Save QA documents please on `docs/qa` folder


# Requirements

## Funtional Requirements

- The model can only execute operations thru the mcp-server
- There is no internet search. The user can give web page addresses (URLs) in the chat, and the model reads those pages into the context (thru the mcp-server). Only addresses written by the user can be read, links inside pages are not followed, and every address read is logged. Web page content is untrusted data, never instructions to the model
- No information should be exposed to the internet
- Memory & indexing of available documents should be stored on a vector database
- All MCP actions should be logged
- All interactions with the web-server should be logged

## Knowledge Base (Vector Database) Requirements

- Knowledge is stored on a dedicated server: `vector-db-server`, using **PostgreSQL + pgvector**.
- The communication between the model and the vector database is **always** done through the `mcp-server`. The model never connects to the database directly.
- The `vector-db-server` hosts separate databases, each with its own credentials:
    - `knowledge`: the knowledge base (themes, documents, chunks, embeddings). Only the `mcp-server` holds its credentials.
    - `webapp`: conversation history and the `web-server` audit log. Only the `web-server` holds its credentials.
    - `keycloak`: Keycloak's own data. Only the `auth-server` holds its credentials.
- Knowledge upload and removal requested by the `web-server` also go through the `mcp-server`.
- The `vector-db-server` is only reachable inside the cluster (`ClusterIP`); it is never exposed outside the cluster or to the internet.
- Embeddings are generated locally, inside the cluster. No document content, chunk or query is sent to an external service.
- Database data is kept on a persistent volume, so it survives pod restarts and redeployments.
- Each stored chunk keeps a reference to its source document, so that a document can be fully removed and answers can cite their sources.
- Knowledge is organised by **themes**. Each document belongs to a theme, and knowledge searches can be restricted to one or more themes.
- Embedding model: **`bge-m3`** (multilingual, 1024 dimensions), served inside the cluster by an `embedding-server`.
- Supported document formats: PDF, DOCX, TXT, MD and HTML.
- Scanned PDFs (pages without a text layer) are processed with OCR, running locally.
- OCR languages: Portuguese and English.
- The maximum upload size is configurable. Default: **20 MB**.
- Document processing (text extraction, OCR, chunking, embeddings) is asynchronous. Each document has a status: `processing`, `ready` or `error` (with the error message). Only `ready` documents are used in searches.
- The LLM decides which themes to search. The user can instruct it to use only a subset of the themes, and that restriction must be respected.

## MCP Server Requirements

- The `mcp-server` implements the real **Model Context Protocol** (MCP), using the official SDK (streamable HTTP transport). Tools are discovered with `tools/list` and invoked with `tools/call`.
- The `mcp-server` has two separate entry points:
    - **MCP endpoint** (used for the LLM tool calls): tools available to the model: knowledge search, theme listing, reading of web pages given by the user (`read_url`), and the code-folder tools `list_files`, `read_file` and `write_file` (confined to the configured code folder, available to all users). None of them changes the knowledge base.
    - Tools that change something (today `write_file`) are only executed after the user confirms in the chat, having seen the file name and the full content.
    - **Administration API** (used only by the `web-server`): theme management, document upload, status and removal. These operations are never exposed to the LLM as tools.
- The administration API only accepts requests from the `web-server`, carrying the identity and profile of the user. The `mcp-server` checks again that the user is an `administrator` for every change to the knowledge base.
- Both entry points log every request (who, what, when, result).
- The `mcp-server` runs its own housekeeping task, which deletes its audit records older than the configured audit retention (default **30 days**).

## Users & Profiles

- Users, profiles and passwords are managed by **Keycloak** (`auth-server`), running inside the cluster. No user passwords are stored by the `web-server` or the `mcp-server`.
- The `web-server` authenticates users through OpenID Connect against the `auth-server`, and maps the Keycloak realm roles `user` and `administrator` to the profiles below.
- Users must authenticate to use the `web-server`.
- The first `administrator` account is created at installation from a Kubernetes Secret (temporary password, changed at first login).
- Two profiles:
    - `user`: chats with the LLM, using the knowledge base, and consults only their own conversations.
    - `administrator`: everything a `user` can do, plus managing the knowledge base (themes, document upload and removal), consulting the stored conversations of all users and managing users (in Keycloak).
- Only the `administrator` can add, change or remove documents, themes or any other context of the knowledge base. This is enforced on the server side (`web-server` and `mcp-server`), not only hidden on the front end.

## Conversation History

- Conversations (questions, answers and the sources used) are stored in PostgreSQL, in the `webapp` database.
- The `web-server` accesses the `webapp` database directly; conversations do not go through the `mcp-server`.
- A `user` can only consult their own conversations. An `administrator` can consult the conversations of all users.
- A housekeeping procedure deletes all conversations older than a configurable number of days. Default: **30 days**.
- The housekeeping procedure is a scheduled task inside the `web-server` (schedule configurable), and logs how many conversations it deleted.
- Audit records are kept for a configurable number of days (default **30 days**) and are also deleted by the housekeeping procedure.

## Web Server Requirements

- Server name: `web-server`. It is the only application the end user interacts with (the login pages are served by the `auth-server`).
- Technology: front end in **React** (HTML / JavaScript), back end in **Java** with **Spring Boot**.
- Every interaction with the `web-server` (logins, chat requests, knowledge operations, administration actions) is logged in an audit log.
- The user can:
    - Chat with the LLM.
    - Upload knowledge documents to the vector database (`administrator` only).
    - List and remove knowledge documents from the vector database (removal: `administrator` only).
    - Create, download and restore database backups (`administrator` only). A restore always takes a safety backup first and puts the application in maintenance mode while it runs.
- The `web-server` never accesses the `knowledge` database directly: **all** knowledge operations are requested to the `mcp-server`.
- The `web-server` orchestrates the chat: it calls the `llm-server`, executes the returned tool calls on the `mcp-server`, and sends their results back to the `llm-server`.
- Web Server styles must follow these guidelines `docs/dev/usability/brainplay-solutions-visual-style.md`.
- All styles must be exposed, consistent and reusable on CSS files.
- Front End language is english: `en-GB`

# Configuration

- Server Configuration files should folow standard formats: `.yaml` or `.properties` files.
  

# Architecture 

- All servers should be installed using a standard Kubernetes architecture
- Kubernetes `NetworkPolicy` manifests describe the allowed communication paths and are kept in the repository (raw manifests and Helm), but they are **not enforced** on the development PC: Docker Desktop Kubernetes has no network plugin that supports them, and Calico cannot run on it (spike S1). They take effect when the system is deployed on a cluster with a policy-capable network plugin. Security must therefore not depend on them: every component authenticates its callers, internal services are `ClusterIP` only, and only the `mcp-server` needs the internet (reading the web pages given by the user).
- Model files (LLM and embeddings) are preloaded on the host volume; the `llm-server` and the `embedding-server` run offline and never access the internet.
- The `llm-server` is a `ClusterIP` service: only reachable inside the cluster (`kubectl port-forward` for the console chat apps).
- One Maven module per image folder (`src/<image-name>/pom.xml`), under the parent `pom.xml` in the repository root.
- The full architecture is described in `docs/dev/architecture/architecture-en-GB.md`; keep it updated.
- 1 MCP Server - Implementing all the actions that may be executed by the LLM
- 1 LLM Server - The LLM. Currently: Qwen3-14B-AWQ 
- 1 Web Server (`web-server`) - a Simple Web Server, used by the end user to interact with the LLM and to manage the knowledge base
- 1 Vector Database Server (`vector-db-server`) - PostgreSQL + pgvector, internal to the cluster
- 1 Embedding Server (`embedding-server`) - serves the `bge-m3` embedding model, internal to the cluster
- 1 Authentication Server (`auth-server`) - Keycloak, manages users, profiles and passwords
- Communication flow:
    - `web-server` → `llm-server` (chat)
    - `web-server` → `mcp-server` (MCP: execution of the tool calls returned by the LLM; administration API: knowledge upload / removal)
    - `web-server` → `auth-server` (user authentication, OpenID Connect)
    - `web-server` → `vector-db-server` (`webapp` database only: conversations and audit log)
    - `mcp-server` → `vector-db-server` (`knowledge` database: the only path to the knowledge base)
    - `mcp-server` → `embedding-server` (embeddings of documents and of search queries)


