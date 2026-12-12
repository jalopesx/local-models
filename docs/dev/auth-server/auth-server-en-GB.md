# auth-server

## Purpose

The `auth-server` is Keycloak, running inside the cluster. It manages the users, their passwords and the two profiles (realm roles `user` and `administrator`) of the realm `local-models`. The `web-server` signs users in through OpenID Connect against it, and the `mcp-server` checks the users' access tokens with its keys. No other component stores user passwords.

## Content and structure

The image is built locally from the Keycloak image (`quay.io/keycloak/keycloak`, version in the root `pom.xml`: `keycloak.image`), with:

- the BrainPlay login theme (`/opt/keycloak/themes/brainplay`, with the logo from `docs/logos`);
- the realm `local-models` to import on the first start (`/opt/keycloak/data/import/realm-local-models.json`);
- an optimised build for PostgreSQL with health checks (`kc.sh build`), started with `start --optimized --import-realm`.

```text
src/auth-server/
├── pom.xml                          Maven module (-Pimage: docker build + location file)
├── build-auth-server.ps1/.sh        build of this folder
├── docker/Dockerfile                image (build context: src/auth-server)
├── docker/Dockerfile.dockerignore   only config/ is sent to Docker
├── config/realm-local-models.json   realm: roles, web-server client, first administrator, policies
├── config/themes/brainplay/         login theme (no external resources)
├── helm/  k8s/                      Helm chart and raw manifests (Deployment, Service)
├── bin-external/                    deploy, startup and Secrets scripts (copied to target/auth-server)
└── python/tests/itest_auth_server.py  integration test (needs Docker)
```

## Network

| Port | Where | Exposed as |
|---|---|---|
| 8080 | container (HTTP) | Service `auth-server`, `LoadBalancer` 8180 → 8080: `http://localhost:8180` on the PC; `http://auth-server.local-models.svc.cluster.local:8180` inside the cluster |
| 9000 | container (management: health) | not exposed (probes only) |

- **Inbound:** the users' browsers (login pages, account, administration console) on `localhost:8180`; the `web-server` (token endpoint) and the `mcp-server` (keys, `jwks-url`) through the internal address.
- **Outbound:** the `vector-db-server`, database `keycloak` (user `keycloak`, password from the Secret `vector-db-keycloak`).
- The token issuer is always `http://localhost:8180/realms/local-models`; pods use the internal address for the token and key endpoints (`KC_HOSTNAME_BACKCHANNEL_DYNAMIC`).
- Docker Desktop publishes 8180 on **all** network interfaces: run `target/k8s/block-published-ports.ps1` once (as administrator) so that only the PC can reach it.

## Build

```powershell
.\src\auth-server\build-auth-server.ps1
```

It runs `mvn -pl src/auth-server -am -Pimage package`: copies `helm/`, `k8s/` and `bin-external/` to `target/auth-server/` (image version from the `pom.xml`), runs

```text
docker build --tag auth-server:<tag> --build-arg KEYCLOAK_IMAGE=<keycloak.image> --build-context logos=docs/logos --file docker/Dockerfile src/auth-server
```

and writes `target/auth-server/auth-server-location.md` (image name, ID and when it was uploaded to Docker Desktop). The image stays in Docker Desktop's image store; it is not saved to disk.

## Deploy

Deploy the `vector-db-server` first. From `target/auth-server`:

```powershell
.\deploy-auth-server.ps1 -AdminUsername admin       # Helm (default); -Mode k8s for the raw manifests
```

The script creates the namespace if needed and runs `create-auth-server-secrets.ps1`: `auth-server-web-client` (key `secret`, the web-server client secret) and `auth-server-first-admin` (keys `username` and `password`, a temporary password that satisfies the password policy). Existing Secrets are kept. Then it checks the image and installs the chart (or applies the manifests). With `-Registry host:port` it pushes the image to that registry and deploys from there.

## Startup

```powershell
.\startup-auth-server.ps1
```

Scales the Deployment to 1 replica if needed and waits until it is ready (at most 600 s). On the first start (empty `keycloak` database) the realm, the client secret and the first administrator are imported.

First sign-in: `http://localhost:8180/admin/local-models/console/` with the user name and the temporary password, which must be changed at once:

```powershell
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n local-models get secret auth-server-first-admin -o jsonpath='{.data.password}')))
```

## Error fix

| Symptom | Cause and fix |
|---|---|
| Pod restarts, log: `password authentication failed for user "keycloak"` | The `vector-db-keycloak` Secret differs from the password in the database (changed after the first start). See the vector-db-server error table. |
| Log: realm import fails because of the password policy | The first administrator's password does not satisfy the policy. Delete the `auth-server-first-admin` Secret and run `create-auth-server-secrets.ps1` again (only before the realm exists). |
| Changing a Secret has no effect | The realm is imported only on the first start. Change the value in the console (for the client secret: *Clients → web-server → Credentials*, then update the Secret and restart the `web-server`). |
| No access to the master console | By design no master administrator exists. Emergency: `kubectl -n local-models exec -it deploy/auth-server -- /opt/keycloak/bin/kc.sh bootstrap-admin user --optimized` (delete it afterwards). |
| Login page reachable from the network | The firewall rule is missing: run `target/k8s/block-published-ports.ps1` as administrator. |

## FAQ

**How do I add users?** In the realm console: *Users → Add user*, then *Credentials → Set password* (*Temporary* on). New users get the `user` role; give `administrator` in *Role mapping*.

**What is the password policy?** At least 12 characters with upper case, lower case and digits, different from the user name and the last 3 passwords. 5 failed sign-ins lock the account for 1 to 15 minutes. Login and administration events are kept for 30 days.

**How do I change the Keycloak version?** Change `keycloak.image` (and `auth-server.image.tag`) in the root `pom.xml` and rebuild.

**Tests:** `python -m unittest discover -s src/auth-server/python/tests -p "itest_*.py"` builds the image and checks the realm import, the theme and the first sign-in flow in disposable containers (needs Docker).
