# vector-db-server: external image

The `vector-db-server` has no Dockerfile: it runs the public PostgreSQL + pgvector image as it is.

| | |
|---|---|
| Image | `pgvector/pgvector` |
| Tag | `1.0.0-pg18-trixie` (set in the root `pom.xml`: `vector-db-server.image.tag`) |
| Registry | Docker Hub |
| Also used by | the backup and restore Jobs of the `web-server` (`pg_dump` / `pg_restore`) |

The configuration of the database (`initdb` script and `pg_hba.conf`) is in `src/vector-db-server/config` and is mounted
from ConfigMaps; it is not copied into the image. `build-vector-db-server.ps1` pulls the image into Docker Desktop and writes
`target/vector-db-server/vector-db-server-location.md`. See `docs/dev/vector-db-server/vector-db-server-en-GB.md`.
