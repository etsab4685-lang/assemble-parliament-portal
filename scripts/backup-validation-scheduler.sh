#!/bin/sh
set -eu

while true; do
    now="$(date -u +%s)"
    target="$(date -u -d 'next Sunday 04:00:00' +%s)"
    sleep "$((target - now))"
    if ! /usr/local/bin/validate_backup_restore.sh; then
        echo "Weekly encrypted backup restore validation failed" >&2
    fi
done
