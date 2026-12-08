FROM python:3.11-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        default-mysql-client \
        openssl \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /backup
COPY scripts/backup.sh scripts/backup-scheduler.sh \
    scripts/validate_backup_restore.sh scripts/backup-validation-scheduler.sh \
    scripts/backup_crypto.py /usr/local/bin/
RUN chmod 0555 /usr/local/bin/backup.sh \
    /usr/local/bin/backup-scheduler.sh \
    /usr/local/bin/validate_backup_restore.sh \
    /usr/local/bin/backup-validation-scheduler.sh \
    /usr/local/bin/backup_crypto.py
