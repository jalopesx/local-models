# mcp-server

## Purpose

The `mcp-server` is the only way the model acts on anything. It implements the real Model Context Protocol (official Python SDK, streamable HTTP transport) and has two entry points:

- **MCP endpoint** `/mcp/` (the LLM's tool calls, executed by the `web-server`): `list_themes`, `search_knowledge`, `read_url` (only addresses the user wrote; links are not followed; content is untrusted data), `list_files`, `read_file` and `write_file` (confined to the code folder; `write_file` runs only after the user confirmed it in the chat). No tool changes the knowledge base.
- **Administration API** `/admin/api/` (only for the `web-server`): themes, document upload, status and removal. Every change is checked again for the `administrator` role.

Both need a user's access token from the `auth-server` and log every request (who, what, when, result) in the `knowledge` database (`mcp_audit_log`) and in the pod log. A housekeeping task deletes audit records older than 30 days (every day at 03:00 UTC). Uploaded documents are processed in the background: text extraction (PDF, DOCX, TXT, MD, HTML; Tesseract OCR in Portuguese and English for scanned pages), chunking, embeddings from the `embedding-server`; status `processing`, `ready` or `error`.

## Content and structure

The image is built locally from `python:3.12-slim-trixie` with Tesseract OCR (`por`, `eng`), the pinned Python dependencies, the `mcp_server` package and its default configuration. It runs as the non-root user 10001: `python -m mcp_server`.

```text
src/mcp-server/
├── pom.xml                         Maven module (-Pimage: docker build + location file)
├── build-mcp-server.ps1/.sh        build of this folder
├── docker/Dockerfile               image (build context: src/mcp-server)
├── docker/Dockerfile.dockerignore  only the application, its requirements and config.yaml are sent to Docker
├── config/config.yaml              configuration (the original; cluster addresses, limits, retention, OCR languages)
├── python/
│   ├── mcp_server/                 the application (app, tools, admin_api, ingestion, extraction, audit, ...)
│   │   └── migrations/             SQL of the knowledge database (applied on start, table schema_version)
│   ├── requirements.txt            pinned dependencies
│   ├── requirements-test.txt       test dependencies (also used by every Python test of the repository)
│   └── tests/                      unit tests (test_mcp_*.py) and the integration test itest_mcp_server.py
├── helm/  k8s/                     Helm chart and raw manifests (files/config.yaml = copy of config/config.yaml)
└── bin-external/                   deploy and startup scripts (copied to target/mcp-server)
```

After a change of `config/config.yaml`, copy it to `helm/files/` and `k8s/files/` (the tests fail while they differ).

## Network

| Port | Where | Exposed as |
|---|---|---|
| 5000 | container (HTTP: `/mcp/`, `/admin/api/`, `/health`, `/health/ready`) | Service `mcp-server`, `ClusterIP` 5000: `http://mcp-server.local-models.svc.cluster.local:5000` |

- **Inbound:** only the `web-server` (MCP tool calls and administration API, with the user's token).
- **Outbound:** the `vector-db-server` (database `knowledge`, user `mcp`, password from the Secret `vector-db-mcp`); the `embedding-server` (`:8080`); the `auth-server` keys (`jwks-url`, `:8180`); and **the internet**, HTTP/HTTPS only, for `read_url` (the only component that needs it; private, loopback and cluster addresses are blocked).
- Volume: the code folder `C:\work\local-models\src` (host path) → `/app/code_folder`.

## Build

```powershell
.\src\mcp-server\build-mcp-server.ps1
```

It runs `mvn -pl src/mcp-server -am -Pimage package`: copies `helm/`, `k8s/` and `bin-external/` to `target/mcp-server/` (image version from the `pom.xml`), runs `docker build --tag mcp-server:<tag> --file docker/Dockerfile src/mcp-server` and writes `target/mcp-server/mcp-server-location.md` (image name, ID and when it was uploaded to Docker Desktop).

## Deploy

Deploy the `vector-db-server`, `auth-server` and `embedding-server` first. From `target/mcp-server`:

```powershell
.\deploy-mcp-server.ps1                # Helm (default); -Mode k8s for the raw manifests; -Registry host:port for another cluster
```

The configuration is mounted from the ConfigMap `mcp-server-config`. After a change with the raw manifests: apply again, then `kubectl -n local-models rollout restart deploy/mcp-server` (Helm restarts it by itself).

## Startup

```powershell
.\startup-mcp-server.ps1
```

Scales the Deployment to 1 replica if needed and waits until it is ready (at most 600 s). On start it creates or updates its tables in the `knowledge` database. Check:

```powershell
kubectl -n local-models exec deploy/mcp-server -- python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/health/ready').read().decode())"
```

## Error fix

| Symptom | Cause and fix |
|---|---|
| `/health/ready` fails, log: database error | The `vector-db-server` is not ready, or the `vector-db-mcp` Secret differs from the database password. |
| Every call answers 401 | The token cannot be checked: the `auth-server` is not ready, or `oidc.issuer` / `jwks-url` in `config.yaml` do not match it. |
| Documents stay in `error` | The status message says why (unsupported format, too large, embedding-server unreachable, OCR failure). Fix it and upload again. |
| `read_url` refused | The address was not written by the user, or it resolves to a private or cluster address (blocked by design). |
| `test_mcp_server_config_copies_are_identical` fails | Copy `config/config.yaml` to `helm/files/` and `k8s/files/`. |

Audit records:

```powershell
kubectl -n local-models exec statefulset/vector-db-server -- psql -U postgres -d knowledge -c "select timestamp, user_name, action, result from mcp_audit_log order by id desc limit 20"
```

## FAQ

**Can the model change the knowledge base?** No. Knowledge changes exist only in the administration API, which is not an MCP tool and checks the `administrator` role on every request.

**What is the maximum upload size?** 20 MB by default (`upload.max-size-mb` in `config.yaml`).

**Tests:** `python -m unittest discover -s src/mcp-server/python/tests` (unit tests with fakes; the OCR test needs Tesseract; install `src/mcp-server/python/requirements-test.txt`). `python -m unittest discover -s src/mcp-server/python/tests -p "itest_*.py"` (needs Docker) starts the database, the auth-server, a fake embedding-server and the image, and checks upload, OCR, search by theme, permissions, audit and housekeeping.
