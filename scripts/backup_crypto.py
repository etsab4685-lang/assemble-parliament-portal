#!/usr/bin/env python3
import hashlib
import hmac
import sys
from pathlib import Path


def _read_key(path):
    key = Path(path).read_bytes()
    if len(key) < 32:
        raise ValueError("Backup key must contain at least 32 bytes")
    return hmac.new(
        key,
        b"assemble-backup-authentication-v1",
        hashlib.sha256,
    ).digest()


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in {"sign", "verify"}:
        raise SystemExit("usage: backup_crypto.py sign|verify ARCHIVE KEY_FILE")
    mode, archive_name, key_name = sys.argv[1:]
    archive = Path(archive_name)
    signature = archive.with_name(archive.name + ".hmac")
    digest = hmac.new(_read_key(key_name), digestmod=hashlib.sha256)
    with archive.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    expected = digest.hexdigest()
    if mode == "sign":
        signature.write_text(expected + "\n", encoding="ascii")
        return
    actual = signature.read_text(encoding="ascii").strip()
    if not hmac.compare_digest(expected, actual):
        raise SystemExit("Backup authentication failed; refusing to restore")


if __name__ == "__main__":
    main()
