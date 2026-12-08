import subprocess
import sys


def test_backup_signature_detects_tampering(tmp_path):
    script = "scripts/backup_crypto.py"
    archive = tmp_path / "backup.enc"
    key_file = tmp_path / "backup.key"
    archive.write_bytes(b"encrypted-backup-content")
    key_file.write_bytes(b"test-backup-encryption-key-that-is-at-least-32-bytes")

    subprocess.run(
        [sys.executable, script, "sign", str(archive), str(key_file)],
        check=True,
    )
    subprocess.run(
        [sys.executable, script, "verify", str(archive), str(key_file)],
        check=True,
    )

    archive.write_bytes(b"tampered-backup-content")
    result = subprocess.run(
        [sys.executable, script, "verify", str(archive), str(key_file)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "authentication failed" in result.stderr.lower()
