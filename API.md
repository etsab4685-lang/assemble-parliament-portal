# API and operational contract

The Flask API defaults to `http://localhost:5000`. In production, serve it
behind HTTPS and set `PARLIAMENT_ALLOWED_ORIGINS` to the exact HTTPS origins
that host the frontend. The browser sends the bearer token in the
`Authorization` header. Tokens must also refer to an active server-side session;
signing a token alone does not grant access.

## Authentication

| Method and path | Access | Purpose |
| --- | --- | --- |
| `POST /auth/login` | Public, rate limited | Verify username and password. Staff receive a `challengeId` and must complete email verification; other accounts receive a session token. |
| `POST /auth/verify-two-factor` | Public, single-use challenge | Verify the six-digit email code and issue a staff session. Codes expire in 10 minutes and allow at most five guesses. |
| `GET /auth/verify`, `GET /auth/me` | Any active role | Verify a session or get the current account identity. |
| `POST /auth/change-password` | Any active role | Change password after checking the current password; revokes all existing sessions. New passwords must be at least 12 characters. |
| `POST /auth/logout` | Any active role | Revoke the current session. |
| `POST /auth/logout-all` | Any active role | Revoke every session for the account. |
| `POST /auth/register` | Public | Create an employee or member account. Staff roles cannot be registered through this endpoint. |

Set `PARLIAMENT_ADMIN_EMAIL`, `PARLIAMENT_EDITOR_EMAIL`, `SMTP_HOST`,
`SMTP_PORT`, `SMTP_FROM`, and SMTP credentials in the server environment before
enabling staff login. Never put mail credentials in frontend files.
`PARLIAMENT_SESSION_IDLE_MINUTES` controls idle expiry (default 120, valid
range 5–720); sessions also have a 12-hour absolute maximum. Login failures
are counted per username and client address, stored as a keyed digest, and
locked for 15 minutes after five attempts.

## Authorization and sensitive endpoints

Roles are checked on the server for every protected API request. `admin` and
`editor` can manage bills, sessions, votes, proposals, and documents; only
`admin` can manage accounts, face enrollment, messages, settings, and audit
records. Only `member` accounts can submit a parliamentary ballot or request
deletion of their own face data. Public read endpoints include members,
documents, bills, sessions, public polls, vote results, and proposal tracking.
Public writes are limited to citizen proposals, contact messages, poll votes,
and notification subscriptions.

Public `GET /committee-activities` returns published committee meetings and
reports; an optional `?committee=<name>` filters the results. Committee
activity publishing also triggers WhatsApp notifications for subscribers who
selected that committee (or all committees). Public bill records include
dated stage history, published document versions, amendment notes, and an
optional related final vote ID. Public session records include the live stream,
recording, minutes URL, and summary. Session URLs, bill document URLs, and
committee report URLs must use HTTPS.

The public notification-subscription endpoint accepts the existing
`sessions` and `documents` preferences and the additional boolean `bills` and
`committees` preferences. `committeePreferences` is an optional list of
committee names; when omitted or empty while `committees` is enabled, all
committee activity is included. WhatsApp messages are sent only when the
server-side WhatsApp credentials and approved template are configured.

| Method and path | Access | Purpose |
| --- | --- | --- |
| `POST /votes/{vote_id}/cast` | Member | Verify the member face and record one ballot. A repeated request with the same choice reports the existing result; a different choice is rejected. |
| `GET /votes/{vote_id}/status` | Member | Check whether a ballot was recorded or a face review remains pending after a network interruption. |
| `POST /votes/{vote_id}/submit-for-review` | Member | Submit an explicitly consented image for manual face review; the vote is not counted until approval. |
| `POST /documents` and `DELETE /documents/{id}` | Admin/editor | Upload or remove a parliamentary document. |
| `POST /committee-activities` and `DELETE /committee-activities/{id}` | Admin/editor | Publish or remove a committee meeting or report. |
| `POST /bills/{id}/versions` | Admin/editor | Publish a dated bill version with its HTTPS document link and amendment note. |
| `POST /members/import`, `POST /members`, `PUT /members/{id}`, `DELETE /members/{id}` | Admin/editor | Import and manage member records. |
| `GET /member-seat-capacities` | Admin/editor | Read each state's seat limit, occupied seats, and remaining seats. Face-enrollment approval rejects a state with no remaining seats. |
| `GET /get_admin_logs`, `GET /download_admin_logs` | Admin | Read or download the most recent audit entries and chain-integrity status. |
| `DELETE /account/face-data` | Member | Delete the authenticated member's stored face data and pending requests. |

Images are validated by content and capped at 5 MiB for member pictures,
8 MiB for face verification, and 10 MiB for documents. The global Flask
request limit is 12 MiB. JSON validation and database failures return a JSON
`message`; common status codes are `400` invalid input, `401` missing/expired
session, `403` forbidden, `409` duplicate or conflicting operation, `413`
oversized request, `429` login throttling, and `503` service/dependency failure.

## Audit and logs

Authenticated state-changing requests are written to the database audit chain.
Each event includes actor, role, endpoint, response status, timestamp, and a
SHA-256 link to the previous event. The admin endpoint reports whether the
read chain segment matches its stored head. This is tamper-evident, not
tamper-proof against a database administrator with permission to rewrite both
the event table and chain head; restrict database privileges and retain
encrypted backups outside the database host. Request bodies, passwords, face
images, and email codes are not written to the audit chain.

## Configuration environments

Use separate `.env` files and database credentials for development, tests,
and production. Production requires a non-placeholder `APP_SECRET_KEY` and
public HTTPS CORS origins; do not copy sample credentials into a deployment.
The deployment image defaults to `APP_ENV=production`. Local development may
use `APP_ENV=development` and localhost origins.

## Backups and restore tests

Create a separate random backup key outside the repository:

```sh
mkdir -p secrets backups
openssl rand -hex 32 > secrets/backup.key
chmod 600 secrets/backup.key
```

Set `BACKUP_ENCRYPTION_KEY_FILE`, `BACKUP_HOST_DIR`, and a separate
`RESTORE_DB_PASSWORD` in `.env`, then enable the backup services:

```sh
docker compose --profile backups up --build -d
docker compose --profile backups ps
```

The scheduler makes an encrypted and HMAC-authenticated database/application
backup daily at 02:00 UTC, keeps 30 days locally, and runs an isolated restore
validation weekly at 04:00 UTC. Keep an additional encrypted copy in a
different failure domain according to organizational policy; the local
directory alone is not protection against loss of the host. Configure alerts
from container logs for backup and restore-validation failures.

To manually create and test a backup:

```sh
docker compose --profile backups exec backup /usr/local/bin/backup.sh
docker compose --profile backups exec backup_validator \
  /usr/local/bin/validate_backup_restore.sh
```

The validator checks the HMAC before decryption, extracts the application key
into a private temporary directory, restores the database into a disposable
database with a restricted prefix, verifies a required table, then drops the
test database. For disaster recovery, decrypt and validate the archive first,
restore `database.sql` to the target database, and restore `application-data`
to the configured persistent application-data volume. Restore the same
`secret.key`; without it, encrypted face data cannot be read. Never restore
over production as part of the scheduled validation.
