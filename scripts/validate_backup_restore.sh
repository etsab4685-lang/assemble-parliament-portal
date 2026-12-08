#!/bin/sh
set -eu

: "${BACKUP_ENCRYPTION_KEY_FILE:?BACKUP_ENCRYPTION_KEY_FILE is required}"
: "${RESTORE_DB_HOST:?RESTORE_DB_HOST must point to an isolated restore-test database}"
: "${RESTORE_DB_USER:?RESTORE_DB_USER is required}"
: "${RESTORE_DB_PASSWORD:?RESTORE_DB_PASSWORD is required}"
: "${RESTORE_DB_NAME_PREFIX:=assemble_restore_test}"

archive="${1:-}"
if [ -z "$archive" ]; then
    : "${BACKUP_DIR:?BACKUP_DIR is required when no archive is specified}"
    archive="$(find "$BACKUP_DIR" -maxdepth 1 -type f -name 'assemble-*.tar.gz.enc' -printf '%T@ %p\n' | sort -nr | head -n 1 | cut -d' ' -f2-)"
fi
if [ -z "$archive" ] || [ ! -f "$archive" ]; then
    echo "No encrypted backup archive was found" >&2
    exit 1
fi
case "$RESTORE_DB_NAME_PREFIX" in
    assemble_restore_test) ;;
    *)
        echo "RESTORE_DB_NAME_PREFIX must be assemble_restore_test" >&2
        exit 1
        ;;
esac

umask 077
work_dir="$(mktemp -d "${TMPDIR:-/tmp}/assemble-restore-check.XXXXXX")"
target_db="assemble_restore_test_$(date -u +%Y%m%d%H%M%S)_$$"
created_db=false
cleanup() {
    if [ "$created_db" = true ]; then
        MYSQL_PWD="$RESTORE_DB_PASSWORD" mysql \
            --host="$RESTORE_DB_HOST" \
            --port="${RESTORE_DB_PORT:-3306}" \
            --user="$RESTORE_DB_USER" \
            -e "DROP DATABASE IF EXISTS \`$target_db\`" || true
    fi
    rm -rf -- "$work_dir"
}
trap cleanup EXIT HUP INT TERM

python3 /usr/local/bin/backup_crypto.py verify "$archive" "$BACKUP_ENCRYPTION_KEY_FILE"
openssl enc -d -aes-256-cbc -pbkdf2 \
    -in "$archive" \
    -out "$work_dir/assemble-backup.tar.gz" \
    -pass "file:$BACKUP_ENCRYPTION_KEY_FILE"
tar -tzf "$work_dir/assemble-backup.tar.gz" >/dev/null
tar -C "$work_dir" -xzf "$work_dir/assemble-backup.tar.gz"
if [ ! -s "$work_dir/application-data/secret.key" ]; then
    echo "Restored application data is missing secret.key" >&2
    exit 1
fi
MYSQL_PWD="$RESTORE_DB_PASSWORD" mysql \
    --host="$RESTORE_DB_HOST" \
    --port="${RESTORE_DB_PORT:-3306}" \
    --user="$RESTORE_DB_USER" \
    -e "CREATE DATABASE \`$target_db\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
created_db=true
MYSQL_PWD="$RESTORE_DB_PASSWORD" mysql \
    --host="$RESTORE_DB_HOST" \
    --port="${RESTORE_DB_PORT:-3306}" \
    --user="$RESTORE_DB_USER" \
    "$target_db" < "$work_dir/database.sql"
tables="$(MYSQL_PWD="$RESTORE_DB_PASSWORD" mysql \
    --batch --skip-column-names \
    --host="$RESTORE_DB_HOST" \
    --port="${RESTORE_DB_PORT:-3306}" \
    --user="$RESTORE_DB_USER" \
    "$target_db" \
    -e "SHOW TABLES LIKE 'parliament_members'")"
if [ "$tables" != "parliament_members" ]; then
    echo "Restored database is missing parliament_members" >&2
    exit 1
fi
printf 'Backup restored and validated in isolated database %s\n' "$target_db"
