#!/bin/sh
set -eu

while true; do
    now="$(date -u +%s)"
    target="$(date -u -d 'today 02:00:00' +%s)"
    if [ "$target" -le "$now" ]; then
        target="$(date -u -d 'tomorrow 02:00:00' +%s)"
    fi
    sleep "$((target - now))"
    if ! /usr/local/bin/backup.sh; then
        echo "Encrypted database/application backup failed" >&2
    fi
done
