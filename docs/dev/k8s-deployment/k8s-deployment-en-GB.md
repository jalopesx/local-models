# Kubernetes Deployment (Docker Desktop)

Six services in the `local-models` namespace of the Docker Desktop Kubernetes cluster, on one PC (RTX 5060):

| Service | Image | Kubernetes Service | Address |
|---|---|---|---|
| `llm-server` | `vllm/vllm-openai:v0.34.0` (Qwen/Qwen3-14B-AWQ, GPU) | `ClusterIP` 8000 | `http://llm-server.local-models.svc.cluster.local:8000/v1` (inside the cluster only; from the PC with `kubectl port-forward`) |
| `embedding-server` | `ghcr.io/huggingface/text-embeddings-inference:cpu-1.10.1` (BAAI/bge-m3, CPU) | `ClusterIP` 8080 | `http://embedding-server.local-models.svc.cluster.local:8080` (inside the cluster only) |
| `mcp-server` | `mcp-server:2.0` (built locally: MCP tools, knowledge-base administration API, Tesseract OCR) | `ClusterIP` 5000 | `http://mcp-server.local-models.svc.cluster.local:5000` (inside the cluster only) |
| `auth-server` | `auth-server:1.0` (built locally: Keycloak 26.6.3, realm `local-models`, BrainPlay login theme) | `LoadBalancer` 8180 → 8080 | `http://localhost:8180` (browser); `http://auth-server.local-models.svc.cluster.local:8180` (inside the cluster) |
| `vector-db-server` | `pgvector/pgvector:1.0.0-pg18-trixie` (PostgreSQL 18 + pgvector) | `ClusterIP` 5432 | `vector-db-server.local-models.svc.cluster.local:5432` (inside the cluster only) |
| `web-server` | `web-server:1.0` (built locally: Spring Boot, chat, knowledge administration, conversations, audit, backups) | `LoadBalancer` 8080 | `http://localhost:8080` (browser) |

The `llm-server` pod gets the mcp-server address in the `MCP_SERVER_URL` environment variable.

Volumes (Docker Desktop exposes `C:` at `/run/desktop/mnt/host/c`):

- mcp-server: `C:\work\local-models\src` → `/app/code_folder` (`code-folder` in its `config.yaml`)
- llm-server: `%USERPROFILE%\.cache\huggingface` → `/root/.cache/huggingface` (preloaded model files, read-only)
- embedding-server: `%USERPROFILE%\.cache\huggingface\hub` → `/data` (preloaded model files, read-only)
- vector-db-server: persistent volume claim `data-vector-db-server-0` (10 Gi, storage class `hostpath`) → `/var/lib/postgresql`
- web-server: `C:\work\local-models-backups` → `/backups` (read-only; the backup Jobs write there). Created on the first start.

Files:

- Raw manifests: `src/infra/k8s/namespace/`, `src/infra/k8s/vector-db-server/`, `src/infra/k8s/auth-server/`, `src/infra/k8s/mcp-server/`, `src/infra/k8s/embedding-server/`, `src/infra/k8s/llm-server/`, `src/infra/k8s/web-server/` (with a `kustomization.yaml` each)
- Helm charts: `src/infra/helm/vector-db-server/`, `src/infra/helm/auth-server/`, `src/infra/helm/mcp-server/`, `src/infra/helm/embedding-server/`, `src/infra/helm/llm-server/`, `src/infra/helm/web-server/`
- Model preload: `src/bin/preload-models.ps1`; smoke test: `src/bin/smoke-test-models.ps1`
- Database initialisation: `config/vector-db-server/` (`initdb/10-databases.sh`, `pg_hba.conf`). The raw manifests and the Helm chart each keep a copy in their `files/` folder; after changing a file in `config/`, copy it to both (the tests fail while they differ).
- Deploy scripts (all services): `src/infra/k8s/deploy.bat`, `src/infra/helm/deploy.bat`
- Image build: `src/infra/docker/deploy.bat` builds `mcp-server:2.0` (Dockerfile in `src/infra/docker/mcp-server/`, sources passed as the named build context `mcp-src`) and `auth-server:1.0` (Dockerfile in `src/infra/docker/auth-server/`, build contexts `auth-config` = `config/auth-server` and `logos` = `docs/logos`) and `web-server:1.0` (Dockerfile in `src/infra/docker/web-server/`, build context `web-jar` = `target`: run `mvn verify` first)
- Keycloak realm and login theme: `config/auth-server/` (`realm-local-models.json`, `themes/brainplay/`), baked into the `auth-server` image

## Prerequisites

1. Docker Desktop → Settings → Kubernetes → *Enable Kubernetes* with the **kubeadm** provisioning method
   (the `/run/desktop/mnt/host/c` paths are for that mode; Docker Desktop's *kind* mode does not see them).
2. `kubectl config use-context docker-desktop`
3. GPU in Kubernetes: nothing to install. Docker Desktop's Kubernetes starts every pod with `runc`, so neither the NVIDIA device plugin nor Docker's `nvidia` runtime (`"default-runtime": "nvidia"`) can give a pod the GPU (issue #9). The llm-server mounts the GPU of WSL 2 directly from the node instead: the device `/dev/dxg` and the driver libraries `/usr/lib/wsl`, which needs a **privileged** container (decision D27). Requirement: the NVIDIA driver for Windows with WSL support (check with `nvidia-smi` in PowerShell). If an older install added the NVIDIA device plugin (`nvidia-device-plugin-daemonset` in `kube-system`), it is no longer needed: `kubectl delete -f https://raw.githubusercontent.com/NVIDIA/k8s-device-plugin/v0.17.0/deployments/static/nvidia-device-plugin.yml`.

   On a cluster with the NVIDIA device plugin (not Docker Desktop), install the Helm chart with `--set gpu.mode=devicePlugin`: the pod then asks for `nvidia.com/gpu` and is not privileged.
4. Build the mcp-server, auth-server and web-server images into Docker Desktop's image store (the cluster uses them with `imagePullPolicy: IfNotPresent`). The web-server image needs its jar, so build the Java project first (it also builds the React front end with the Node.js installed on the PC, which must be on the `PATH`):

   ```powershell
   mvn verify
   ```

   ```powershell
   .\src\infra\docker\deploy.bat
   ```

5. Database passwords: create the six Secrets `vector-db-postgres`, `vector-db-mcp`, `vector-db-webapp`, `vector-db-keycloak`, `vector-db-backup` and `vector-db-restore` (key `password`, random values, never printed, never in Git):

   ```powershell
   .\src\bin\create-vector-db-secrets.ps1
   ```

   The script creates the namespace if needed and never changes an existing Secret.

   Then the auth-server Secrets: `auth-server-web-client` (key `secret`, the web-server client secret) and `auth-server-first-admin` (keys `username` and `password`, the first administrator with a temporary password that always satisfies the realm password policy):

   ```powershell
   .\src\bin\create-auth-server-secrets.ps1 -AdminUsername admin
   ```

7. Block the published ports from the network (once per PC, in a PowerShell window opened with *Run as administrator*). Docker Desktop publishes `LoadBalancer` services (`auth-server` 8180, later `web-server` 8080) on **all** network interfaces, and its own firewall rule allows inbound connections on the *Public* profile. This rule blocks them from the network on every profile; the browser on the PC is not affected (loopback traffic is not filtered):

   ```powershell
   .\src\bin\block-published-ports.ps1
   ```

   Check: `Get-NetFirewallRule -DisplayName "local-models: block inbound to published ports"`. Remove: `.\src\bin\block-published-ports.ps1 -Remove`.

   > **Known issue ([#11](https://github.com/jalopesx/local-models/issues/11)):** the rule has not been applied on the development PC yet, so port 8180 can still be reached from the local network there.

6. Model files and images (the only step that needs the internet; run it once, and again only to change a model or an image):

   ```powershell
   .\src\bin\preload-models.ps1
   ```

   It pulls the vLLM and Text Embeddings Inference images and downloads `Qwen/Qwen3-14B-AWQ` (about 10 GB) and `BAAI/bge-m3` (ONNX files, about 2.2 GB) into `%USERPROFILE%\.cache\huggingface`. Files already there are not downloaded again. Afterwards the `llm-server` and the `embedding-server` run offline (`HF_HUB_OFFLINE=1`, cache mounted read-only): if a file is missing they fail to start instead of downloading it.

Stop the `docker run` from `src/bin/run-Qwen3-14B-AWQ.ps1` first: it holds the GPU and port 8987.

## Deploy with raw manifests

```powershell
kubectl apply -k src/infra/k8s/namespace
kubectl apply -k src/infra/k8s/vector-db-server
kubectl apply -k src/infra/k8s/auth-server
kubectl apply -k src/infra/k8s/mcp-server
kubectl apply -k src/infra/k8s/embedding-server
kubectl apply -k src/infra/k8s/llm-server
kubectl apply -k src/infra/k8s/web-server
```

The namespace has its own folder (`src/infra/k8s/namespace/`), so removing a service never removes the namespace.

Remove a service: `kubectl delete -k src/infra/k8s/web-server`, `kubectl delete -k src/infra/k8s/llm-server`, `kubectl delete -k src/infra/k8s/embedding-server`, `kubectl delete -k src/infra/k8s/mcp-server`, `kubectl delete -k src/infra/k8s/auth-server` or `kubectl delete -k src/infra/k8s/vector-db-server`. This keeps the database volume and the Secrets (see [vector-db-server](#vector-db-server)).

> **Warning:** `kubectl delete -k src/infra/k8s/namespace` (or `kubectl delete namespace local-models`) deletes **everything** in the namespace: all services, the Secrets with the database passwords and the database volume with all its data. It cannot be undone. Use it only to erase the whole installation.

## Deploy with Helm

```powershell
helm upgrade --install vector-db-server src/infra/helm/vector-db-server -n local-models --create-namespace
helm upgrade --install auth-server src/infra/helm/auth-server -n local-models
helm upgrade --install mcp-server src/infra/helm/mcp-server -n local-models
helm upgrade --install embedding-server src/infra/helm/embedding-server -n local-models
helm upgrade --install llm-server src/infra/helm/llm-server -n local-models
helm upgrade --install web-server src/infra/helm/web-server -n local-models
```

Remove: `helm uninstall web-server -n local-models`, `helm uninstall llm-server -n local-models`, `helm uninstall embedding-server -n local-models`, `helm uninstall mcp-server -n local-models`, `helm uninstall auth-server -n local-models` and `helm uninstall vector-db-server -n local-models`.
Use one method or the other, not both: they create the same objects.

## Check

```powershell
kubectl -n local-models get pods,svc
kubectl -n local-models logs -f deploy/llm-server
.\src\bin\smoke-test-models.ps1
kubectl -n local-models exec deploy/mcp-server -- python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/health/ready').read().decode())"
kubectl -n local-models exec statefulset/vector-db-server -- psql -U postgres -c "\l"
```

The last command lists the databases `knowledge`, `webapp`, `keycloak` and `template_vector`. It uses the local socket inside the pod: the `postgres` superuser has no network access.

## vector-db-server

- **Users:** `mcp` → `knowledge`, `webapp` → `webapp`, `keycloak` → `keycloak`, each only on its own database; `backup` reads the three databases and cannot write; `restore` can drop and recreate them. Any other combination is rejected by `pg_hba.conf`.
- **Data:** the volume `data-vector-db-server-0` is kept when the pod or the StatefulSet is deleted, by `kubectl delete -k src/infra/k8s/vector-db-server` and by `helm uninstall vector-db-server`. It is deleted (with all data, irreversibly) only by `kubectl -n local-models delete pvc data-vector-db-server-0` or by deleting the `local-models` namespace.
- **Passwords are read only on the first start** (empty volume). Changing a Secret later does not change the database password. To change one, change it in the database first, then update the Secret and restart the component that uses it:

  ```powershell
  kubectl -n local-models exec -it statefulset/vector-db-server -- psql -U postgres -c "\password mcp"
  ```

- **Connect from the PC (development only):**

  ```powershell
  kubectl -n local-models port-forward svc/vector-db-server 5432:5432
  ```

- **Tests:** `python -m unittest discover -s src/python -p "itest_*.py"` starts a disposable container with `config/vector-db-server` and checks every user's access rules (needs Docker).

## mcp-server

- **Entry points** (both need a user's access token from the auth-server, sent by the web-server): the MCP endpoint `/mcp/` (tools `list_themes`, `search_knowledge`, `read_url`, `list_files`, `read_file`, `write_file`) and the administration API `/admin/api/` (themes and documents; changes need the `administrator` role). Health: `/health` (alive) and `/health/ready` (database reachable).
- **Configuration:** `src/python/mcp-server/config.yaml`, mounted from the ConfigMap `mcp-server-config`. The raw manifests and the Helm chart keep a copy in their `files/` folder; after changing the original, copy it to both (the tests fail while they differ), then apply and restart: `kubectl -n local-models rollout restart deploy/mcp-server` (Helm restarts it by itself). The database password comes from the Secret `vector-db-mcp`.
- **Database:** on start, the mcp-server creates or updates its tables in the `knowledge` database (`src/python/mcp-server/mcp_server/migrations/`, table `schema_version`).
- **Documents:** an upload returns at once with status `processing`; a background worker extracts the text (Tesseract OCR, Portuguese and English, for scanned PDF pages), splits it into chunks, gets their embeddings from the embedding-server and sets the status `ready`, or `error` with the message.
- **Audit:** every MCP call, administration request, refused token and document processing is in the table `mcp_audit_log` and in the pod log (JSON lines). Records older than 30 days are deleted every day at 03:00 (UTC). Show the latest:

  ```powershell
  kubectl -n local-models exec statefulset/vector-db-server -- psql -U postgres -d knowledge -c "select timestamp, user_name, action, result from mcp_audit_log order by id desc limit 20"
  ```

- **Tests:** `python -m unittest discover -s src/python` (unit tests, fakes for the database and the embedding-server; the OCR test needs Tesseract). The integration test `src/python/itest_mcp_server.py` (needs Docker) starts the database, the auth-server, a fake embedding-server and the mcp-server image, signs users in to Keycloak and checks upload, OCR, search by theme, permissions, audit and housekeeping.

## auth-server

- **Addresses:**
  - login pages and the user's account: `http://localhost:8180/realms/local-models/account`;
  - user management for administrators (realm administration console): `http://localhost:8180/admin/local-models/console/`;
  - token issuer (used by the web-server and the mcp-server to validate tokens): `http://localhost:8180/realms/local-models`. Pods call Keycloak at `http://auth-server.local-models.svc.cluster.local:8180`; the token and key endpoints then use that internal address, while the issuer stays the same (`KC_HOSTNAME_BACKCHANNEL_DYNAMIC`).
- **First sign-in:** the first administrator signs in with the user name and the temporary password from the Secret, and must choose a new password at once. Show them with:

  ```powershell
  [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n local-models get secret auth-server-first-admin -o jsonpath='{.data.username}')))
  [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n local-models get secret auth-server-first-admin -o jsonpath='{.data.password}')))
  ```

- **Users:** administrators create users in the realm administration console (*Users → Add user*, then *Credentials → Set password* with *Temporary* on). Every new user gets the `user` role; give the `administrator` role in *Role mapping*.
- **Realm import on the first start only:** the realm, the client secret and the first administrator are read from the image and the Secrets only when the `keycloak` database is empty. Changing a Secret later changes nothing in Keycloak; change the value in the console instead (for the client secret: *Clients → web-server → Credentials*, then update the Secret for the web-server).
- **Master realm:** no master administrator is created, so the master administration console cannot be used. To recover access in an emergency, create a temporary one with `kubectl -n local-models exec -it deploy/auth-server -- /opt/keycloak/bin/kc.sh bootstrap-admin user --optimized` (and delete it afterwards).
- **Password policy:** at least 12 characters, with upper case, lower case and digits, different from the user name and from the last 3 passwords. After 5 failed sign-ins the account is locked for 1 to 15 minutes. Login and administration events are kept for 30 days.
- **Exposure:** Docker Desktop publishes port 8180 on all network interfaces; the firewall rule of Prerequisites step 7 (`src/bin/block-published-ports.ps1`) keeps it reachable only from this PC. Without that rule, on a network classified as *Public*, the login pages can be reached from the local network.
- **Tests:** `python -m unittest discover -s src/python -p "itest_*.py"` builds the image and checks the realm import, the theme, and the first sign-in flow (password change, then creating a user) in disposable containers.

## web-server

- **Address:** `http://localhost:8080`. Signing in goes to the auth-server login pages and back; the session stays in the web-server (cookie `LMSESSION`, 30 minutes without activity); the browser never gets a token. Health: `/health`.
- **Front end:** the React application is inside the jar and served at `/` (also `/chat/...`, `/knowledge/...` and `/admin/...`, which load the same page). Screens: chat with the context panel, knowledge base, and for administrators the overview, conversations of all users, backups and the audit log; *Users ↗* opens the user management of the auth-server console (`local-models.ui.users-console-url`). Sources: `src/web-ui/` (built by `mvn verify`; `npm test` in `src/web-ui` runs only its tests).
- **REST API** (all under `/api`, JSON; changes need the `X-XSRF-TOKEN` header with the value of the `XSRF-TOKEN` cookie):
  - `GET /api/me` (name, profile and the settings the front end shows: retention days, confirmation timeout, maximum message and upload size), `GET /api/status` (maintenance mode, with the step of a running restore);
  - conversations: `GET/POST /api/conversations` (`?all=true`: every user's, administrators only), `GET/PATCH/DELETE /api/conversations/{id}`;
  - chat: `POST /api/conversations/{id}/messages` with `{"content": "..."}` and `POST /api/confirmations/{id}` with `{"approved": true|false}` answer with a Server-Sent Events stream (`token`, `tool`, `confirmation`, `message`, `error`, `done`);
  - knowledge base: `/api/knowledge/themes`, `/api/knowledge/documents` (forwarded to the mcp-server administration API with the user's token; reading for every user, changes for administrators);
  - administration (administrators only): `GET /api/admin/overview`, `GET /api/admin/conversations` (summary of every user's conversations: messages, tools used, approved or rejected `write_file`, deletion date), `GET /api/admin/audit` (`user`, `action`, `from`, `to`, `limit`, `offset`), `POST /api/admin/housekeeping`, backups (below);
  - sign-out: `POST /logout`; with `Accept: application/json` it answers `{"redirectUrl": ...}` (the auth-server logout address) instead of a redirect.
- **Configuration:** the defaults are in the jar (`src/main/resources/application.yaml`); the ConfigMap `web-server-config` (`src/infra/k8s/web-server/files/application.yaml`, copy in the Helm chart's `files/`) overrides them, mounted at `/config/application.yaml`. After a change: apply, then `kubectl -n local-models rollout restart deploy/web-server` (Helm restarts it by itself). Secrets: `vector-db-webapp` (database) and `auth-server-web-client` (OIDC client secret).
- **Database:** on start, Flyway creates or updates the tables of the `webapp` database (`src/main/resources/db/migration/webapp/`).
- **Chat:** the web-server calls the llm-server, runs the returned tool calls on the mcp-server with the user's token (at most 5 rounds), and sends the results back. `write_file` (and every tool not marked read-only) waits for the user's confirmation for 10 minutes. `read_url` only opens addresses the user wrote in the conversation (at most 3 pages per message); a blocked address is in the audit log as `read_url blocked`.
- **Audit and housekeeping:** every API request, sign-in, sign-out, chat message, confirmation and backup is in the table `audit_log` of the `webapp` database and in the pod log (logger `audit`). Every day at 03:00 (UTC) conversations and audit records older than 30 days are deleted (`local-models.housekeeping`); an administrator can also run it with `POST /api/admin/housekeeping`. Show the latest records:

  ```powershell
  kubectl -n local-models exec statefulset/vector-db-server -- psql -U postgres -d webapp -c "select timestamp, user_name, action, target, result from audit_log order by id desc limit 20"
  ```

- **Backups** (administrators only):
  - `POST /api/admin/backups` starts a backup: the web-server creates a Kubernetes Job (`pgvector` image, read-only database user `backup`) that writes `knowledge.dump`, `webapp.dump`, `keycloak.dump` and `backup.json` to `C:\work\local-models-backups\backup-<date>-<time>\`. `GET /api/admin/backups` lists them with their status and size; `GET /api/admin/backups/{id}/download` downloads one as a `.zip` (audited).
  - `POST /api/admin/backups/{id}/restore` with `{"confirmation": "RESTORE"}` restores one: maintenance mode on (every other request gets 503), a safety backup of the current data (`...-safety`), a restore Job (database user `restore`: drops and recreates the three databases and loads the dumps), restart of the `auth-server` and `mcp-server`, maintenance mode off. Progress: `GET /api/admin/restores/current`. **A restore replaces everything**, including users, passwords, conversations and audit logs.
  - If the safety backup fails, nothing is restored. If the restore Job fails, the web-server stays in maintenance mode: an administrator signs in, and the maintenance page lists the backups so that the safety backup can be restored (only the backup endpoints are open then).
  - The service account `web-server` may only create Jobs, read their pods' logs and restart the `auth-server` and `mcp-server` Deployments (Role `web-server`).
  - The backup folder holds all data, including the password hashes of the users: protect it like the database. Jobs are deleted by Kubernetes 24 hours after they end.
- **Tests:** `mvn verify` runs the JUnit 5 tests (the tool-call loop with a fake llm-server and a fake mcp-server, the `read_url` check, the confirmation flow, the role of every endpoint, and, when Docker runs, the `webapp` database, housekeeping and backup orchestration on a disposable PostgreSQL). `src/python/itest_backup_jobs.py` runs the real backup and restore scripts against a disposable vector-db-server. `src/python/itest_web_server.py` (Docker and `mvn verify` first) starts the whole stack with a scripted fake model and checks, through the REST API only, a chat with knowledge search, a confirmed `write_file`, a blocked address, private conversations and the audit log.

## llm-server and embedding-server

- **Offline:** both run only from the preloaded files (see Prerequisites, step 6). The images use `imagePullPolicy: IfNotPresent` and fixed versions, so they are not downloaded again either.
- **Startup:** the llm-server takes about 3 to 5 minutes to load the model and prepare the GPU (startup probe: up to 10 minutes); the embedding-server takes a few seconds.
- **GPU:** the llm-server uses the GPU of WSL 2 through `/dev/dxg` and `/usr/lib/wsl` (privileged container, see Prerequisites, step 3) and takes about 12.7 GiB of the 16 GiB (`--gpu-memory-utilization=0.80`). Stop any model started with `src/bin/run-Qwen3-14B-AWQ.ps1` first: both cannot fit on the GPU at once. If the pod does not start, `kubectl -n local-models logs deploy/llm-server` shows the reason (for example `Found no NVIDIA driver`: the driver for Windows is missing or Docker Desktop was not restarted after installing it).
- **Console chat apps** (`src/python/chat_app.py`, `local-models-chat.jar`): the llm-server is `ClusterIP`, so open a port-forward first and keep it running while you chat. The apps keep their default address `localhost:8987`:

  ```powershell
  kubectl -n local-models port-forward svc/llm-server 8987:8000
  ```

- **Smoke test:** `.\src\bin\smoke-test-models.ps1` opens its own port-forwards, checks that `/v1/embeddings` returns 1024 values and that `/v1/models` lists `Qwen/Qwen3-14B-AWQ`, and closes them.
- **Memory:** the embedding-server (bge-m3 on the ONNX CPU backend) uses about 12 GiB of RAM (limit 14 GiB). Docker Desktop must have at least 24 GB (`.wslconfig`, `memory=24GB`).

## Notes

- `--ipc=host` from the docker script is replaced by a memory `emptyDir` on `/dev/shm` (4Gi).
- The llm-server Deployment uses the `Recreate` strategy, because there is only one GPU.
- vLLM does not call tools itself: it returns `tool_calls`, and the caller executes them against `MCP_SERVER_URL`.
- The Hugging Face cache path in the llm-server and embedding-server manifests and `values.yaml` contains the Windows user name: change it on another PC.
- Tests: `python -m unittest discover -s src/python` (`test_mcp_*.py`, `test_k8s_manifests.py`; needs `src/python/requirements-test.txt`, Tesseract for the OCR test, and `helm` for the chart tests). Integration tests: `python -m unittest discover -s src/python -p "itest_*.py"` (needs Docker).
