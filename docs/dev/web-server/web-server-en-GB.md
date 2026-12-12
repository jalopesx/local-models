# web-server

## Purpose

The `web-server` is the only application the end user works with (the login pages are served by the `auth-server`). It has a React front end and a Spring Boot back end, and it:

- signs users in through OpenID Connect against the `auth-server` (session cookie `LMSESSION`, 30 minutes without activity; the browser never gets a token) and maps the realm roles `user` and `administrator`;
- orchestrates the chat: calls the `llm-server`, runs the returned tool calls on the `mcp-server` with the user's token (at most 5 rounds) and sends the results back. `write_file` waits for the user's confirmation (10 minutes); `read_url` only opens addresses the user wrote (at most 3 pages per message);
- stores conversations and its audit log in the `webapp` database, and deletes those older than 30 days every day at 03:00 UTC;
- forwards every knowledge operation to the `mcp-server` administration API (it never opens the `knowledge` database);
- for administrators: knowledge base management, conversations of all users, audit log, backups and restores (Kubernetes Jobs), link to user management in the `auth-server` console.

## Content and structure

The image is built locally from `eclipse-temurin:26-jre` with the executable jar (back end and the built front end). It runs as the non-root user 10001: `java -jar /app/web-server.jar`. Settings: the defaults in the jar, overridden by `/config/application.yaml` (ConfigMap `web-server-config`).

```text
src/web-server/
├── pom.xml                           Maven module (jar, front end through npm, -Pimage: docker build + location file)
├── build-web-server.ps1/.sh          build of this folder
├── docker/Dockerfile                 image (build context: target/web-server)
├── docker/Dockerfile.dockerignore    only web-server.jar is sent to Docker
├── java/main/org/jalopesx/web/       back end: chat, admin, audit, backup, config, knowledge, security
├── java/resources/                   application.yaml (defaults), db/migration/webapp (Flyway), backup/*.sh, prompts/
├── java/test/                        JUnit 5 tests
├── node/                             React front end (Vite; tests with Vitest); built into the jar's static content
├── helm/  k8s/                       Helm chart and raw manifests (Deployment, Service, Role, ConfigMap)
├── bin-external/                     deploy and startup scripts (copied to target/web-server)
└── python/tests/                     integration tests: itest_web_server.py (whole stack), itest_backup_jobs.py
```

`helm/files/application.yaml` and `k8s/files/application.yaml` must be identical (the tests check it).

## Network

| Port | Where | Exposed as |
|---|---|---|
| 8080 | container (HTTP: front end, `/api`, `/health`) | Service `web-server`, `LoadBalancer` 8080: `http://localhost:8080` on the PC |

- **Inbound:** the users' browsers on `localhost:8080`. Docker Desktop publishes it on all network interfaces: run `target/k8s/block-published-ports.ps1` once (as administrator).
- **Outbound:** `llm-server` (`:8000`, chat); `mcp-server` (`:5000`, MCP and administration API); `auth-server` (`:8180`, OpenID Connect); `vector-db-server` (`:5432`, database `webapp`, user `webapp`); the Kubernetes API (service account `web-server`: create Jobs, read their pods' logs, restart the `auth-server` and `mcp-server` Deployments).
- The backup and restore Jobs it creates connect to the `vector-db-server` (users `backup` / `restore`) and write to `C:\work\local-models-backups` (host path, mounted read-only in the web-server at `/backups`).

## Build

Needs JDK 26, Maven 3.9+ and Node.js (LTS) on the `PATH` (the build never downloads Node.js).

```powershell
.\src\web-server\build-web-server.ps1                 # add -DskipTests to skip the tests
```

It runs `mvn -pl src/web-server -am -Pimage package`:

1. Spotless check, `npm ci`, `vite build` into the jar's static content, Java compile, JUnit 5 tests and Vitest tests;
2. `target/web-server/web-server.jar` (executable jar);
3. copies `helm/`, `k8s/` and `bin-external/` to `target/web-server/` (image versions from the `pom.xml`, including the image of the backup Jobs);
4. `docker build --tag web-server:<tag> --file docker/Dockerfile target/web-server`;
5. writes `target/web-server/web-server-location.md` (image name, ID and when it was uploaded to Docker Desktop).

`mvn verify` (from the repository root, no `-Pimage`) runs steps 1 to 3 for every image without Docker.

## Deploy

Deploy the `vector-db-server`, `auth-server`, `mcp-server` and `llm-server` first (the web-server needs the Secrets `vector-db-webapp` and `auth-server-web-client`). From `target/web-server`:

```powershell
.\deploy-web-server.ps1                # Helm (default); -Mode k8s for the raw manifests; -Registry host:port for another cluster
```

After a change of the ConfigMap with the raw manifests: apply again, then `kubectl -n local-models rollout restart deploy/web-server` (Helm restarts it by itself).

## Startup

```powershell
.\startup-web-server.ps1
```

Scales the Deployment to 1 replica if needed and waits until it is ready (at most 600 s). On start Flyway creates or updates the tables of the `webapp` database. Then open `http://localhost:8080`.

## Error fix

| Symptom | Cause and fix |
|---|---|
| Sign-in loops or fails with `invalid_client` | The `auth-server-web-client` Secret differs from the client secret in Keycloak (changed after the realm import). Copy the value from *Clients → web-server → Credentials* into the Secret and restart the web-server. |
| Pod restarts, log: `password authentication failed for user "webapp"` | The `vector-db-webapp` Secret differs from the database password. See the vector-db-server error table. |
| Chat answers with an error about the model | The `llm-server` is not ready (`startup-llm-server.ps1`). |
| Knowledge screens fail | The `mcp-server` is not ready, or refuses the token (see the mcp-server error table). |
| Every request answers 503 | Maintenance mode: a restore is running, or a restore failed. Sign in as administrator and restore the safety backup from the maintenance page. |
| Backup Job fails with `ImagePullBackOff` (other cluster) | The Jobs use the `vector-db-server` image (`local-models.backup.database-image`); with `-Registry`, set it to the registry copy in the ConfigMap. |
| Build: `npm` not found | Install Node.js (LTS) and put it on the `PATH`, or build with `-Dweb-ui.skip=true` (no front end). |

Audit records:

```powershell
kubectl -n local-models exec statefulset/vector-db-server -- psql -U postgres -d webapp -c "select timestamp, user_name, action, target, result from audit_log order by id desc limit 20"
```

## FAQ

**How do I work on the front end alone?** In `src/web-server/node`: `npm run dev` (port 5173, forwards `/api` and the login to a web-server on `localhost:8080`); `npm test` runs its tests.

**What does a restore do?** Maintenance mode on, a safety backup of the current data, a restore Job (drops and recreates the three databases and loads the dumps), restart of the `auth-server` and `mcp-server`, maintenance mode off. It replaces everything, including users and audit logs.

**Where is the REST API described?** In the controllers (`java/main/org/jalopesx/web/**/*Controller.java`); all under `/api`, JSON, changes need the `X-XSRF-TOKEN` header (value of the `XSRF-TOKEN` cookie).

**Tests:** `mvn verify` (JUnit 5 and Vitest; the database tests use Testcontainers and are skipped when Docker is not running). `python -m unittest discover -s src/web-server/python/tests -p "itest_*.py"` (needs Docker; `itest_web_server.py` also needs `target/web-server/web-server.jar`) starts the whole stack with a scripted fake model, and runs the real backup and restore scripts.
