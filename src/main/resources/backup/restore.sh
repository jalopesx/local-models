#!/bin/sh
# Restore Job: drops and recreates knowledge, webapp and keycloak, then loads the dumps of /backups/$BACKUP_FOLDER.
# Runs with the "restore" database user (CREATEDB, member of the three owner roles; not a superuser).
set -eu
source="/backups/$BACKUP_FOLDER"
for db in knowledge webapp keycloak; do
    test -s "$source/$db.dump" || { echo "missing $source/$db.dump"; exit 1; }
done
export PGUSER=restore
psql --host="$PGHOST" --dbname=postgres --no-password --set=ON_ERROR_STOP=1 <<'SQL'
DROP DATABASE IF EXISTS knowledge WITH (FORCE);
DROP DATABASE IF EXISTS webapp WITH (FORCE);
DROP DATABASE IF EXISTS keycloak WITH (FORCE);
-- pgvector can only be created by a superuser: knowledge is created from the template that already has it.
CREATE DATABASE knowledge OWNER mcp TEMPLATE template_vector;
CREATE DATABASE webapp OWNER webapp;
CREATE DATABASE keycloak OWNER keycloak;
REVOKE ALL ON DATABASE knowledge, webapp, keycloak FROM PUBLIC;
GRANT CONNECT ON DATABASE knowledge, webapp, keycloak TO backup, restore;
SQL
for pair in knowledge:mcp webapp:webapp keycloak:keycloak; do
    db="${pair%%:*}"
    owner="${pair##*:}"
    echo "restoring $db"
    # The vector extension already exists (template) and belongs to the superuser: its entries are skipped.
    pg_restore --list "$source/$db.dump" | grep -v ' EXTENSION ' > "/tmp/$db.list"
    pg_restore --host="$PGHOST" --dbname="$db" --no-password --no-owner --no-privileges --role="$owner" --exit-on-error \
        --use-list="/tmp/$db.list" "$source/$db.dump"
done
echo "restore of $BACKUP_FOLDER completed"
