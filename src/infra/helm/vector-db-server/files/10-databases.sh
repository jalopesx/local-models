#!/usr/bin/env bash
# vector-db-server: first-start initialisation (runs only when the data volume is empty).
# Run by the postgres image entrypoint (/docker-entrypoint-initdb.d) as the postgres superuser.
# Passwords come from Kubernetes Secrets through environment variables; they are passed
# to psql as variables, so they never appear in this file or in the SQL text.
set -euo pipefail

for name in MCP_DB_PASSWORD WEBAPP_DB_PASSWORD KEYCLOAK_DB_PASSWORD BACKUP_DB_PASSWORD RESTORE_DB_PASSWORD; do
    if [ -z "${!name:-}" ]; then
        echo "vector-db-server init: missing environment variable $name" >&2
        exit 1
    fi
done

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
    --set=mcp_password="$MCP_DB_PASSWORD" \
    --set=webapp_password="$WEBAPP_DB_PASSWORD" \
    --set=keycloak_password="$KEYCLOAK_DB_PASSWORD" \
    --set=backup_password="$BACKUP_DB_PASSWORD" \
    --set=restore_password="$RESTORE_DB_PASSWORD" <<'EOSQL'
-- One owner role per database.
CREATE ROLE mcp LOGIN PASSWORD :'mcp_password';
CREATE ROLE webapp LOGIN PASSWORD :'webapp_password';
CREATE ROLE keycloak LOGIN PASSWORD :'keycloak_password';

-- backup: reads every database, writes nothing.
CREATE ROLE backup LOGIN PASSWORD :'backup_password';
GRANT pg_read_all_data TO backup;
ALTER ROLE backup SET default_transaction_read_only = on;

-- restore: drops and recreates the three databases (member of the three owner roles).
CREATE ROLE restore LOGIN CREATEDB PASSWORD :'restore_password';
GRANT mcp, webapp, keycloak TO restore WITH INHERIT TRUE, SET TRUE;

-- Template with the vector extension. pgvector is not a trusted extension, so only a
-- superuser can create it; a restore recreates "knowledge" from this template instead.
CREATE DATABASE template_vector IS_TEMPLATE true;
\connect template_vector
CREATE EXTENSION vector;
\connect postgres

CREATE DATABASE knowledge OWNER mcp TEMPLATE template_vector;
CREATE DATABASE webapp OWNER webapp;
CREATE DATABASE keycloak OWNER keycloak;

-- Nobody connects or creates temporary tables unless granted below (owners keep their rights).
REVOKE ALL ON DATABASE knowledge, webapp, keycloak, postgres, template1, template_vector FROM PUBLIC;
GRANT CONNECT ON DATABASE knowledge, webapp, keycloak TO backup, restore;
GRANT CONNECT ON DATABASE postgres TO restore;
EOSQL

echo "vector-db-server init: databases knowledge, webapp and keycloak created"
