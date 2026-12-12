#!/bin/sh
# Backup Job: dumps the three databases (custom format, compressed) to /backups/$BACKUP_FOLDER.
# Runs with the read-only "backup" database user. Written first to a temporary folder, so a failed
# backup never leaves a folder that looks complete.
set -eu
target="/backups/$BACKUP_FOLDER"
work="/backups/.$BACKUP_FOLDER.partial"
trap 'rm -rf "$work"' EXIT
rm -rf "$work"
mkdir -p "$work"
for db in knowledge webapp keycloak; do
    echo "dumping $db"
    pg_dump --host="$PGHOST" --username=backup --dbname="$db" --format=custom --compress=6 --no-password --file="$work/$db.dump"
done
cat > "$work/backup.json" <<JSON
{"format": 1, "folder": "$BACKUP_FOLDER", "kind": "$BACKUP_KIND", "requested_by": "$BACKUP_REQUESTED_BY", "requested_at": "$BACKUP_REQUESTED_AT", "finished_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)", "databases": ["knowledge", "webapp", "keycloak"]}
JSON
mv "$work" "$target"
trap - EXIT
echo "backup $BACKUP_FOLDER completed"
