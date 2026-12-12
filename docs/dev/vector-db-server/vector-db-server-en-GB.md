# vector-db-server

## Purpose

The `vector-db-server` is the PostgreSQL + pgvector database of local-models. It holds three databases, each with its own owner and credentials:

| Database | Owner (user) | Used by | Content |
|---|---|---|---|
| `knowledge` | `mcp` | `mcp-server` | themes, documents, chunks and their embeddings (pgvector, 1024 dimensions), MCP audit log |
| `webapp` | `webapp` | `web-server` | conversations and the web-server audit log |
| `keycloak` | `keycloak` | `auth-server` | Keycloak's own data (users, roles, sessions, events) |

Two more users exist for the backups of the `web-server`: `backup` (reads the three databases, cannot write) and `restore` (can drop and recreate them). The superuser `postgres` has no network access (local socket only). The model never connects to the database: knowledge always goes through the `mcp-server`.

## Content and structure

The image is external and used as it is: `pgvector/pgvector` (PostgreSQL 18 + pgvector). The tag is set in the root `pom.xml` (`vector-db-server.image.tag`); see `src/vector-db-server/docker/external-image-en-GB.md`.

```text
src/vector-db-server/
├── pom.xml                         Maven module (-Pimage: docker pull + location file)
├── build-vector-db-server.ps1/.sh  build of this folder
├── docker/external-image-en-GB.md  which external image is used
├── config/                         database configuration (the originals)
│   ├── initdb/10-databases.sh      first start: databases, users and rights
│   └── pg_hba.conf                 who may connect to which database, and how
├── helm/                           Helm chart (StatefulSet, Service, ConfigMaps; files/ = copies of config/)
├── k8s/                            raw manifests + kustomization (files/ = copies of config/)
├── bin-external/                   deploy, startup and Secrets scripts (copied to target/vector-db-server)
└── python/tests/itest_vector_db.py integration test (disposable container, needs Docker)
```

`helm/files/` and `k8s/files/` hold copies of `config/` because neither Helm nor kustomize can read files outside their folder. After a change in `config/`, copy it to both: `test_k8s_manifests.py` fails while they differ.

The configuration is not baked into the image: it is mounted from the ConfigMaps `vector-db-server-initdb` and `vector-db-server-hba`. The data is on the persistent volume claim `data-vector-db-server-0` (10 Gi, default storage class: `hostpath` on Docker Desktop), mounted at `/var/lib/postgresql`.

## Network

| Port | Where | Exposed as |
|---|---|---|
| 5432 | container (`postgres`) | Service `vector-db-server`, `ClusterIP` 5432: `vector-db-server.local-models.svc.cluster.local:5432` |

No port is published outside the cluster. Inbound connections:

| From | Database (user) |
|---|---|
| `mcp-server` | `knowledge` (`mcp`) |
| `web-server` | `webapp` (`webapp`) |
| `auth-server` | `keycloak` (`keycloak`) |
| backup / restore Jobs of the `web-server` | all three (`backup` / `restore`) |

Outbound: none. Any other user/database combination is rejected by `pg_hba.conf`.

## Build

```powershell
.\src\vector-db-server\build-vector-db-server.ps1
```

(Linux/macOS: `src/vector-db-server/build-vector-db-server.sh`.) It runs `mvn -pl src/vector-db-server -am -Pimage package`, which:

1. copies `helm/`, `k8s/` and `bin-external/` to `target/vector-db-server/`, writing the image version from the `pom.xml` into them;
2. pulls `pgvector/pgvector:<tag>` into Docker Desktop (needs the internet once);
3. writes `target/vector-db-server/vector-db-server-location.md`: image name, image ID, and when it was uploaded to Docker Desktop.

Without Docker, `mvn package` (no `-Pimage`) only assembles the folder.

## Deploy

From `target/vector-db-server`:

```powershell
.\deploy-vector-db-server.ps1                 # Helm chart (default)
.\deploy-vector-db-server.ps1 -Mode k8s       # raw manifests (kustomize)
.\deploy-vector-db-server.ps1 -Registry registry.example.local:5000   # another cluster: push the image there first
```

The script creates the namespace `local-models` if needed, runs `create-vector-db-secrets.ps1` (the Secrets `vector-db-postgres`, `vector-db-mcp`, `vector-db-webapp`, `vector-db-keycloak`, `vector-db-backup` and `vector-db-restore`, key `password`, random values, never printed; existing Secrets are kept), checks that the image is in Docker Desktop and installs the chart or applies the manifests. Never mix the Helm and the raw-manifest modes on one cluster.

Deploy it first: the `auth-server`, `mcp-server` and `web-server` need its Secrets and its Service.

## Startup

```powershell
.\startup-vector-db-server.ps1
```

Scales the StatefulSet to 1 replica if it was stopped and waits until the pod is ready (at most 300 s). On the first start (empty volume) `10-databases.sh` creates the databases, users and rights, reading the passwords from the Secrets.

Check:

```powershell
kubectl -n local-models exec statefulset/vector-db-server -- psql -U postgres -c "\l"
```

It lists `knowledge`, `webapp`, `keycloak` and `template_vector`.

## Error fix

| Symptom | Cause and fix |
|---|---|
| `The image pgvector/pgvector:... is not in Docker Desktop` | Run `build-vector-db-server.ps1` (it pulls the image). |
| Pod `CreateContainerConfigError`, `secret "vector-db-..." not found` | The Secrets are missing: run `create-vector-db-secrets.ps1` (the deploy script does it). |
| A component gets `password authentication failed` | The Secret was changed after the first start: the database still has the old password. Change it in the database (`psql -U postgres -c "\password mcp"`), then update the Secret and restart the component. |
| `no pg_hba.conf entry for host ..., user ..., database ...` | That user may not use that database (by design). Check the component's configuration. |
| PVC `Pending` | The cluster has no default storage class (Docker Desktop has `hostpath`). Add a default storage class, or set `storageClassName` in the volume claim template of the chart / manifest. |
| `test_k8s_manifests` fails: `... differs from src/vector-db-server/config/...` | Copy the changed file from `config/` to `helm/files/` and `k8s/files/`. |

## FAQ

**Is the data kept when I remove the server?** Yes. `helm uninstall vector-db-server` and `kubectl delete -k target/vector-db-server/k8s` keep the volume `data-vector-db-server-0`. It is deleted only by `kubectl -n local-models delete pvc data-vector-db-server-0` or by deleting the namespace, irreversibly.

**How do I connect from the PC?** Development only: `kubectl -n local-models port-forward svc/vector-db-server 5432:5432`.

**How do I change the PostgreSQL / pgvector version?** Change `vector-db-server.image.tag` in the root `pom.xml` and rebuild; the backup Jobs of the `web-server` use the same image, so rebuild and redeploy the `web-server` too. A major PostgreSQL version needs a dump and restore (use a backup).

**How are backups made?** By the `web-server` (administrators, *Backups* screen): see `docs/dev/web-server/web-server-en-GB.md`.

**Tests:** `python -m unittest discover -s src/vector-db-server/python/tests -p "itest_*.py"` starts a disposable container with `config/` and checks every user's access rules (needs Docker). The manifest checks are in `src/k8s/python/tests`.
