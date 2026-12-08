#!/bin/sh
set -eu

: "${DB_HOST:?DB_HOST is required}"
: "${DB_NAME:?DB_NAME is required}"
: "${DB_USER:?DB_USER is required}"
: "${DB_PASSWORD:?DB_PASSWORD is required}"
: "${BACKUP_DIR:?BACKUP_DIR is required}"
: "${PARLIAMENT_DATA_DIR:?PARLIAMENT_DATA_DIR is required}"
: "${BACKUP_ENCRYPTION_KEY_FILE:?BACKUP_ENCRYPTION_KEY_FILE is required}"

umask 077
mkdir -p "$BACKUP_DIR"
work_dir="$(mktemp -d "${TMPDIR:-/tmp}/assemble-backup.XXXXXX")"
backup_name=""
cleanup() {
    rm -rf -- "$work_dir"
    if [ -n "$backup_name" ]; then
        rm -f -- "$BACKUP_DIR/$backup_name.tmp" "$BACKUP_DIR/$backup_name.tmp.hmac"
    fi
}
trap cleanup EXIT HUP INT TERM

MYSQL_PWD="$DB_PASSWORD" mysqldump \
    --host="$DB_HOST" \
    --port="${DB_PORT:-3306}" \
    --user="$DB_USER" \
    --single-transaction \
    --routines \
    --triggers \
    --events \
    "$DB_NAME" > "$work_dir/database.sql"
cp -a "$PARLIAMENT_DATA_DIR" "$work_dir/application-data"
tar -C "$work_dir" -czf "$work_dir/assemble-backup.tar.gz" database.sql application-data

backup_name="assemble-$(date -u +%Y%m%dT%H%M%SZ).tar.gz.enc"
openssl enc -aes-256-cbc -pbkdf2 -salt \
    -in "$work_dir/assemble-backup.tar.gz" \
    -out "$BACKUP_DIR/$backup_name.tmp" \
    -pass "file:$BACKUP_ENCRYPTION_KEY_FILE"
python3 /usr/local/bin/backup_crypto.py sign "$BACKUP_DIR/$backup_name.tmp" "$BACKUP_ENCRYPTION_KEY_FILE"
mv "$BACKUP_DIR/$backup_name.tmp" "$BACKUP_DIR/$backup_name"
mv "$BACKUP_DIR/$backup_name.tmp.hmac" "$BACKUP_DIR/$backup_name.hmac"
find "$BACKUP_DIR" -maxdepth 1 -type f -name 'assemble-*.tar.gz.enc' -mtime +29 -delete
find "$BACKUP_DIR" -maxdepth 1 -type f -name 'assemble-*.tar.gz.enc.hmac' -mtime +29 -delete
printf 'Created encrypted backup: %s\n' "$BACKUP_DIR/$backup_name"
