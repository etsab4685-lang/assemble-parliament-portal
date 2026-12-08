
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import uuid
from datetime import date, datetime, timedelta
from functools import wraps
from urllib.error import HTTPError, URLError
from urllib.request import Request as URLRequest, urlopen
from urllib.parse import urlparse

from flask import Blueprint, current_app, g, jsonify, request, send_from_directory
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from PIL import Image, UnidentifiedImageError

from db_config import get_connection


members_api = Blueprint("parliament_members", __name__)
DATA_DIR = os.path.abspath(
    os.getenv("PARLIAMENT_DATA_DIR", os.path.dirname(os.path.abspath(__file__)))
)
MEMBER_IMAGE_DIR = os.path.join(DATA_DIR, "member_images")
PARLIAMENT_DOCUMENT_DIR = os.path.join(DATA_DIR, "parliament_documents")
MAX_MEMBERS = 187
MAX_IMAGE_SIZE = 5 * 1024 * 1024
MAX_PARLIAMENT_DOCUMENT_SIZE = 10 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
MEMBER_SEAT_LIMITS = {
    "مدينة أنجمينا (العاصمة)": 14,
    "واداي": 11,
    "لوغون الشرقي": 9,
    "مايو كيبي الشرقي": 9,
    "البطحة": 9,
    "لوغون الغربي": 8,
    "شاري باقرمي": 8,
    "موين شاري": 8,
    "تنجيلي": 8,
    "القيرا": 7,
    "كانم": 7,
    "مايو كيبي الغربي": 7,
    "بحر الغزال": 6,
    "بوركو": 6,
    "ماندول": 6,
    "سيلا": 6,
    "وادي فيرا": 6,
    "إنيدي الشرقية": 5,
    "إنيدي الغربية": 5,
    "حجر لميس": 4,
    "البحيرة": 4,
    "سلامات": 4,
    "التشاديون في الخارج": 4,
    "تيبستي": 2,
}
_MEMBER_SEAT_ALIASES = {
    "انجمينا": "مدينة أنجمينا (العاصمة)",
    "إنجمينا": "مدينة أنجمينا (العاصمة)",
    "مدينة انجمينا (العاصمة)": "مدينة أنجمينا (العاصمة)",
    "أبشي": "واداي",
    "موندو": "لوغون الغربي",
    "سار": "موين شاري",
    "فايا": "بوركو",
}
PARLIAMENT_DOCUMENT_TYPES = {
    "session_minutes",
    "bill",
    "report",
    "other",
}
WHATSAPP_PHONE_PATTERN = re.compile(r"^\+[1-9]\d{7,14}$")


class SessionValidationUnavailable(RuntimeError):
    pass


class MemberSeatLimitError(ValueError):
    pass


def _canonical_member_district(district):
    if not isinstance(district, str):
        return None
    value = district.strip()
    if value in MEMBER_SEAT_LIMITS:
        return value
    return _MEMBER_SEAT_ALIASES.get(value)


def _member_seat_counts(district_rows):
    counts = dict.fromkeys(MEMBER_SEAT_LIMITS, 0)
    for row in district_rows:
        district = row.get("district") if isinstance(row, dict) else row[0]
        canonical_district = _canonical_member_district(district)
        if canonical_district is not None:
            counts[canonical_district] += 1
    return counts


def _member_seat_capacities(cursor, exclude_member_id=None):
    if exclude_member_id is None:
        cursor.execute("SELECT district FROM parliament_members")
    else:
        cursor.execute(
            "SELECT district FROM parliament_members WHERE id <> %s",
            (exclude_member_id,),
        )
    counts = _member_seat_counts(cursor.fetchall())
    return [
        {
            "district": district,
            "capacity": capacity,
            "occupied": counts[district],
            "remaining": max(0, capacity - counts[district]),
        }
        for district, capacity in MEMBER_SEAT_LIMITS.items()
    ]


def _check_member_seat_capacity(cursor, district, exclude_member_id=None):
    canonical_district = _canonical_member_district(district)
    if canonical_district is None:
        raise MemberSeatLimitError("اختر ولاية أو دائرة من القائمة.")
    capacity = MEMBER_SEAT_LIMITS[canonical_district]
    availability = {
        item["district"]: item
        for item in _member_seat_capacities(cursor, exclude_member_id)
    }[canonical_district]
    if availability["remaining"] <= 0:
        raise MemberSeatLimitError(
            f"اكتمل عدد المقاعد في {canonical_district} ({capacity} مقعداً)."
        )


def _serializer():
    secret = os.getenv("APP_SECRET_KEY")
    if not secret or secret.startswith("replace_with_"):
        raise RuntimeError("APP_SECRET_KEY is not configured")
    return URLSafeTimedSerializer(secret, salt="parliament-admin")


def _session_idle_minutes():
    try:
        minutes = int(os.getenv("PARLIAMENT_SESSION_IDLE_MINUTES", "120"))
    except ValueError as error:
        raise RuntimeError("PARLIAMENT_SESSION_IDLE_MINUTES must be an integer") from error
    if not 5 <= minutes <= 720:
        raise RuntimeError("PARLIAMENT_SESSION_IDLE_MINUTES must be between 5 and 720")
    return minutes


def _session_identity(token):
    try:
        identity = _serializer().loads(token, max_age=43200)
    except (BadSignature, SignatureExpired, RuntimeError):
        return None, 401
    session_id = identity.get("sid")
    username = identity.get("username")
    role = identity.get("role")
    if not all(isinstance(value, str) and value for value in (session_id, username, role)):
        return None, 401

    connection = None
    cursor = None
    try:
        connection = _require_database()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT username, role, member_id, auth_method
            FROM parliament_auth_sessions
            WHERE session_id = %s AND username = %s AND role = %s
                AND revoked_at IS NULL
                AND last_activity_at >= DATE_SUB(NOW(), INTERVAL %s MINUTE)
                AND created_at >= DATE_SUB(NOW(), INTERVAL 12 HOUR)
            """,
            (session_id, username, role, _session_idle_minutes()),
        )
        session = cursor.fetchone()
        if session is None:
            return None, 401
        if role in {"admin", "editor"}:
            cursor.execute(
                """
                SELECT 1 FROM parliament_staff_accounts
                WHERE username = %s AND role = %s AND is_active = TRUE
                """,
                (username, role),
            )
        elif identity.get("auth_method") == "face" and role == "member":
            cursor.execute(
                """
                SELECT is_active FROM parliament_user_accounts
                WHERE member_id = %s AND role = 'member'
                """,
                (identity.get("member_id"),),
            )
            member_account = cursor.fetchone()
            if member_account is not None and not member_account["is_active"]:
                return None, 401
            cursor.execute(
                """
                SELECT 1 FROM parliament_members AS m
                JOIN parliament_member_faces AS f ON f.member_id = m.id
                WHERE m.id = %s
                """,
                (identity.get("member_id"),),
            )
        else:
            cursor.execute(
                """
                SELECT 1 FROM parliament_user_accounts
                WHERE username = %s AND role = %s AND is_active = TRUE
                    AND (member_id <=> %s)
                """,
                (username, role, identity.get("member_id")),
            )
        if cursor.fetchone() is None:
            return None, 401
        if (
            session.get("member_id") != identity.get("member_id")
            or session.get("auth_method") != identity.get("auth_method")
        ):
            return None, 401
        cursor.execute(
            "UPDATE parliament_auth_sessions SET last_activity_at = NOW() WHERE session_id = %s",
            (session_id,),
        )
        connection.commit()
        g.parliament_identity = identity
        return identity, None
    except Exception:
        current_app.logger.exception("Unable to validate authenticated session")
        return None, 503
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


def _authorized_roles(*roles):
    def decorator(handler):
        @wraps(handler)
        def wrapped(*args, **kwargs):
            authorization = request.headers.get("Authorization", "")
            scheme, _, token = authorization.partition(" ")
            if scheme.lower() != "bearer" or not token:
                return jsonify({"message": "تسجيل الدخول مطلوب."}), 401
            identity, status = _session_identity(token)
            if status == 503:
                return jsonify({"message": "تعذر التحقق من الجلسة حالياً."}), 503
            if status:
                return jsonify({"message": "انتهت الجلسة أو أُلغيت أو أن رمز الدخول غير صالح."}), 401
            if identity.get("role") not in roles:
                return jsonify({"message": "ليس لديك صلاحية لهذا الإجراء."}), 403
            return handler(*args, **kwargs)

        return wrapped

    return decorator


def _request_identity():
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    identity, status = _session_identity(token)
    if status == 503:
        raise SessionValidationUnavailable()
    if status:
        return None
    return identity


def _create_auth_session(connection, identity, auth_method="password"):
    if auth_method not in {"password", "face"}:
        raise ValueError("Unsupported authentication method")
    session_id = str(uuid.uuid4())
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            DELETE FROM parliament_auth_sessions
            WHERE created_at < DATE_SUB(NOW(), INTERVAL 1 DAY)
                OR revoked_at < DATE_SUB(NOW(), INTERVAL 1 DAY)
            """
        )
        cursor.execute(
            """
            INSERT INTO parliament_auth_sessions
                (session_id, username, role, member_id, auth_method)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                session_id,
                identity["username"],
                identity["role"],
                identity.get("member_id"),
                auth_method,
            ),
        )
    finally:
        cursor.close()
    return _serializer().dumps({**identity, "sid": session_id, "auth_method": auth_method})


def _append_audit_event(action, actor, role, response_status=200):
    if not all(isinstance(value, str) and value for value in (action, actor, role)):
        raise ValueError("Audit event identity and action are required")
    connection = None
    cursor = None
    try:
        connection = _require_database()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            INSERT IGNORE INTO parliament_audit_chain_head (id, current_hash)
            VALUES (1, %s)
            """,
            ("0" * 64,),
        )
        cursor.execute(
            "SELECT current_hash FROM parliament_audit_chain_head WHERE id = 1 FOR UPDATE"
        )
        previous_hash = cursor.fetchone()["current_hash"]
        event_data = {
            "actor": actor,
            "role": role,
            "action": action,
            "status": int(response_status),
            "previous_hash": previous_hash,
        }
        event_hash = hashlib.sha256(
            json.dumps(event_data, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        cursor.execute(
            """
            INSERT INTO parliament_audit_events
                (actor, role, action, response_status, previous_hash, event_hash)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (actor, role, action, response_status, previous_hash, event_hash),
        )
        cursor.execute(
            "UPDATE parliament_audit_chain_head SET current_hash = %s WHERE id = 1",
            (event_hash,),
        )
        connection.commit()
    except Exception:
        if connection is not None:
            connection.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


def _revoke_auth_sessions(connection, username):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            UPDATE parliament_auth_sessions
            SET revoked_at = COALESCE(revoked_at, NOW())
            WHERE username = %s AND revoked_at IS NULL
            """,
            (username,),
        )
        return cursor.rowcount
    finally:
        cursor.close()


@members_api.after_app_request
def _audit_authenticated_mutations(response):
    identity = getattr(g, "parliament_identity", None)
    if (
        identity
        and request.method not in {"GET", "HEAD", "OPTIONS"}
        and identity.get("role") in {"admin", "editor", "member", "employee"}
    ):
        try:
            _append_audit_event(
                request.endpoint or "unknown",
                identity["username"],
                identity["role"],
                response.status_code,
            )
        except Exception:
            current_app.logger.exception("Unable to append authenticated action to audit chain")
    return response


def _allowed_origins():
    configured_origins = os.getenv(
        "PARLIAMENT_ALLOWED_ORIGINS",
        "http://localhost,http://127.0.0.1",
    )
    origins = [
        value.strip()
        for value in configured_origins.split(",")
        if value.strip()
    ]
    if "*" in origins:
        raise RuntimeError("PARLIAMENT_ALLOWED_ORIGINS must not contain '*'.")
    if os.getenv("APP_ENV", "").strip().lower() == "production" and (
        not origins
        or any(
            value.startswith("http://")
            or "localhost" in value
            or "127.0.0.1" in value
            for value in origins
        )
    ):
        raise RuntimeError("Production CORS origins must use public HTTPS origins.")
    return origins


def _origin_allowed():
    origin = request.headers.get("Origin")
    return not origin or origin in _allowed_origins()


def _send_whatsapp_template(phone, language, heading, title, detail, link, event_key):
    access_token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    template_name = os.getenv("WHATSAPP_TEMPLATE_NAME", "").strip()
    if not access_token or not phone_number_id or not template_name:
        current_app.logger.warning(
            "WhatsApp delivery is not configured; skipped event %s", event_key
        )
        return False

    template_language = "fr" if language == "fr" else "ar"
    payload = {
        "messaging_product": "whatsapp",
        "to": phone,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": template_language},
            "components": [{
                "type": "body",
                "parameters": [
                    {"type": "text", "text": heading[:200]},
                    {"type": "text", "text": title[:200]},
                    {"type": "text", "text": detail[:500] or "-"},
                    {"type": "text", "text": link[:500] or "-"},
                ],
            }],
        },
    }
    api_version = os.getenv("WHATSAPP_API_VERSION", "v23.0").strip()
    url = f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages"
    outbound = URLRequest(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(outbound, timeout=8) as response:
            if response.status < 200 or response.status >= 300:
                current_app.logger.warning(
                    "WhatsApp delivery returned HTTP %s for event %s",
                    response.status,
                    event_key,
                )
                return False
        return True
    except HTTPError as error:
        current_app.logger.warning(
            "WhatsApp delivery returned HTTP %s for event %s",
            error.code,
            event_key,
        )
    except (URLError, TimeoutError, OSError) as error:
        current_app.logger.warning(
            "WhatsApp delivery failed for event %s: %s", event_key, error
        )
    return False


def _notify_whatsapp_subscribers(
    connection, category, heading, title, detail, path, committee_name=None
):
    if category not in {"sessions", "documents", "bills", "committees"}:
        raise ValueError(f"Unsupported WhatsApp notification category: {category}")
    _ensure_notification_subscription_table(connection)
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            f"""
            SELECT phone, language, committee_preferences
            FROM parliament_notification_subscriptions
            WHERE is_active = TRUE AND receives_{category} = TRUE
            """
        )
        recipients = cursor.fetchall()
    finally:
        cursor.close()

    public_url = os.getenv("SITE_PUBLIC_URL", "").strip().rstrip("/")
    link = f"{public_url}/{path.lstrip('/')}" if public_url else ""
    for recipient in recipients:
        if category == "committees":
            preferences = recipient["committee_preferences"] or "[]"
            if isinstance(preferences, list):
                preferred_committees = preferences
            else:
                try:
                    preferred_committees = json.loads(preferences)
                except (TypeError, ValueError):
                    current_app.logger.exception(
                        "Invalid committee preferences for a notification subscriber"
                    )
                    continue
            if not isinstance(preferred_committees, list):
                current_app.logger.error(
                    "Invalid committee preferences for a notification subscriber"
                )
                continue
            if preferred_committees and committee_name not in preferred_committees:
                continue
        _send_whatsapp_template(
            recipient["phone"],
            recipient["language"],
            heading[recipient["language"]] if isinstance(heading, dict) else heading,
            title,
            detail[recipient["language"]] if isinstance(detail, dict) else detail,
            link,
            f"{category}-published",
        )


def _ensure_notification_subscription_table(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_notification_subscriptions (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                phone VARCHAR(16) NOT NULL UNIQUE,
                language ENUM('ar', 'fr') NOT NULL DEFAULT 'ar',
                receives_sessions BOOLEAN NOT NULL DEFAULT FALSE,
                receives_documents BOOLEAN NOT NULL DEFAULT FALSE,
                receives_bills BOOLEAN NOT NULL DEFAULT FALSE,
                receives_committees BOOLEAN NOT NULL DEFAULT FALSE,
                committee_preferences JSON NULL,
                consented_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                unsubscribe_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                INDEX idx_notification_subscriptions_active (is_active)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        for column_name, column_definition in (
            ("receives_bills", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("receives_committees", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("committee_preferences", "JSON NULL"),
        ):
            cursor.execute(
                "SHOW COLUMNS FROM parliament_notification_subscriptions LIKE %s",
                (column_name,),
            )
            if cursor.fetchone() is None:
                cursor.execute(
                    f"ALTER TABLE parliament_notification_subscriptions "
                    f"ADD COLUMN {column_name} {column_definition}"
                )
        cursor.execute("SHOW COLUMNS FROM parliament_auth_sessions LIKE 'auth_method'")
        if cursor.fetchone() is None:
            cursor.execute(
                """
                ALTER TABLE parliament_auth_sessions
                ADD COLUMN auth_method ENUM('password', 'face') NOT NULL DEFAULT 'password'
                """
            )
        connection.commit()
    finally:
        cursor.close()


def _ensure_public_poll_tables(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_public_polls (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                question VARCHAR(255) NOT NULL,
                bill_title VARCHAR(255) NOT NULL DEFAULT '',
                options JSON NOT NULL,
                status ENUM('draft', 'open', 'closed') NOT NULL DEFAULT 'draft',
                created_by VARCHAR(120) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_public_polls_status (status, created_at)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_public_poll_votes (
                id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                poll_id INT NOT NULL,
                voter_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
                option_index TINYINT UNSIGNED NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_public_poll_voter (poll_id, voter_hash),
                CONSTRAINT fk_public_poll_vote FOREIGN KEY (poll_id)
                    REFERENCES parliament_public_polls (id) ON DELETE CASCADE
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        connection.commit()
    finally:
        cursor.close()


def _validate_public_poll(payload):
    if not isinstance(payload, dict):
        return None
    question = payload.get("question")
    bill_title = payload.get("billTitle", "")
    options = payload.get("options")
    status = payload.get("status", "draft")
    if (
        not isinstance(question, str)
        or not question.strip()
        or len(question) > 255
        or not isinstance(bill_title, str)
        or not bill_title.strip()
        or len(bill_title) > 255
        or not isinstance(options, list)
        or not 2 <= len(options) <= 6
        or any(
            not isinstance(option, str)
            or not option.strip()
            or len(option.strip()) > 120
            for option in options
        )
        or len({option.strip().casefold() for option in options}) != len(options)
        or not isinstance(status, str)
        or status not in {"draft", "open", "closed"}
    ):
        return None
    return (
        question.strip(),
        bill_title.strip(),
        json.dumps([option.strip() for option in options], ensure_ascii=False),
        status,
    )


def _poll_voter_hash(token):
    secret = os.getenv("APP_SECRET_KEY", "")
    if not secret or secret.startswith("replace_with_"):
        raise RuntimeError("APP_SECRET_KEY is not configured")
    return hmac.new(
        secret.encode("utf-8"), token.encode("ascii"), hashlib.sha256
    ).hexdigest()


def _require_database():
    connection = get_connection()
    if connection is None:
        raise RuntimeError("تعذر الاتصال بقاعدة البيانات. تحقق من إعدادات DB_*.")
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_members (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(120) NOT NULL,
                position VARCHAR(120) NOT NULL DEFAULT '',
                district VARCHAR(120) NOT NULL DEFAULT '',
                image VARCHAR(500) NOT NULL DEFAULT '',
                bio TEXT NOT NULL,
                social JSON NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        connection.commit()
    except Exception:
        connection.close()
        raise
    finally:
        cursor.close()
    return connection


def _ensure_voting_tables(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_projects (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                project_number VARCHAR(50) NULL UNIQUE,
                title VARCHAR(255) NOT NULL,
                description TEXT NOT NULL,
                submitted_by VARCHAR(120) NOT NULL DEFAULT '',
                status ENUM(
                    'draft', 'submitted', 'under_review', 'approved',
                    'rejected', 'withdrawn'
                ) NOT NULL DEFAULT 'submitted',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_parliament_project_title (title)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_staff_accounts (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(120) NOT NULL UNIQUE,
                role ENUM('admin', 'editor') NOT NULL UNIQUE,
                password_hash VARCHAR(255) NULL,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            INSERT IGNORE INTO parliament_staff_accounts (username, role)
            VALUES ('admin', 'admin'), ('news_editor', 'editor')
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_user_accounts (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(120) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                role ENUM('employee', 'member') NOT NULL,
                member_id INT NULL UNIQUE,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                CONSTRAINT fk_user_account_member FOREIGN KEY (member_id)
                    REFERENCES parliament_members (id) ON DELETE CASCADE
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        for table in ("parliament_staff_accounts", "parliament_user_accounts"):
            try:
                cursor.execute(
                    f"ALTER TABLE {table} ADD COLUMN avatar_url VARCHAR(512) NULL"
                )
            except Exception as error:
                if getattr(error, "errno", None) != 1060:
                    raise
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_member_faces (
                member_id INT NOT NULL PRIMARY KEY,
                face_descriptor MEDIUMTEXT NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                CONSTRAINT fk_member_face_member FOREIGN KEY (member_id)
                    REFERENCES parliament_members (id) ON DELETE CASCADE
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_member_face_images (
                member_id INT NOT NULL PRIMARY KEY,
                encrypted_image LONGBLOB NOT NULL,
                image_hash CHAR(64) NOT NULL,
                media_type VARCHAR(40) NOT NULL DEFAULT 'image/jpeg',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                CONSTRAINT fk_member_face_image_member FOREIGN KEY (member_id)
                    REFERENCES parliament_members (id) ON DELETE CASCADE
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_face_enrollment_requests (
                request_id VARCHAR(36) NOT NULL PRIMARY KEY,
                image_hash CHAR(64) NOT NULL UNIQUE,
                encrypted_image MEDIUMBLOB NOT NULL,
                profile JSON NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_votes (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                project_id INT NULL,
                title VARCHAR(255) NOT NULL,
                description TEXT NOT NULL,
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                status ENUM('draft', 'active', 'closed') NOT NULL DEFAULT 'draft',
                created_by VARCHAR(120) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                CONSTRAINT fk_parliament_vote_project FOREIGN KEY (project_id)
                    REFERENCES parliament_projects (id) ON DELETE RESTRICT,
                INDEX idx_parliament_vote_project (project_id)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute("SHOW COLUMNS FROM parliament_votes LIKE 'project_id'")
        if cursor.fetchone() is None:
            cursor.execute(
                "ALTER TABLE parliament_votes ADD COLUMN project_id INT NULL"
            )
            cursor.execute(
                """
                ALTER TABLE parliament_votes
                ADD CONSTRAINT fk_parliament_vote_project
                    FOREIGN KEY (project_id)
                    REFERENCES parliament_projects (id) ON DELETE RESTRICT
                """
            )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_ballots (
                id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                vote_id INT NOT NULL,
                member_id INT NOT NULL,
                choice ENUM('yes', 'no', 'abstain') NOT NULL,
                cast_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_parliament_ballot_voter (vote_id, member_id),
                CONSTRAINT fk_parliament_ballot_vote FOREIGN KEY (vote_id)
                    REFERENCES parliament_votes (id) ON DELETE CASCADE,
                CONSTRAINT fk_parliament_ballot_member FOREIGN KEY (member_id)
                    REFERENCES parliament_members (id) ON DELETE RESTRICT
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_auth_sessions (
                session_id CHAR(36) NOT NULL PRIMARY KEY,
                username VARCHAR(120) NOT NULL,
                role VARCHAR(20) NOT NULL,
                member_id INT NULL,
                auth_method ENUM('password', 'face') NOT NULL DEFAULT 'password',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_activity_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                revoked_at TIMESTAMP NULL,
                INDEX idx_auth_sessions_user (username, revoked_at),
                CONSTRAINT fk_auth_session_member FOREIGN KEY (member_id)
                    REFERENCES parliament_members (id) ON DELETE CASCADE
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_auth_challenges (
                challenge_id CHAR(36) NOT NULL PRIMARY KEY,
                username VARCHAR(120) NOT NULL,
                role VARCHAR(20) NOT NULL,
                code_hash CHAR(64) NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                attempts TINYINT UNSIGNED NOT NULL DEFAULT 0,
                consumed_at TIMESTAMP NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_auth_challenge_expiry (expires_at, consumed_at)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_auth_login_throttles (
                bucket_key CHAR(64) NOT NULL PRIMARY KEY,
                attempts TINYINT UNSIGNED NOT NULL DEFAULT 0,
                window_started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                locked_until TIMESTAMP NULL
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_audit_chain_head (
                id TINYINT UNSIGNED NOT NULL PRIMARY KEY,
                current_hash CHAR(64) NOT NULL
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_audit_events (
                id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                actor VARCHAR(120) NOT NULL,
                role VARCHAR(20) NOT NULL,
                action VARCHAR(120) NOT NULL,
                response_status SMALLINT UNSIGNED NOT NULL,
                previous_hash CHAR(64) NOT NULL,
                event_hash CHAR(64) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_audit_events_created (created_at)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()


def _project_data_table_name(project_id):
    if not isinstance(project_id, int) or project_id < 1:
        raise ValueError("Invalid parliamentary project id")
    return f"parliament_project_data_{project_id}"


def _project_data_table_exists(cursor, table_name):
    cursor.execute(
        """
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = DATABASE() AND table_name = %s
        """,
        (table_name,),
    )
    return cursor.fetchone() is not None


def _create_project_data_table(cursor, table_name):
    cursor.execute(
        f"""
        CREATE TABLE IF NOT EXISTS `{table_name}` (
            record_key VARCHAR(128) NOT NULL PRIMARY KEY,
            record_type ENUM('project', 'vote', 'ballot') NOT NULL,
            record_data JSON NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP,
            INDEX idx_project_record_type (record_type)
        ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        """
    )


def _sync_project_data_table(connection, project_id):
    table_name = _project_data_table_name(project_id)
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT * FROM parliament_projects WHERE id = %s",
            (project_id,),
        )
        project = cursor.fetchone()
        if project is None:
            return

        cursor.execute(f"DELETE FROM `{table_name}`")
        records = [
            (
                "project",
                "project",
                {
                    "id": project["id"],
                    "projectNumber": project["project_number"],
                    "title": project["title"],
                    "description": project["description"],
                    "submittedBy": project["submitted_by"],
                    "status": project["status"],
                    "createdAt": project["created_at"],
                    "updatedAt": project["updated_at"],
                },
            )
        ]
        cursor.execute(
            "SELECT * FROM parliament_votes WHERE project_id = %s ORDER BY id",
            (project_id,),
        )
        votes = cursor.fetchall()
        for vote in votes:
            records.append(
                (
                    f"vote:{vote['id']}",
                    "vote",
                    {
                        "id": vote["id"],
                        "projectId": vote["project_id"],
                        "title": vote["title"],
                        "description": vote["description"],
                        "startDate": vote["start_date"],
                        "endDate": vote["end_date"],
                        "status": vote["status"],
                        "createdBy": vote["created_by"],
                        "createdAt": vote["created_at"],
                        "updatedAt": vote["updated_at"],
                    },
                )
            )
        for vote in votes:
            cursor.execute(
                """
                SELECT b.id, b.vote_id, b.member_id, m.name AS member_name,
                    b.choice, b.cast_at
                FROM parliament_ballots AS b
                JOIN parliament_members AS m ON m.id = b.member_id
                WHERE b.vote_id = %s
                ORDER BY b.id
                """,
                (vote["id"],),
            )
            for ballot in cursor.fetchall():
                records.append(
                    (
                        f"ballot:{ballot['vote_id']}:{ballot['member_id']}",
                        "ballot",
                        {
                            "id": ballot["id"],
                            "voteId": ballot["vote_id"],
                            "memberId": ballot["member_id"],
                            "memberName": ballot["member_name"],
                            "choice": ballot["choice"],
                            "castAt": ballot["cast_at"],
                        },
                    )
                )
        cursor.executemany(
            f"""
            INSERT INTO `{table_name}` (record_key, record_type, record_data)
            VALUES (%s, %s, %s)
            """,
            [
                (key, record_type, json.dumps(data, ensure_ascii=False, default=str))
                for key, record_type, data in records
            ],
        )
    finally:
        cursor.close()


def _ensure_project_data_tables(connection):
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id FROM parliament_projects ORDER BY id")
        project_ids = [row["id"] for row in cursor.fetchall()]
        for project_id in project_ids:
            table_name = _project_data_table_name(project_id)
            if not _project_data_table_exists(cursor, table_name):
                _create_project_data_table(cursor, table_name)
                _sync_project_data_table(connection, project_id)
                connection.commit()
                continue
            cursor.execute(
                f"SELECT 1 FROM `{table_name}` WHERE record_key = 'project' LIMIT 1"
            )
            if cursor.fetchone() is None:
                _sync_project_data_table(connection, project_id)
                connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()


def _vote_from_row(connection, row):
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT m.id AS memberId, m.name, b.choice
            FROM parliament_ballots AS b
            JOIN parliament_members AS m ON m.id = b.member_id
            WHERE b.vote_id = %s
            ORDER BY b.cast_at, b.id
            """,
            (row["id"],),
        )
        voters = cursor.fetchall()
    finally:
        cursor.close()

    results = {"yes": 0, "no": 0, "abstain": 0}
    for voter in voters:
        results[voter["choice"]] += 1
    return {
        "id": row["id"],
        "projectId": row.get("project_id"),
        "projectTitle": row.get("project_title") or row["title"],
        "projectNumber": row.get("project_number") or "",
        "title": row["title"],
        "description": row["description"],
        "startDate": row["start_date"].isoformat(),
        "endDate": row["end_date"].isoformat(),
        "status": row["status"],
        "isOpen": (
            row["status"] == "active"
            and row["start_date"] <= date.today() <= row["end_date"]
        ),
        "results": results,
        "voters": voters,
    }


def _read_votes(include_drafts):
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        _ensure_project_data_tables(connection)
        cursor = connection.cursor(dictionary=True)
        if include_drafts:
            cursor.execute(
                """
                SELECT v.*, p.title AS project_title,
                    p.project_number AS project_number
                FROM parliament_votes AS v
                LEFT JOIN parliament_projects AS p ON p.id = v.project_id
                ORDER BY v.id DESC
                """
            )
        else:
            cursor.execute(
                """
                SELECT v.*, p.title AS project_title,
                    p.project_number AS project_number
                FROM parliament_votes AS v
                LEFT JOIN parliament_projects AS p ON p.id = v.project_id
                WHERE v.status != 'draft'
                ORDER BY v.id DESC
                """
            )
        rows = cursor.fetchall()
        cursor.close()
        return jsonify([_vote_from_row(connection, row) for row in rows])
    except Exception:
        current_app.logger.exception("Unable to load parliamentary votes")
        return jsonify({"message": "تعذر تحميل جلسات التصويت من قاعدة البيانات."}), 503
    finally:
        if connection is not None:
            connection.close()


def _validate_vote_payload(payload):
    if not isinstance(payload, dict):
        return None
    title = payload.get("title")
    description = payload.get("description")
    project_title = payload.get("projectTitle")
    project_number = payload.get("projectNumber", "")
    project_description = payload.get("projectDescription", description)
    start_date = payload.get("startDate")
    end_date = payload.get("endDate")
    status = payload.get("status")
    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title) > 255
        or not isinstance(project_title, str)
        or not project_title.strip()
        or len(project_title) > 255
        or not isinstance(project_number, str)
        or len(project_number) > 50
        or not isinstance(project_description, str)
        or len(project_description) > 5000
        or not isinstance(description, str)
        or not description.strip()
        or len(description) > 5000
        or not isinstance(start_date, str)
        or not isinstance(end_date, str)
        or not isinstance(status, str)
        or status not in {"draft", "active", "closed"}
    ):
        return None
    try:
        parsed_start = date.fromisoformat(start_date)
        parsed_end = date.fromisoformat(end_date)
    except ValueError:
        return None
    if parsed_end < parsed_start:
        return None
    return (
        project_number.strip() or None,
        project_title.strip(),
        project_description.strip(),
        title.strip(),
        description.strip(),
        parsed_start,
        parsed_end,
        status,
    )


def _get_or_create_project(cursor, fields, username):
    project_number, project_title, project_description = fields[:3]
    if project_number:
        cursor.execute(
            "SELECT id FROM parliament_projects WHERE project_number = %s FOR UPDATE",
            (project_number,),
        )
    else:
        cursor.execute(
            """
            SELECT id FROM parliament_projects
            WHERE project_number IS NULL AND title = %s
            FOR UPDATE
            """,
            (project_title,),
        )
    project = cursor.fetchone()
    if project:
        cursor.execute(
            """
            UPDATE parliament_projects
            SET title = %s, description = %s
            WHERE id = %s
            """,
            (project_title, project_description, project["id"]),
        )
        return project["id"]

    cursor.execute(
        """
        INSERT INTO parliament_projects
            (project_number, title, description, submitted_by)
        VALUES (%s, %s, %s, %s)
        """,
        (project_number, project_title, project_description, username),
    )
    return cursor.lastrowid


def _member_from_row(row):
    social = row.get("social")
    if isinstance(social, str):
        try:
            social = json.loads(social)
        except json.JSONDecodeError:
            social = {}
    return {
        "id": row["id"],
        "name": row["name"],
        "position": row["position"],
        "district": row["district"],
        "image": row["image"],
        "bio": row["bio"],
        "social": social or {},
    }


def _ensure_member_committees_table(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_member_committees (
                member_id INT NOT NULL,
                committee_name VARCHAR(255) NOT NULL,
                PRIMARY KEY (member_id, committee_name),
                CONSTRAINT fk_member_committee_member FOREIGN KEY (member_id)
                    REFERENCES parliament_members (id) ON DELETE CASCADE
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        connection.commit()
    finally:
        cursor.close()


def _save_member_committees(cursor, member_id, committees):
    cursor.execute(
        "DELETE FROM parliament_member_committees WHERE member_id = %s",
        (member_id,),
    )
    for committee_name in committees:
        cursor.execute(
            """
            INSERT INTO parliament_member_committees (member_id, committee_name)
            VALUES (%s, %s)
            """,
            (member_id, committee_name),
        )


def _read_member_committees(connection, member_ids):
    committees_by_member = {member_id: [] for member_id in member_ids}
    if not member_ids:
        return committees_by_member
    placeholders = ", ".join(["%s"] * len(member_ids))
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            f"""
            SELECT member_id, committee_name
            FROM parliament_member_committees
            WHERE member_id IN ({placeholders})
            ORDER BY committee_name
            """,
            tuple(member_ids),
        )
        for row in cursor.fetchall():
            committees_by_member[row["member_id"]].append(row["committee_name"])
    finally:
        cursor.close()
    return committees_by_member


def _validate_member(payload):
    if not isinstance(payload, dict):
        return None

    limits = {
        "name": 120,
        "position": 120,
        "district": 120,
        "image": 500,
        "bio": 5000,
    }
    member = {}
    for field, limit in limits.items():
        value = payload.get(field, "")
        if not isinstance(value, str) or len(value) > limit:
            return None
        member[field] = value.strip()
    if not member["name"]:
        return None
    image = member["image"]
    image_url = urlparse(image)
    if image and not (
        image.startswith("/member-images/")
        or image.startswith("img/")
        or image_url.scheme in {"http", "https"}
    ):
        return None

    social = payload.get("social", {})
    if not isinstance(social, dict):
        return None
    if any(not isinstance(value, str) or len(value) > 500 for value in social.values()):
        return None
    member["social"] = social
    committees = payload.get("committees", [])
    if (
        not isinstance(committees, list)
        or len(committees) > 30
        or any(
            not isinstance(name, str) or not name.strip() or len(name.strip()) > 255
            for name in committees
        )
    ):
        return None
    member["committees"] = list(dict.fromkeys(name.strip() for name in committees))
    return member


_BILL_STAGES = {
    "submitted",
    "committee_review",
    "plenary_debate",
    "voting",
    "approved",
    "rejected",
    "withdrawn",
}

def _ensure_parliament_sessions_table(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_sessions (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                title VARCHAR(255) NOT NULL,
                description TEXT NOT NULL,
                session_at DATETIME NOT NULL,
                location VARCHAR(255) NOT NULL DEFAULT '',
                stream_url VARCHAR(500) NOT NULL DEFAULT '',
                recording_url VARCHAR(500) NOT NULL DEFAULT '',
                minutes_url VARCHAR(500) NOT NULL DEFAULT '',
                summary TEXT NULL,
                created_by VARCHAR(120) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_parliament_sessions_at (session_at)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        for column_name, column_definition in (
            ("stream_url", "VARCHAR(500) NOT NULL DEFAULT ''"),
            ("recording_url", "VARCHAR(500) NOT NULL DEFAULT ''"),
            ("minutes_url", "VARCHAR(500) NOT NULL DEFAULT ''"),
            ("summary", "TEXT NULL"),
        ):
            cursor.execute(
                f"SHOW COLUMNS FROM parliament_sessions LIKE %s",
                (column_name,),
            )
            if cursor.fetchone() is None:
                cursor.execute(
                    f"ALTER TABLE parliament_sessions ADD COLUMN "
                    f"{column_name} {column_definition}"
                )
        connection.commit()
    finally:
        cursor.close()


def _ensure_attendance_table(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_session_attendance (
                id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                session_id INT NOT NULL,
                member_id INT NOT NULL,
                status ENUM('present', 'absent', 'excused') NOT NULL,
                recorded_by VARCHAR(120) NOT NULL,
                recorded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_session_member_attendance (session_id, member_id),
                CONSTRAINT fk_attendance_session FOREIGN KEY (session_id)
                    REFERENCES parliament_sessions (id) ON DELETE CASCADE,
                CONSTRAINT fk_attendance_member FOREIGN KEY (member_id)
                    REFERENCES parliament_members (id) ON DELETE CASCADE,
                INDEX idx_attendance_session_status (session_id, status)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        connection.commit()
    finally:
        cursor.close()


def _validate_parliament_session(payload):
    if not isinstance(payload, dict):
        return None
    title = payload.get("title")
    description = payload.get("description", "")
    session_at = payload.get("sessionAt")
    location = payload.get("location", "")
    stream_url = payload.get("streamUrl", "")
    recording_url = payload.get("recordingUrl", "")
    minutes_url = payload.get("minutesUrl", "")
    summary = payload.get("summary", "")
    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title) > 255
        or not isinstance(description, str)
        or len(description) > 5000
        or not isinstance(session_at, str)
        or not isinstance(location, str)
        or len(location) > 255
        or not isinstance(stream_url, str)
        or len(stream_url) > 500
        or not isinstance(recording_url, str)
        or len(recording_url) > 500
        or not isinstance(minutes_url, str)
        or len(minutes_url) > 500
        or not isinstance(summary, str)
        or len(summary) > 5000
    ):
        return None
    for url in (stream_url, recording_url, minutes_url):
        if url:
            parsed_url = urlparse(url)
            if parsed_url.scheme != "https" or not parsed_url.netloc:
                return None
    try:
        parsed_session_at = datetime.strptime(session_at, "%Y-%m-%dT%H:%M")
    except ValueError:
        return None
    return (
        title.strip(),
        description.strip(),
        parsed_session_at,
        location.strip(),
        stream_url.strip(),
        recording_url.strip(),
        minutes_url.strip(),
        summary.strip(),
    )


def _read_parliament_sessions():
    connection = None
    try:
        connection = _require_database()
        _ensure_parliament_sessions_table(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, title, description, session_at, location, stream_url,
                recording_url, minutes_url, summary
            FROM parliament_sessions
            ORDER BY session_at, id
            """
        )
        sessions = [
            {
                "id": row["id"],
                "title": row["title"],
                "description": row["description"],
                "sessionAt": row["session_at"].strftime("%Y-%m-%dT%H:%M"),
                "location": row["location"],
                "streamUrl": row["stream_url"],
                "recordingUrl": row["recording_url"],
                "minutesUrl": row["minutes_url"],
                "summary": row["summary"] or "",
            }
            for row in cursor.fetchall()
        ]
        cursor.close()
        return jsonify(sessions)
    except Exception:
        current_app.logger.exception("Unable to load parliamentary sessions")
        return jsonify({"message": "تعذر تحميل جدول الجلسات."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/sessions")
def list_public_parliament_sessions():
    return _read_parliament_sessions()


@members_api.get("/sessions/manage")
@_authorized_roles("admin", "editor")
def list_parliament_sessions_for_management():
    return _read_parliament_sessions()


@members_api.get("/sessions/<int:session_id>/attendance")
@_authorized_roles("admin", "editor")
def get_session_attendance(session_id):
    connection = None
    try:
        connection = _require_database()
        _ensure_attendance_table(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT m.id, m.name, COALESCE(a.status, 'absent') AS status
            FROM parliament_members AS m
            LEFT JOIN parliament_session_attendance AS a
              ON a.member_id = m.id AND a.session_id = %s
            ORDER BY m.name
            """,
            (session_id,),
        )
        rows = cursor.fetchall()
        cursor.close()
        return jsonify([
            {"memberId": row["id"], "memberName": row["name"], "status": row["status"]}
            for row in rows
        ])
    except Exception:
        current_app.logger.exception("Unable to load parliamentary attendance")
        return jsonify({"message": "تعذر تحميل سجل الحضور."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.put("/sessions/<int:session_id>/attendance")
@_authorized_roles("admin", "editor")
def save_session_attendance(session_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بتحديث الحضور."}), 403
    payload = request.get_json(silent=True)
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list) or len(records) > MAX_MEMBERS:
        return jsonify({"message": "بيانات الحضور غير صالحة."}), 400

    normalized = {}
    for record in records:
        if not isinstance(record, dict):
            return jsonify({"message": "بيانات الحضور غير صالحة."}), 400
        member_id = record.get("memberId")
        status = record.get("status")
        if (
            not isinstance(member_id, int)
            or isinstance(member_id, bool)
            or member_id < 1
            or status not in {"present", "absent", "excused"}
        ):
            return jsonify({"message": "بيانات الحضور غير صالحة."}), 400
        normalized[member_id] = status

    identity = _request_identity()
    connection = None
    try:
        connection = _require_database()
        _ensure_attendance_table(connection)
        cursor = connection.cursor()
        cursor.execute("SELECT id FROM parliament_sessions WHERE id = %s", (session_id,))
        if cursor.fetchone() is None:
            cursor.close()
            return jsonify({"message": "الجلسة غير موجودة."}), 404
        for member_id, status in normalized.items():
            cursor.execute(
                """
                INSERT INTO parliament_session_attendance
                    (session_id, member_id, status, recorded_by)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    status = VALUES(status),
                    recorded_by = VALUES(recorded_by),
                    recorded_at = CURRENT_TIMESTAMP
                """,
                (session_id, member_id, status, identity["username"]),
            )
        connection.commit()
        cursor.close()
        _append_audit_event(
            f"attendance.updated session={session_id}",
            identity["username"],
            identity["role"],
        )
        return jsonify({"status": "success", "updated": len(normalized)})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to save parliamentary attendance")
        return jsonify({"message": "تعذر حفظ سجل الحضور."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/sessions")
@_authorized_roles("admin", "editor")
def create_parliament_session():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإضافة جلسة."}), 403
    fields = _validate_parliament_session(request.get_json(silent=True))
    if fields is None:
        return jsonify({"message": "بيانات الجلسة غير صالحة."}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_parliament_sessions_table(connection)
        authorization = request.headers.get("Authorization", "")
        identity = _serializer().loads(
            authorization.partition(" ")[2], max_age=43200
        )
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO parliament_sessions
                (title, description, session_at, location, stream_url, recording_url,
                    minutes_url, summary, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (*fields, identity["username"]),
        )
        session_id = cursor.lastrowid
        connection.commit()
        cursor.close()
        try:
            _notify_whatsapp_subscribers(
                connection,
                "sessions",
                {
                    "ar": "جلسة برلمانية جديدة",
                    "fr": "Nouvelle séance parlementaire",
                },
                fields[0],
                f"{fields[1]} — {fields[2].strftime('%Y-%m-%d %H:%M')}",
                "sessions.html",
            )
        except Exception:
            current_app.logger.exception(
                "Session %s was saved but WhatsApp notifications failed", session_id
            )
        return jsonify({"id": session_id}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to create parliamentary session")
        return jsonify({"message": "تعذر إضافة الجلسة."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.put("/sessions/<int:session_id>")
@_authorized_roles("admin", "editor")
def update_parliament_session(session_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بتعديل الجلسة."}), 403
    fields = _validate_parliament_session(request.get_json(silent=True))
    if fields is None:
        return jsonify({"message": "بيانات الجلسة غير صالحة."}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_parliament_sessions_table(connection)
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE parliament_sessions
            SET title = %s, description = %s, session_at = %s, location = %s,
                stream_url = %s, recording_url = %s, minutes_url = %s,
                summary = %s
            WHERE id = %s
            """,
            (*fields, session_id),
        )
        if cursor.rowcount == 0:
            cursor.execute(
                "SELECT id FROM parliament_sessions WHERE id = %s",
                (session_id,),
            )
            if cursor.fetchone() is None:
                cursor.close()
                return jsonify({"message": "الجلسة غير موجودة."}), 404
        connection.commit()
        cursor.close()
        try:
            _notify_whatsapp_subscribers(
                connection,
                "sessions",
                {
                    "ar": "تحديث جلسة برلمانية",
                    "fr": "Mise à jour d’une séance parlementaire",
                },
                fields[0],
                fields[1] or fields[2].strftime("%Y-%m-%d %H:%M"),
                "sessions.html",
            )
        except Exception:
            current_app.logger.exception(
                "Session %s was updated but WhatsApp notifications failed",
                session_id,
            )
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to update parliamentary session")
        return jsonify({"message": "تعذر تحديث الجلسة."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.delete("/sessions/<int:session_id>")
@_authorized_roles("admin", "editor")
def delete_parliament_session(session_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بحذف الجلسة."}), 403
    connection = None
    try:
        connection = _require_database()
        _ensure_parliament_sessions_table(connection)
        cursor = connection.cursor()
        cursor.execute(
            "DELETE FROM parliament_sessions WHERE id = %s",
            (session_id,),
        )
        if cursor.rowcount == 0:
            cursor.close()
            return jsonify({"message": "الجلسة غير موجودة."}), 404
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to delete parliamentary session")
        return jsonify({"message": "تعذر حذف الجلسة."}), 503
    finally:
        if connection is not None:
            connection.close()


def _ensure_committee_activity_table(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_committee_activities (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                committee_name VARCHAR(160) NOT NULL,
                activity_type ENUM('meeting', 'report') NOT NULL,
                title VARCHAR(255) NOT NULL,
                description TEXT NOT NULL,
                activity_date DATE NOT NULL,
                document_url VARCHAR(500) NOT NULL DEFAULT '',
                created_by VARCHAR(120) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_committee_activity_date (committee_name, activity_date)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        connection.commit()
    finally:
        cursor.close()


@members_api.get("/committee-activities")
def list_committee_activities():
    connection = None
    try:
        connection = _require_database()
        _ensure_committee_activity_table(connection)
        committee_name = request.args.get("committee", "").strip()
        cursor = connection.cursor(dictionary=True)
        if committee_name:
            cursor.execute(
                """
                SELECT id, committee_name, activity_type, title, description,
                    activity_date, document_url
                FROM parliament_committee_activities
                WHERE committee_name = %s
                ORDER BY activity_date DESC, id DESC
                """,
                (committee_name,),
            )
        else:
            cursor.execute(
                """
                SELECT id, committee_name, activity_type, title, description,
                    activity_date, document_url
                FROM parliament_committee_activities
                ORDER BY activity_date DESC, id DESC
                """
            )
        activities = [
            {
                "id": row["id"],
                "committeeName": row["committee_name"],
                "type": row["activity_type"],
                "title": row["title"],
                "description": row["description"],
                "date": row["activity_date"].isoformat(),
                "documentUrl": row["document_url"],
            }
            for row in cursor.fetchall()
        ]
        cursor.close()
        return jsonify(activities)
    except Exception:
        current_app.logger.exception("Unable to load parliamentary committee activities")
        return jsonify({"message": "تعذر تحميل اجتماعات وتقارير اللجان."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/committee-activities")
@_authorized_roles("admin", "editor")
def create_committee_activity():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بنشر نشاط لجنة."}), 403
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": "بيانات نشاط اللجنة غير صالحة."}), 400
    committee_name = payload.get("committeeName")
    activity_type = payload.get("type")
    title = payload.get("title")
    description = payload.get("description", "")
    activity_date = payload.get("date")
    document_url = payload.get("documentUrl", "")
    if (
        not isinstance(committee_name, str)
        or not committee_name.strip()
        or len(committee_name) > 160
        or not isinstance(activity_type, str)
        or activity_type not in {"meeting", "report"}
        or not isinstance(title, str)
        or not title.strip()
        or len(title) > 255
        or not isinstance(description, str)
        or len(description) > 5000
        or not isinstance(activity_date, str)
        or not isinstance(document_url, str)
        or len(document_url) > 500
    ):
        return jsonify({"message": "بيانات نشاط اللجنة غير صالحة."}), 400
    try:
        parsed_date = date.fromisoformat(activity_date)
    except ValueError:
        return jsonify({"message": "تاريخ نشاط اللجنة غير صالح."}), 400
    if document_url:
        parsed_url = urlparse(document_url)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            return jsonify({"message": "يجب أن يكون رابط الوثيقة HTTPS صالحاً."}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_committee_activity_table(connection)
        identity = g.parliament_identity
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO parliament_committee_activities
                (committee_name, activity_type, title, description,
                    activity_date, document_url, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                committee_name.strip(),
                activity_type,
                title.strip(),
                description.strip(),
                parsed_date,
                document_url.strip(),
                identity["username"],
            ),
        )
        activity_id = cursor.lastrowid
        connection.commit()
        cursor.close()
        try:
            _notify_whatsapp_subscribers(
                connection,
                "committees",
                {
                    "ar": "مستجد جديد من لجنة برلمانية",
                    "fr": "Nouvelle actualité d’une commission parlementaire",
                },
                title.strip(),
                f"{committee_name.strip()} — {parsed_date.isoformat()}",
                "committee-activities.html",
                committee_name.strip(),
            )
        except Exception:
            current_app.logger.exception(
                "Committee activity %s was saved but notifications failed", activity_id
            )
        return jsonify({"id": activity_id}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to publish parliamentary committee activity")
        return jsonify({"message": "تعذر نشر نشاط اللجنة."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.delete("/committee-activities/<int:activity_id>")
@_authorized_roles("admin", "editor")
def delete_committee_activity(activity_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بحذف نشاط لجنة."}), 403
    connection = None
    try:
        connection = _require_database()
        _ensure_committee_activity_table(connection)
        cursor = connection.cursor()
        cursor.execute(
            "DELETE FROM parliament_committee_activities WHERE id = %s",
            (activity_id,),
        )
        if cursor.rowcount == 0:
            cursor.close()
            return jsonify({"message": "نشاط اللجنة غير موجود."}), 404
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to delete parliamentary committee activity")
        return jsonify({"message": "تعذر حذف نشاط اللجنة."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/polls")
def list_public_polls():
    token = request.headers.get("X-Poll-Voter-Token", "")
    voter_hash = None
    if token:
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,100}", token):
            return jsonify({"message": "رمز التصويت غير صالح."}), 400
        try:
            voter_hash = _poll_voter_hash(token)
        except RuntimeError:
            current_app.logger.exception("Public poll voting is not configured")
            return jsonify({"message": "التصويت العام غير متاح حالياً."}), 503

    connection = None
    try:
        connection = _require_database()
        _ensure_public_poll_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, question, bill_title, options, status, created_at
            FROM parliament_public_polls
            WHERE status IN ('open', 'closed')
            ORDER BY created_at DESC, id DESC
            """
        )
        polls = cursor.fetchall()
        results = []
        for poll in polls:
            options = poll["options"]
            if isinstance(options, str):
                options = json.loads(options)
            cursor.execute(
                """
                SELECT option_index, COUNT(*) AS votes
                FROM parliament_public_poll_votes
                WHERE poll_id = %s
                GROUP BY option_index
                """,
                (poll["id"],),
            )
            counts = {row["option_index"]: int(row["votes"]) for row in cursor.fetchall()}
            total_votes = sum(counts.values())
            has_voted = False
            if voter_hash:
                cursor.execute(
                    """
                    SELECT 1 FROM parliament_public_poll_votes
                    WHERE poll_id = %s AND voter_hash = %s
                    """,
                    (poll["id"], voter_hash),
                )
                has_voted = cursor.fetchone() is not None
            results.append({
                "id": poll["id"],
                "question": poll["question"],
                "billTitle": poll["bill_title"],
                "status": poll["status"],
                "createdAt": poll["created_at"].isoformat(),
                "options": options,
                "hasVoted": has_voted,
                "results": (
                    {
                        "counts": [counts.get(index, 0) for index in range(len(options))],
                        "total": total_votes,
                    }
                    if poll["status"] == "closed"
                    else None
                ),
            })
        cursor.close()
        return jsonify(results)
    except Exception:
        current_app.logger.exception("Unable to load public opinion polls")
        return jsonify({"message": "تعذر تحميل استطلاعات الرأي."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/polls/manage")
@_authorized_roles("admin", "editor")
def list_public_polls_for_management():
    connection = None
    try:
        connection = _require_database()
        _ensure_public_poll_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, question, bill_title, options, status, created_at
            FROM parliament_public_polls
            ORDER BY created_at DESC, id DESC
            """
        )
        polls = []
        for poll in cursor.fetchall():
            options = poll["options"]
            if isinstance(options, str):
                options = json.loads(options)
            polls.append({
                "id": poll["id"],
                "question": poll["question"],
                "billTitle": poll["bill_title"],
                "options": options,
                "status": poll["status"],
                "createdAt": poll["created_at"].isoformat(),
            })
        cursor.close()
        return jsonify(polls)
    except Exception:
        current_app.logger.exception("Unable to load public opinion polls for management")
        return jsonify({"message": "تعذر تحميل استطلاعات الرأي للإدارة."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/polls")
@_authorized_roles("admin", "editor")
def create_public_poll():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإنشاء استطلاع."}), 403
    fields = _validate_public_poll(request.get_json(silent=True))
    if fields is None:
        return jsonify({"message": "بيانات الاستطلاع أو خياراته غير صالحة."}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_public_poll_tables(connection)
        authorization = request.headers.get("Authorization", "")
        identity = _serializer().loads(
            authorization.partition(" ")[2], max_age=43200
        )
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO parliament_public_polls
                (question, bill_title, options, status, created_by)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (*fields, identity["username"]),
        )
        poll_id = cursor.lastrowid
        connection.commit()
        cursor.close()
        return jsonify({"id": poll_id}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to create public opinion poll")
        return jsonify({"message": "تعذر إنشاء الاستطلاع."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.put("/polls/<int:poll_id>")
@_authorized_roles("admin", "editor")
def update_public_poll_status(poll_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بتحديث الاستطلاع."}), 403
    payload = request.get_json(silent=True)
    status = payload.get("status") if isinstance(payload, dict) else None
    if not isinstance(status, str) or status not in {"draft", "open", "closed"}:
        return jsonify({"message": "حالة الاستطلاع غير صالحة."}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_public_poll_tables(connection)
        cursor = connection.cursor()
        cursor.execute(
            "SELECT status FROM parliament_public_polls WHERE id = %s FOR UPDATE",
            (poll_id,),
        )
        poll = cursor.fetchone()
        if poll is None:
            cursor.close()
            return jsonify({"message": "الاستطلاع غير موجود."}), 404
        if (
            (poll[0] == "closed" and status != "closed")
            or (poll[0] == "open" and status == "draft")
        ):
            cursor.close()
            return jsonify({"message": "لا يمكن التراجع عن حالة الاستطلاع بعد نشره أو إغلاقه."}), 409
        cursor.execute(
            "UPDATE parliament_public_polls SET status = %s WHERE id = %s",
            (status, poll_id),
        )
        connection.commit()
        cursor.close()
        return jsonify({"status": status})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to update public opinion poll")
        return jsonify({"message": "تعذر تحديث حالة الاستطلاع."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.delete("/polls/<int:poll_id>")
@_authorized_roles("admin", "editor")
def delete_public_poll(poll_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بحذف الاستطلاع."}), 403
    connection = None
    try:
        connection = _require_database()
        _ensure_public_poll_tables(connection)
        cursor = connection.cursor()
        cursor.execute(
            "SELECT status FROM parliament_public_polls WHERE id = %s",
            (poll_id,),
        )
        poll = cursor.fetchone()
        if poll is None:
            cursor.close()
            return jsonify({"message": "الاستطلاع غير موجود."}), 404
        if poll[0] != "draft":
            cursor.close()
            return jsonify({"message": "يمكن حذف المسودات فقط."}), 409
        cursor.execute("DELETE FROM parliament_public_polls WHERE id = %s", (poll_id,))
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to delete public opinion poll")
        return jsonify({"message": "تعذر حذف الاستطلاع."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/polls/<int:poll_id>/votes")
def cast_public_poll_vote(poll_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بالتصويت."}), 403
    payload = request.get_json(silent=True)
    option_index = payload.get("optionIndex") if isinstance(payload, dict) else None
    token = payload.get("voterToken") if isinstance(payload, dict) else None
    if (
        not isinstance(option_index, int)
        or isinstance(option_index, bool)
        or not isinstance(token, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{32,100}", token)
    ):
        return jsonify({"message": "بيانات التصويت غير صالحة."}), 400
    try:
        voter_hash = _poll_voter_hash(token)
    except RuntimeError:
        current_app.logger.exception("Public poll voting is not configured")
        return jsonify({"message": "التصويت العام غير متاح حالياً."}), 503

    connection = None
    try:
        connection = _require_database()
        _ensure_public_poll_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT options, status FROM parliament_public_polls WHERE id = %s",
            (poll_id,),
        )
        poll = cursor.fetchone()
        if poll is None:
            cursor.close()
            return jsonify({"message": "الاستطلاع غير موجود."}), 404
        options = poll["options"]
        if isinstance(options, str):
            options = json.loads(options)
        if poll["status"] != "open":
            cursor.close()
            return jsonify({"message": "هذا الاستطلاع غير مفتوح للتصويت."}), 409
        if option_index < 0 or option_index >= len(options):
            cursor.close()
            return jsonify({"message": "الخيار المحدد غير موجود."}), 400
        cursor.execute(
            """
            INSERT INTO parliament_public_poll_votes (poll_id, voter_hash, option_index)
            VALUES (%s, %s, %s)
            """,
            (poll_id, voter_hash, option_index),
        )
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"}), 201
    except Exception as error:
        if connection is not None:
            connection.rollback()
        if getattr(error, "errno", None) == 1062:
            return jsonify({"message": "تم تسجيل صوت من هذا المتصفح مسبقاً."}), 409
        current_app.logger.exception("Unable to record public opinion poll vote")
        return jsonify({"message": "تعذر تسجيل التصويت."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/statistics")
def get_public_parliament_statistics():
    connection = None
    try:
        connection = _require_database()
        _ensure_parliament_sessions_table(connection)
        _ensure_bill_tracking_tables(connection)
        _ensure_voting_tables(connection)
        _ensure_attendance_table(connection)
        _ensure_committee_activity_table(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT COUNT(*) AS total,
                COALESCE(SUM(session_at >= NOW()), 0) AS upcoming,
                COALESCE(SUM(session_at < NOW()), 0) AS completed
            FROM parliament_sessions
            """
        )
        sessions = cursor.fetchone()
        cursor.execute(
            """
            SELECT current_stage, COUNT(*) AS count
            FROM parliament_bill_projects
            GROUP BY current_stage
            """
        )
        bill_stages = {
            row["current_stage"]: int(row["count"]) for row in cursor.fetchall()
        }
        cursor.execute(
            """
            SELECT COUNT(*) AS total,
                COALESCE(SUM(status = 'open'), 0) AS open,
                COALESCE(SUM(status = 'closed'), 0) AS closed
            FROM parliament_votes
            """
        )
        votes = cursor.fetchone()
        cursor.execute(
            """
            SELECT b.choice, COUNT(*) AS count
            FROM parliament_ballots AS b
            JOIN parliament_votes AS v ON v.id = b.vote_id
            WHERE v.status = 'closed'
            GROUP BY b.choice
            """
        )
        vote_choices = {row["choice"]: int(row["count"]) for row in cursor.fetchall()}
        cursor.execute(
            """
            SELECT status, COUNT(*) AS count
            FROM parliament_session_attendance
            GROUP BY status
            """
        )
        attendance = {row["status"]: int(row["count"]) for row in cursor.fetchall()}
        cursor.execute(
            """
            SELECT COUNT(DISTINCT committee_name) AS total
            FROM parliament_committee_activities
            """
        )
        committees = cursor.fetchone()
        cursor.close()
        return jsonify({
            "sessions": {key: int(value) for key, value in sessions.items()},
            "bills": {
                "total": sum(bill_stages.values()),
                "byStage": bill_stages,
            },
            "votes": {
                "total": int(votes["total"]),
                "open": int(votes["open"]),
                "closed": int(votes["closed"]),
                "ballots": sum(vote_choices.values()),
                "choices": {
                    "yes": vote_choices.get("yes", 0),
                    "no": vote_choices.get("no", 0),
                    "abstain": vote_choices.get("abstain", 0),
                },
            },
            "attendance": {
                "present": attendance.get("present", 0),
                "absent": attendance.get("absent", 0),
                "excused": attendance.get("excused", 0),
                "records": sum(attendance.values()),
            },
            "committees": {
                "active": int(committees["total"]),
            },
        })
    except Exception:
        current_app.logger.exception("Unable to load public parliamentary statistics")
        return jsonify({"message": "تعذر تحميل الإحصاءات البرلمانية."}), 503
    finally:
        if connection is not None:
            connection.close()


def _ensure_bill_tracking_tables(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_bill_projects (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                bill_number VARCHAR(50) NULL UNIQUE,
                title VARCHAR(255) NOT NULL,
                description TEXT NOT NULL,
                current_stage ENUM(
                    'submitted', 'committee_review', 'plenary_debate',
                    'voting', 'approved', 'rejected', 'withdrawn'
                ) NOT NULL DEFAULT 'submitted',
                project_url VARCHAR(500) NOT NULL DEFAULT '',
                amendment_notes TEXT NULL,
                related_vote_id INT NULL,
                created_by VARCHAR(120) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_bill_project_title (title)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        for column_name, column_definition in (
            ("project_url", "VARCHAR(500) NOT NULL DEFAULT ''"),
            ("amendment_notes", "TEXT NULL"),
            ("related_vote_id", "INT NULL"),
        ):
            cursor.execute(
                "SHOW COLUMNS FROM parliament_bill_projects LIKE %s",
                (column_name,),
            )
            if cursor.fetchone() is None:
                cursor.execute(
                    f"ALTER TABLE parliament_bill_projects ADD COLUMN "
                    f"{column_name} {column_definition}"
                )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_bill_stages (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                bill_id INT NOT NULL,
                stage ENUM(
                    'submitted', 'committee_review', 'plenary_debate',
                    'voting', 'approved', 'rejected', 'withdrawn'
                ) NOT NULL,
                stage_date DATE NOT NULL,
                note TEXT NOT NULL,
                created_by VARCHAR(120) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_bill_stage_project FOREIGN KEY (bill_id)
                    REFERENCES parliament_bill_projects (id) ON DELETE CASCADE,
                INDEX idx_bill_stage_history (bill_id, stage_date, id)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_bill_versions (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                bill_id INT NOT NULL,
                version_label VARCHAR(120) NOT NULL,
                document_url VARCHAR(500) NOT NULL,
                version_date DATE NOT NULL,
                amendment_notes TEXT NULL,
                created_by VARCHAR(120) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_bill_version_project FOREIGN KEY (bill_id)
                    REFERENCES parliament_bill_projects (id) ON DELETE CASCADE,
                INDEX idx_bill_versions_history (bill_id, version_date, id)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        connection.commit()
    finally:
        cursor.close()


def _validate_bill_fields(payload):
    if not isinstance(payload, dict):
        return None
    title = payload.get("title")
    bill_number = payload.get("billNumber", "")
    description = payload.get("description", "")
    project_url = payload.get("projectUrl", "")
    amendment_notes = payload.get("amendmentNotes", "")
    related_vote_id = payload.get("relatedVoteId")
    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title) > 255
        or not isinstance(bill_number, str)
        or len(bill_number) > 50
        or not isinstance(description, str)
        or len(description) > 5000
        or not isinstance(project_url, str)
        or len(project_url) > 500
        or not isinstance(amendment_notes, str)
        or len(amendment_notes) > 5000
        or (
            related_vote_id is not None
            and (type(related_vote_id) is not int or related_vote_id < 1)
        )
    ):
        return None
    if project_url:
        parsed_url = urlparse(project_url)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            return None
    return (
        title.strip(),
        bill_number.strip() or None,
        description.strip(),
        project_url.strip(),
        amendment_notes.strip(),
        related_vote_id,
    )


def _validate_bill_stage(payload):
    if not isinstance(payload, dict):
        return None
    stage = payload.get("stage")
    stage_date = payload.get("stageDate")
    note = payload.get("note", "")
    if (
        not isinstance(stage, str)
        or stage not in _BILL_STAGES
        or not isinstance(stage_date, str)
        or not isinstance(note, str)
        or len(note) > 2000
    ):
        return None
    try:
        parsed_date = date.fromisoformat(stage_date)
    except ValueError:
        return None
    return stage, parsed_date, note.strip()


def _read_bill_projects():
    connection = None
    try:
        connection = _require_database()
        _ensure_bill_tracking_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, bill_number, title, description, current_stage,
                project_url, amendment_notes, related_vote_id,
                created_at, updated_at
            FROM parliament_bill_projects
            ORDER BY updated_at DESC, id DESC
            """
        )
        bills = cursor.fetchall()
        if bills:
            bill_ids = [bill["id"] for bill in bills]
            placeholders = ", ".join(["%s"] * len(bill_ids))
            cursor.execute(
                f"""
                SELECT id, bill_id, stage, stage_date, note
                FROM parliament_bill_stages
                WHERE bill_id IN ({placeholders})
                ORDER BY stage_date, id
                """,
                tuple(bill_ids),
            )
            histories = {}
            for stage in cursor.fetchall():
                histories.setdefault(stage["bill_id"], []).append({
                    "id": stage["id"],
                    "stage": stage["stage"],
                    "stageDate": stage["stage_date"].isoformat(),
                    "note": stage["note"],
                })
            for bill in bills:
                bill["billNumber"] = bill.pop("bill_number") or ""
                bill["currentStage"] = bill.pop("current_stage")
                bill["projectUrl"] = bill.pop("project_url")
                bill["amendmentNotes"] = bill.pop("amendment_notes") or ""
                bill["relatedVoteId"] = bill.pop("related_vote_id")
                bill["createdAt"] = bill.pop("created_at").isoformat()
                bill["updatedAt"] = bill.pop("updated_at").isoformat()
                bill["stages"] = histories.get(bill["id"], [])
            cursor.execute(
                f"""
                SELECT id, bill_id, version_label, document_url, version_date,
                    amendment_notes
                FROM parliament_bill_versions
                WHERE bill_id IN ({placeholders})
                ORDER BY version_date DESC, id DESC
                """,
                tuple(bill_ids),
            )
            versions_by_bill = {}
            for version in cursor.fetchall():
                versions_by_bill.setdefault(version["bill_id"], []).append({
                    "id": version["id"],
                    "label": version["version_label"],
                    "documentUrl": version["document_url"],
                    "date": version["version_date"].isoformat(),
                    "amendmentNotes": version["amendment_notes"] or "",
                })
            for bill in bills:
                bill["versions"] = versions_by_bill.get(bill["id"], [])
        cursor.close()
        return jsonify(bills)
    except Exception:
        current_app.logger.exception("Unable to load parliamentary bill projects")
        return jsonify({"message": "تعذر تحميل مشاريع القوانين."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/bills")
def list_public_bills():
    return _read_bill_projects()


@members_api.get("/bills/manage")
@_authorized_roles("admin", "editor")
def list_bills_for_management():
    return _read_bill_projects()


@members_api.post("/bills")
@_authorized_roles("admin", "editor")
def create_bill():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإضافة مشروع قانون."}), 403
    payload = request.get_json(silent=True)
    fields = _validate_bill_fields(payload)
    stage_fields = _validate_bill_stage(payload)
    if fields is None or stage_fields is None:
        return jsonify({"message": "بيانات مشروع القانون أو مرحلته غير صالحة."}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_bill_tracking_tables(connection)
        authorization = request.headers.get("Authorization", "")
        identity = _serializer().loads(
            authorization.partition(" ")[2], max_age=43200
        )
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO parliament_bill_projects
                (bill_number, title, description, current_stage, project_url,
                    amendment_notes, related_vote_id, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                fields[1],
                fields[0],
                fields[2],
                stage_fields[0],
                fields[3],
                fields[4],
                fields[5],
                identity["username"],
            ),
        )
        bill_id = cursor.lastrowid
        cursor.execute(
            """
            INSERT INTO parliament_bill_stages
                (bill_id, stage, stage_date, note, created_by)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (bill_id, *stage_fields, identity["username"]),
        )
        connection.commit()
        cursor.close()
        try:
            _notify_whatsapp_subscribers(
                connection,
                "bills",
                {
                    "ar": "مشروع قانون جديد",
                    "fr": "Nouveau projet de loi",
                },
                fields[0],
                fields[2] or f"رقم المشروع: {fields[1] or bill_id}",
                f"bills.html#bill-{bill_id}",
            )
        except Exception:
            current_app.logger.exception(
                "Bill %s was saved but notifications failed", bill_id
            )
        return jsonify({"id": bill_id}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to create parliamentary bill project")
        return jsonify({"message": "تعذر إضافة مشروع القانون."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.put("/bills/<int:bill_id>")
@_authorized_roles("admin", "editor")
def update_bill(bill_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بتعديل مشروع القانون."}), 403
    fields = _validate_bill_fields(request.get_json(silent=True))
    if fields is None:
        return jsonify({"message": "بيانات مشروع القانون غير صالحة."}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_bill_tracking_tables(connection)
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE parliament_bill_projects
            SET title = %s, bill_number = %s, description = %s,
                project_url = %s, amendment_notes = %s, related_vote_id = %s
            WHERE id = %s
            """,
            (*fields, bill_id),
        )
        if cursor.rowcount == 0:
            cursor.execute(
                "SELECT id FROM parliament_bill_projects WHERE id = %s",
                (bill_id,),
            )
            if cursor.fetchone() is None:
                cursor.close()
                return jsonify({"message": "مشروع القانون غير موجود."}), 404
        connection.commit()
        cursor.close()
        try:
            _notify_whatsapp_subscribers(
                connection,
                "bills",
                {
                    "ar": "تحديث مشروع قانون",
                    "fr": "Mise à jour d’un projet de loi",
                },
                fields[0],
                fields[2] or "تم تحديث معلومات المشروع أو تعديلاته.",
                f"bills.html#bill-{bill_id}",
            )
        except Exception:
            current_app.logger.exception(
                "Bill %s was updated but notifications failed", bill_id
            )
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to update parliamentary bill project")
        return jsonify({"message": "تعذر تحديث مشروع القانون."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/bills/<int:bill_id>/stages")
@_authorized_roles("admin", "editor")
def add_bill_stage(bill_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإضافة مرحلة."}), 403
    fields = _validate_bill_stage(request.get_json(silent=True))
    if fields is None:
        return jsonify({"message": "بيانات مرحلة مشروع القانون غير صالحة."}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_bill_tracking_tables(connection)
        authorization = request.headers.get("Authorization", "")
        identity = _serializer().loads(
            authorization.partition(" ")[2], max_age=43200
        )
        cursor = connection.cursor()
        cursor.execute(
            "SELECT id FROM parliament_bill_projects WHERE id = %s FOR UPDATE",
            (bill_id,),
        )
        if cursor.fetchone() is None:
            cursor.close()
            return jsonify({"message": "مشروع القانون غير موجود."}), 404
        cursor.execute(
            """
            INSERT INTO parliament_bill_stages
                (bill_id, stage, stage_date, note, created_by)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (bill_id, *fields, identity["username"]),
        )
        cursor.execute(
            "UPDATE parliament_bill_projects SET current_stage = %s WHERE id = %s",
            (fields[0], bill_id),
        )
        connection.commit()
        cursor.close()
        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(
                "SELECT title FROM parliament_bill_projects WHERE id = %s",
                (bill_id,),
            )
            bill = cursor.fetchone()
            cursor.close()
            if bill is not None:
                _notify_whatsapp_subscribers(
                    connection,
                    "bills",
                    {
                        "ar": "تحديث مرحلة مشروع قانون",
                        "fr": "Mise à jour d’un projet de loi",
                    },
                    bill["title"],
                    f"{fields[0]} — {fields[1].isoformat()}",
                    f"bills.html#bill-{bill_id}",
                )
        except Exception:
            current_app.logger.exception(
                "Bill stage %s was saved but notifications failed", bill_id
            )
        return jsonify({"status": "success"}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to add a parliamentary bill stage")
        return jsonify({"message": "تعذر إضافة مرحلة مشروع القانون."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/bills/<int:bill_id>/versions")
@_authorized_roles("admin", "editor")
def add_bill_version(bill_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإضافة نسخة."}), 403
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": "بيانات نسخة مشروع القانون غير صالحة."}), 400
    label = payload.get("label")
    document_url = payload.get("documentUrl")
    version_date = payload.get("date")
    amendment_notes = payload.get("amendmentNotes", "")
    if (
        not isinstance(label, str)
        or not label.strip()
        or len(label) > 120
        or not isinstance(document_url, str)
        or len(document_url) > 500
        or not isinstance(version_date, str)
        or not isinstance(amendment_notes, str)
        or len(amendment_notes) > 5000
    ):
        return jsonify({"message": "بيانات نسخة مشروع القانون غير صالحة."}), 400
    parsed_url = urlparse(document_url)
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        return jsonify({"message": "يجب أن يكون رابط النسخة HTTPS صالحاً."}), 400
    try:
        parsed_date = date.fromisoformat(version_date)
    except ValueError:
        return jsonify({"message": "تاريخ النسخة غير صالح."}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_bill_tracking_tables(connection)
        cursor = connection.cursor()
        cursor.execute(
            "SELECT id FROM parliament_bill_projects WHERE id = %s",
            (bill_id,),
        )
        if cursor.fetchone() is None:
            cursor.close()
            return jsonify({"message": "مشروع القانون غير موجود."}), 404
        cursor.execute(
            """
            INSERT INTO parliament_bill_versions
                (bill_id, version_label, document_url, version_date,
                    amendment_notes, created_by)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                bill_id,
                label.strip(),
                document_url.strip(),
                parsed_date,
                amendment_notes.strip(),
                g.parliament_identity["username"],
            ),
        )
        version_id = cursor.lastrowid
        cursor.execute(
            "UPDATE parliament_bill_projects SET project_url = %s WHERE id = %s",
            (document_url.strip(), bill_id),
        )
        connection.commit()
        cursor.close()
        try:
            _notify_whatsapp_subscribers(
                connection,
                "bills",
                {
                    "ar": "نسخة جديدة من مشروع قانون",
                    "fr": "Nouvelle version d’un projet de loi",
                },
                label.strip(),
                f"{parsed_date.isoformat()} — {amendment_notes.strip()}",
                f"bill-detail.html?id={bill_id}",
            )
        except Exception:
            current_app.logger.exception(
                "Bill version %s was saved but notifications failed", version_id
            )
        return jsonify({"id": version_id}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to add a parliamentary bill version")
        return jsonify({"message": "تعذر إضافة نسخة مشروع القانون."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.delete("/bills/<int:bill_id>")
@_authorized_roles("admin", "editor")
def delete_bill(bill_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بحذف مشروع القانون."}), 403
    connection = None
    try:
        connection = _require_database()
        _ensure_bill_tracking_tables(connection)
        cursor = connection.cursor()
        cursor.execute(
            "DELETE FROM parliament_bill_projects WHERE id = %s",
            (bill_id,),
        )
        if cursor.rowcount == 0:
            cursor.close()
            return jsonify({"message": "مشروع القانون غير موجود."}), 404
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to delete parliamentary bill project")
        return jsonify({"message": "تعذر حذف مشروع القانون."}), 503
    finally:
        if connection is not None:
            connection.close()


_CITIZEN_PROPOSAL_STATUSES = {
    "received",
    "under_review",
    "accepted",
    "rejected",
    "implemented",
}


def _ensure_citizen_proposal_tables(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_citizen_proposals (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                tracking_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
                title VARCHAR(255) NOT NULL,
                description TEXT NOT NULL,
                submitter_name VARCHAR(120) NOT NULL DEFAULT '',
                contact VARCHAR(255) NOT NULL DEFAULT '',
                status ENUM(
                    'received', 'under_review', 'accepted', 'rejected', 'implemented'
                ) NOT NULL DEFAULT 'received',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_citizen_proposals_status (status, updated_at)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_citizen_proposal_updates (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                proposal_id INT NOT NULL,
                status ENUM(
                    'received', 'under_review', 'accepted', 'rejected', 'implemented'
                ) NOT NULL,
                note TEXT NOT NULL,
                created_by VARCHAR(120) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_citizen_proposal_update FOREIGN KEY (proposal_id)
                    REFERENCES parliament_citizen_proposals (id) ON DELETE CASCADE,
                INDEX idx_citizen_proposal_history (proposal_id, created_at, id)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_citizen_proposal_alerts (
                proposal_id INT NOT NULL PRIMARY KEY,
                phone VARCHAR(16) NOT NULL,
                language ENUM('ar', 'fr') NOT NULL DEFAULT 'ar',
                consented_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_citizen_proposal_alert FOREIGN KEY (proposal_id)
                    REFERENCES parliament_citizen_proposals (id) ON DELETE CASCADE
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        connection.commit()
    finally:
        cursor.close()


def _validate_citizen_proposal(payload):
    if not isinstance(payload, dict):
        return None
    title = payload.get("title")
    description = payload.get("description")
    submitter_name = payload.get("submitterName", "")
    contact = payload.get("contact", "")
    whatsapp_consent = payload.get("whatsappConsent", False)
    language = payload.get("language", "ar")
    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title) > 255
        or not isinstance(description, str)
        or not description.strip()
        or len(description) > 5000
        or not isinstance(submitter_name, str)
        or len(submitter_name) > 120
        or not isinstance(contact, str)
        or len(contact) > 255
        or not isinstance(whatsapp_consent, bool)
        or not isinstance(language, str)
        or language not in {"ar", "fr"}
    ):
        return None
    contact = contact.strip()
    if whatsapp_consent and not WHATSAPP_PHONE_PATTERN.fullmatch(contact):
        return None
    return (
        title.strip(),
        description.strip(),
        submitter_name.strip(),
        contact,
        contact if whatsapp_consent else None,
        language,
    )


def _proposal_update_rows(cursor, proposal_ids):
    if not proposal_ids:
        return {}
    placeholders = ", ".join(["%s"] * len(proposal_ids))
    cursor.execute(
        f"""
        SELECT proposal_id, status, note, created_at
        FROM parliament_citizen_proposal_updates
        WHERE proposal_id IN ({placeholders})
        ORDER BY created_at, id
        """,
        tuple(proposal_ids),
    )
    updates = {}
    for row in cursor.fetchall():
        updates.setdefault(row["proposal_id"], []).append({
            "status": row["status"],
            "note": row["note"],
            "createdAt": row["created_at"].isoformat(),
        })
    return updates


@members_api.post("/notification-subscriptions")
def create_whatsapp_notification_subscription():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بالاشتراك."}), 403
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": "بيانات الاشتراك غير صالحة."}), 400
    phone = payload.get("phone")
    language = payload.get("language", "ar")
    receives_sessions = payload.get("sessions", False)
    receives_documents = payload.get("documents", False)
    receives_bills = payload.get("bills", False)
    receives_committees = payload.get("committees", False)
    committee_preferences = payload.get("committeePreferences", [])
    consent = payload.get("consent")
    if (
        not isinstance(phone, str)
        or not WHATSAPP_PHONE_PATTERN.fullmatch(phone)
        or not isinstance(language, str)
        or language not in {"ar", "fr"}
        or not isinstance(receives_sessions, bool)
        or not isinstance(receives_documents, bool)
        or not isinstance(receives_bills, bool)
        or not isinstance(receives_committees, bool)
        or not isinstance(committee_preferences, list)
        or len(committee_preferences) > 30
        or any(
            not isinstance(name, str) or not name.strip() or len(name) > 160
            for name in committee_preferences
        )
        or not (
            receives_sessions
            or receives_documents
            or receives_bills
            or receives_committees
        )
        or (committee_preferences and not receives_committees)
        or consent is not True
    ):
        return jsonify({"message": "أدخل رقماً دولياً صالحاً واختر نوع تنبيه واحداً على الأقل ووافق على الإشعارات."}), 400

    unsubscribe_token = secrets.token_urlsafe(32)
    unsubscribe_hash = hashlib.sha256(unsubscribe_token.encode("ascii")).hexdigest()
    connection = None
    try:
        connection = _require_database()
        _ensure_notification_subscription_table(connection)
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO parliament_notification_subscriptions
                (phone, language, receives_sessions, receives_documents,
                    receives_bills, receives_committees, committee_preferences,
                    unsubscribe_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                language = VALUES(language),
                receives_sessions = VALUES(receives_sessions),
                receives_documents = VALUES(receives_documents),
                receives_bills = VALUES(receives_bills),
                receives_committees = VALUES(receives_committees),
                committee_preferences = VALUES(committee_preferences),
                consented_at = CURRENT_TIMESTAMP,
                unsubscribe_hash = VALUES(unsubscribe_hash),
                is_active = TRUE
            """,
            (
                phone,
                language,
                receives_sessions,
                receives_documents,
                receives_bills,
                receives_committees,
                json.dumps(list(dict.fromkeys(committee_preferences)), ensure_ascii=False),
                unsubscribe_hash,
            ),
        )
        connection.commit()
        cursor.close()
        return jsonify({"unsubscribeToken": unsubscribe_token}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to create WhatsApp notification subscription")
        return jsonify({"message": "تعذر حفظ الاشتراك في الإشعارات."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.delete("/notification-subscriptions")
def delete_whatsapp_notification_subscription():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإلغاء الاشتراك."}), 403
    payload = request.get_json(silent=True)
    token = payload.get("unsubscribeToken") if isinstance(payload, dict) else None
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{40,50}", token):
        return jsonify({"message": "رمز إلغاء الاشتراك غير صالح."}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_notification_subscription_table(connection)
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE parliament_notification_subscriptions
            SET is_active = FALSE
            WHERE unsubscribe_hash = %s AND is_active = TRUE
            """,
            (hashlib.sha256(token.encode("ascii")).hexdigest(),),
        )
        if cursor.rowcount != 1:
            cursor.close()
            return jsonify({"message": "الاشتراك غير موجود أو أُلغي مسبقاً."}), 404
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to cancel WhatsApp notification subscription")
        return jsonify({"message": "تعذر إلغاء الاشتراك."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/citizen-proposals")
def submit_citizen_proposal():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإرسال المقترح."}), 403
    fields = _validate_citizen_proposal(request.get_json(silent=True))
    if fields is None:
        return jsonify({"message": "يرجى إدخال عنوان ووصف صالحين للمقترح."}), 400

    tracking_code = secrets.token_urlsafe(32)
    tracking_hash = hashlib.sha256(tracking_code.encode("ascii")).hexdigest()
    connection = None
    try:
        connection = _require_database()
        _ensure_citizen_proposal_tables(connection)
        cursor = connection.cursor()
        title, description, submitter_name, contact, whatsapp_phone, language = fields
        cursor.execute(
            """
            INSERT INTO parliament_citizen_proposals
                (tracking_hash, title, description, submitter_name, contact)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (tracking_hash, title, description, submitter_name, contact),
        )
        proposal_id = cursor.lastrowid
        if whatsapp_phone:
            cursor.execute(
                """
                INSERT INTO parliament_citizen_proposal_alerts
                    (proposal_id, phone, language)
                VALUES (%s, %s, %s)
                """,
                (proposal_id, whatsapp_phone, language),
            )
        cursor.execute(
            """
            INSERT INTO parliament_citizen_proposal_updates
                (proposal_id, status, note, created_by)
            VALUES (%s, 'received', %s, 'system')
            """,
            (proposal_id, "تم استلام المقترح."),
        )
        connection.commit()
        cursor.close()
        return jsonify({"trackingCode": tracking_code}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to submit citizen proposal")
        return jsonify({"message": "تعذر إرسال المقترح حالياً."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/citizen-proposals/<string:tracking_code>")
def get_citizen_proposal_status(tracking_code):
    if not re.fullmatch(r"[A-Za-z0-9_-]{40,50}", tracking_code):
        return jsonify({"message": "رقم المتابعة غير صالح."}), 400
    tracking_hash = hashlib.sha256(tracking_code.encode("ascii")).hexdigest()
    connection = None
    try:
        connection = _require_database()
        _ensure_citizen_proposal_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, title, description, status, created_at, updated_at
            FROM parliament_citizen_proposals
            WHERE tracking_hash = %s
            """,
            (tracking_hash,),
        )
        proposal = cursor.fetchone()
        if proposal is None:
            cursor.close()
            return jsonify({"message": "لم يتم العثور على مقترح بهذا الرقم."}), 404
        cursor.execute(
            """
            SELECT status, note, created_at
            FROM parliament_citizen_proposal_updates
            WHERE proposal_id = %s
            ORDER BY created_at, id
            """,
            (proposal["id"],),
        )
        proposal["updates"] = [
            {
                "status": update["status"],
                "note": update["note"],
                "createdAt": update["created_at"].isoformat(),
            }
            for update in cursor.fetchall()
        ]
        result = {
            "title": proposal["title"],
            "description": proposal["description"],
            "status": proposal["status"],
            "createdAt": proposal["created_at"].isoformat(),
            "updatedAt": proposal["updated_at"].isoformat(),
            "updates": proposal["updates"],
        }
        cursor.execute(
            """
            SELECT 1 FROM parliament_citizen_proposal_alerts
            WHERE proposal_id = %s
            """,
            (proposal["id"],),
        )
        result["whatsappNotifications"] = cursor.fetchone() is not None
        cursor.close()
        return jsonify(result)
    except Exception:
        current_app.logger.exception("Unable to load citizen proposal status")
        return jsonify({"message": "تعذر تحميل حالة المقترح."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.delete("/citizen-proposals/<string:tracking_code>/notifications")
def unsubscribe_citizen_proposal_whatsapp(tracking_code):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإلغاء الإشعارات."}), 403
    if not re.fullmatch(r"[A-Za-z0-9_-]{40,50}", tracking_code):
        return jsonify({"message": "رقم المتابعة غير صالح."}), 400
    tracking_hash = hashlib.sha256(tracking_code.encode("ascii")).hexdigest()
    connection = None
    try:
        connection = _require_database()
        _ensure_citizen_proposal_tables(connection)
        cursor = connection.cursor()
        cursor.execute(
            "SELECT id FROM parliament_citizen_proposals WHERE tracking_hash = %s",
            (tracking_hash,),
        )
        proposal = cursor.fetchone()
        if proposal is None:
            cursor.close()
            return jsonify({"message": "لم يتم العثور على مقترح بهذا الرقم."}), 404
        cursor.execute(
            "DELETE FROM parliament_citizen_proposal_alerts WHERE proposal_id = %s",
            (proposal[0],),
        )
        if cursor.rowcount != 1:
            cursor.close()
            return jsonify({"message": "لا يوجد اشتراك واتساب لهذا المقترح."}), 404
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to cancel citizen proposal WhatsApp alerts")
        return jsonify({"message": "تعذر إلغاء إشعارات المقترح."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/citizen-proposals/manage")
@_authorized_roles("admin", "editor")
def list_citizen_proposals_for_management():
    connection = None
    try:
        connection = _require_database()
        _ensure_citizen_proposal_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, title, description, submitter_name, contact, status,
                created_at, updated_at
            FROM parliament_citizen_proposals
            ORDER BY updated_at DESC, id DESC
            """
        )
        proposals = cursor.fetchall()
        updates = _proposal_update_rows(cursor, [proposal["id"] for proposal in proposals])
        for proposal in proposals:
            proposal["submitterName"] = proposal.pop("submitter_name")
            proposal["createdAt"] = proposal.pop("created_at").isoformat()
            proposal["updatedAt"] = proposal.pop("updated_at").isoformat()
            proposal["updates"] = updates.get(proposal["id"], [])
        cursor.close()
        return jsonify(proposals)
    except Exception:
        current_app.logger.exception("Unable to load citizen proposals for management")
        return jsonify({"message": "تعذر تحميل مقترحات المواطنين."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.put("/citizen-proposals/<int:proposal_id>")
@_authorized_roles("admin", "editor")
def update_citizen_proposal_status(proposal_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بتحديث المقترح."}), 403
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": "بيانات التحديث غير صالحة."}), 400
    status = payload.get("status")
    note = payload.get("note", "")
    if (
        not isinstance(status, str)
        or status not in _CITIZEN_PROPOSAL_STATUSES
        or not isinstance(note, str)
        or len(note) > 2000
    ):
        return jsonify({"message": "حالة المقترح أو الملاحظة غير صالحة."}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_citizen_proposal_tables(connection)
        authorization = request.headers.get("Authorization", "")
        identity = _serializer().loads(
            authorization.partition(" ")[2], max_age=43200
        )
        cursor = connection.cursor()
        cursor.execute(
            "SELECT id FROM parliament_citizen_proposals WHERE id = %s FOR UPDATE",
            (proposal_id,),
        )
        if cursor.fetchone() is None:
            cursor.close()
            return jsonify({"message": "المقترح غير موجود."}), 404
        cursor.execute(
            """
            SELECT p.title, a.phone, a.language
            FROM parliament_citizen_proposals AS p
            LEFT JOIN parliament_citizen_proposal_alerts AS a ON a.proposal_id = p.id
            WHERE p.id = %s
            """,
            (proposal_id,),
        )
        proposal_alert = cursor.fetchone()
        cursor.execute(
            "UPDATE parliament_citizen_proposals SET status = %s WHERE id = %s",
            (status, proposal_id),
        )
        cursor.execute(
            """
            INSERT INTO parliament_citizen_proposal_updates
                (proposal_id, status, note, created_by)
            VALUES (%s, %s, %s, %s)
            """,
            (proposal_id, status, note.strip(), identity["username"]),
        )
        connection.commit()
        cursor.close()
        if proposal_alert and proposal_alert[1]:
            language = proposal_alert[2]
            translated_status = {
                "ar": {
                    "received": "تم الاستلام",
                    "under_review": "قيد الدراسة",
                    "accepted": "مقبول",
                    "rejected": "غير مقبول",
                    "implemented": "تم التنفيذ",
                },
                "fr": {
                    "received": "Reçue",
                    "under_review": "En cours d’examen",
                    "accepted": "Acceptée",
                    "rejected": "Rejetée",
                    "implemented": "Mise en œuvre",
                },
            }[language][status]
            public_url = os.getenv("SITE_PUBLIC_URL", "").strip().rstrip("/")
            link = f"{public_url}/citizen-proposals.html" if public_url else ""
            _send_whatsapp_template(
                proposal_alert[1],
                language,
                "Mise à jour de votre proposition"
                if language == "fr"
                else "تحديث حالة مقترحك",
                proposal_alert[0],
                f"{translated_status}: {note.strip()}" if note.strip() else translated_status,
                link,
                f"citizen-proposal-{proposal_id}",
            )
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to update citizen proposal status")
        return jsonify({"message": "تعذر تحديث حالة المقترح."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/votes")
def list_public_votes():
    return _read_votes(include_drafts=False)


@members_api.get("/votes/results")
def list_final_vote_results():
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT v.id, v.title, v.description, v.start_date, v.end_date,
                COALESCE(p.title, v.title) AS project_title,
                COALESCE(p.project_number, '') AS project_number,
                COALESCE(b.total_votes, 0) AS total_votes,
                COALESCE(b.yes_votes, 0) AS yes_votes,
                COALESCE(b.no_votes, 0) AS no_votes,
                COALESCE(b.abstain_votes, 0) AS abstain_votes
            FROM parliament_votes AS v
            LEFT JOIN parliament_projects AS p ON p.id = v.project_id
            LEFT JOIN (
                SELECT vote_id, COUNT(*) AS total_votes,
                    SUM(CASE WHEN choice = 'yes' THEN 1 ELSE 0 END) AS yes_votes,
                    SUM(CASE WHEN choice = 'no' THEN 1 ELSE 0 END) AS no_votes,
                    SUM(CASE WHEN choice = 'abstain' THEN 1 ELSE 0 END) AS abstain_votes
                FROM parliament_ballots
                GROUP BY vote_id
            ) AS b ON b.vote_id = v.id
            WHERE v.status = 'closed'
            ORDER BY v.end_date DESC, v.id DESC
            """
        )
        results = [
            {
                "id": row["id"],
                "projectTitle": row["project_title"],
                "projectNumber": row["project_number"],
                "title": row["title"],
                "description": row["description"],
                "startDate": row["start_date"].isoformat(),
                "endDate": row["end_date"].isoformat(),
                "results": {
                    "yes": int(row["yes_votes"]),
                    "no": int(row["no_votes"]),
                    "abstain": int(row["abstain_votes"]),
                },
                "totalVotes": int(row["total_votes"]),
            }
            for row in cursor.fetchall()
        ]
        cursor.close()
        return jsonify(results)
    except Exception:
        current_app.logger.exception("Unable to load final parliamentary vote results")
        return jsonify({"message": "تعذر تحميل النتائج النهائية للتصويت."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/votes/manage")
@_authorized_roles("admin", "editor")
def list_votes_for_management():
    return _read_votes(include_drafts=True)


@members_api.post("/votes")
@_authorized_roles("admin", "editor")
def create_vote():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإنشاء جلسة."}), 403
    fields = _validate_vote_payload(request.get_json(silent=True))
    if fields is None:
        return jsonify({"message": "بيانات جلسة التصويت غير صالحة."}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        authorization = request.headers.get("Authorization", "")
        identity = _serializer().loads(
            authorization.partition(" ")[2], max_age=43200
        )
        project_id = _get_or_create_project(cursor, fields, identity["username"])
        connection.commit()
        table_name = _project_data_table_name(project_id)
        if not _project_data_table_exists(cursor, table_name):
            _create_project_data_table(cursor, table_name)
            connection.commit()
        cursor.execute(
            "SELECT id FROM parliament_projects WHERE id = %s FOR UPDATE",
            (project_id,),
        )
        cursor.fetchone()
        _sync_project_data_table(connection, project_id)
        connection.commit()
        cursor.execute(
            "SELECT id FROM parliament_projects WHERE id = %s FOR UPDATE",
            (project_id,),
        )
        cursor.fetchone()
        cursor.execute(
            """
            INSERT INTO parliament_votes
                (project_id, title, description, start_date, end_date, status, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (project_id, *fields[3:], identity["username"]),
        )
        _sync_project_data_table(connection, project_id)
        connection.commit()
        vote_id = cursor.lastrowid
        cursor.close()
        return jsonify({"id": vote_id}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to create parliamentary vote")
        return jsonify({"message": "تعذر إنشاء جلسة التصويت."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.put("/votes/<int:vote_id>")
@_authorized_roles("admin", "editor")
def update_vote(vote_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بتعديل الجلسة."}), 403
    fields = _validate_vote_payload(request.get_json(silent=True))
    if fields is None:
        return jsonify({"message": "بيانات جلسة التصويت غير صالحة."}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT project_id FROM parliament_votes WHERE id = %s",
            (vote_id,),
        )
        existing_vote = cursor.fetchone()
        if existing_vote is None:
            return jsonify({"message": "جلسة التصويت غير موجودة."}), 404
        old_project_id = existing_vote["project_id"]
        authorization = request.headers.get("Authorization", "")
        identity = _serializer().loads(
            authorization.partition(" ")[2], max_age=43200
        )
        project_id = _get_or_create_project(cursor, fields, identity["username"])
        connection.commit()
        for related_project_id in {old_project_id, project_id}:
            if related_project_id is None:
                continue
            table_name = _project_data_table_name(related_project_id)
            if not _project_data_table_exists(cursor, table_name):
                _create_project_data_table(cursor, table_name)
                connection.commit()
        for related_project_id in sorted(
            project_id
            for project_id in {old_project_id, project_id}
            if project_id is not None
        ):
            cursor.execute(
                "SELECT id FROM parliament_projects WHERE id = %s FOR UPDATE",
                (related_project_id,),
            )
            cursor.fetchone()
        if old_project_id is not None:
            _sync_project_data_table(connection, old_project_id)
        _sync_project_data_table(connection, project_id)
        connection.commit()
        for related_project_id in sorted(
            project_id
            for project_id in {old_project_id, project_id}
            if project_id is not None
        ):
            cursor.execute(
                "SELECT id FROM parliament_projects WHERE id = %s FOR UPDATE",
                (related_project_id,),
            )
            cursor.fetchone()
        cursor.execute(
            """
            UPDATE parliament_votes
            SET project_id = %s, title = %s, description = %s,
                start_date = %s, end_date = %s, status = %s
            WHERE id = %s
            """,
            (project_id, *fields[3:], vote_id),
        )
        if cursor.rowcount == 0:
            cursor.execute("SELECT id FROM parliament_votes WHERE id = %s", (vote_id,))
            if cursor.fetchone() is None:
                cursor.close()
                return jsonify({"message": "جلسة التصويت غير موجودة."}), 404
        if old_project_id is not None:
            _sync_project_data_table(connection, old_project_id)
        _sync_project_data_table(connection, project_id)
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to update parliamentary vote")
        return jsonify({"message": "تعذر تحديث جلسة التصويت."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.delete("/votes/<int:vote_id>")
@_authorized_roles("admin", "editor")
def delete_vote(vote_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بحذف الجلسة."}), 403
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        _ensure_project_data_tables(connection)
        cursor = connection.cursor()
        cursor.execute(
            "SELECT project_id FROM parliament_votes WHERE id = %s",
            (vote_id,),
        )
        vote = cursor.fetchone()
        if vote is None:
            cursor.close()
            return jsonify({"message": "جلسة التصويت غير موجودة."}), 404
        if vote[0] is not None:
            cursor.execute(
                "SELECT id FROM parliament_projects WHERE id = %s FOR UPDATE",
                (vote[0],),
            )
            cursor.fetchone()
        cursor.execute(
            "SELECT COUNT(*) FROM parliament_ballots WHERE vote_id = %s",
            (vote_id,),
        )
        if cursor.fetchone()[0]:
            cursor.close()
            return jsonify({
                "message": "لا يمكن حذف جلسة سُجلت فيها أصوات؛ أغلقها للاحتفاظ بسجلها."
            }), 409
        cursor.execute("DELETE FROM parliament_votes WHERE id = %s", (vote_id,))
        deleted = cursor.rowcount
        if vote[0] is not None:
            _sync_project_data_table(connection, vote[0])
        connection.commit()
        cursor.close()
        if not deleted:
            return jsonify({"message": "جلسة التصويت غير موجودة."}), 404
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to delete parliamentary vote")
        return jsonify({"message": "تعذر حذف جلسة التصويت."}), 503
    finally:
        if connection is not None:
            connection.close()


def _ensure_contact_messages_table(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_contact_messages (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(120) NOT NULL,
                email VARCHAR(254) NOT NULL,
                type ENUM('suggestion', 'complaint', 'inquiry', 'other') NOT NULL,
                subject VARCHAR(160) NOT NULL,
                message TEXT NOT NULL,
                status ENUM('pending', 'processing', 'replied') NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_contact_messages_type (type),
                INDEX idx_contact_messages_created_at (created_at)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        connection.commit()
    finally:
        cursor.close()


def _validate_contact_message(payload):
    if not isinstance(payload, dict):
        return None

    fields = ("name", "email", "type", "subject", "message")
    if any(not isinstance(payload.get(field), str) for field in fields):
        return None

    name = payload["name"].strip()
    email = payload["email"].strip()
    message_type = payload["type"].strip()
    subject = payload["subject"].strip()
    message = payload["message"].strip()
    if (
        not name
        or len(name) > 120
        or len(email) > 254
        or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        or message_type not in {"suggestion", "complaint", "inquiry", "other"}
        or not subject
        or len(subject) > 160
        or not message
        or len(message) > 3000
    ):
        return None

    return {
        "name": name,
        "email": email,
        "type": message_type,
        "subject": subject,
        "message": message,
    }


@members_api.post("/messages")
def submit_contact_message():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإرسال الرسائل."}), 403
    fields = _validate_contact_message(request.get_json(silent=True))
    if fields is None:
        return jsonify({"message": "بيانات الرسالة غير صالحة."}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_contact_messages_table(connection)
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO parliament_contact_messages
                (name, email, type, subject, message)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                fields["name"],
                fields["email"],
                fields["type"],
                fields["subject"],
                fields["message"],
            ),
        )
        message_id = cursor.lastrowid
        connection.commit()
        cursor.close()
        return jsonify({"id": message_id, "status": "pending"}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to save a contact message")
        return jsonify({"message": "تعذر حفظ الرسالة. يرجى المحاولة لاحقاً."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/messages/manage")
@_authorized_roles("admin")
def list_contact_messages():
    connection = None
    try:
        connection = _require_database()
        _ensure_contact_messages_table(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, name, email, type, subject, message, status,
                DATE_FORMAT(created_at, '%Y-%m-%d') AS date
            FROM parliament_contact_messages
            ORDER BY created_at DESC, id DESC
            """
        )
        messages = cursor.fetchall()
        cursor.close()
        return jsonify(messages)
    except Exception:
        current_app.logger.exception("Unable to load contact messages")
        return jsonify({"message": "تعذر تحميل الرسائل الواردة."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.put("/messages/<int:message_id>")
@_authorized_roles("admin")
def update_contact_message(message_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بتحديث الرسائل."}), 403
    payload = request.get_json(silent=True)
    status = payload.get("status") if isinstance(payload, dict) else None
    if not isinstance(status, str) or status not in {"pending", "processing", "replied"}:
        return jsonify({"message": "حالة الرسالة غير صالحة."}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_contact_messages_table(connection)
        cursor = connection.cursor()
        cursor.execute(
            "SELECT id FROM parliament_contact_messages WHERE id = %s",
            (message_id,),
        )
        if cursor.fetchone() is None:
            return jsonify({"message": "الرسالة غير موجودة."}), 404
        cursor.execute(
            "UPDATE parliament_contact_messages SET status = %s WHERE id = %s",
            (status, message_id),
        )
        connection.commit()
        cursor.close()
        return jsonify({"status": status})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to update a contact message")
        return jsonify({"message": "تعذر تحديث حالة الرسالة."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.delete("/messages/<int:message_id>")
@_authorized_roles("admin")
def delete_contact_message(message_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بحذف الرسائل."}), 403

    connection = None
    try:
        connection = _require_database()
        _ensure_contact_messages_table(connection)
        cursor = connection.cursor()
        cursor.execute(
            "DELETE FROM parliament_contact_messages WHERE id = %s",
            (message_id,),
        )
        if cursor.rowcount != 1:
            connection.commit()
            return jsonify({"message": "الرسالة غير موجودة."}), 404
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to delete a contact message")
        return jsonify({"message": "تعذر حذف الرسالة."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/members")
def list_members():
    connection = None
    try:
        connection = _require_database()
        _ensure_member_committees_table(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT * FROM parliament_members ORDER BY id")
        members = [_member_from_row(row) for row in cursor.fetchall()]
        cursor.close()
        committees = _read_member_committees(
            connection, [member["id"] for member in members]
        )
        for member in members:
            member["committees"] = committees[member["id"]]
        return jsonify(members)
    except Exception:
        current_app.logger.exception("Unable to load parliament members")
        return jsonify({"message": "تعذر تحميل بيانات الأعضاء من قاعدة البيانات."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/member-seat-capacities")
@_authorized_roles("admin", "editor")
def list_member_seat_capacities():
    connection = None
    try:
        connection = _require_database()
        cursor = connection.cursor()
        capacities = _member_seat_capacities(cursor)
        cursor.close()
        return jsonify(capacities)
    except Exception:
        current_app.logger.exception("Unable to load parliamentary seat capacities")
        return jsonify({"message": "تعذر تحميل المقاعد المتاحة."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/members/<int:member_id>/activity")
def get_member_voting_activity(member_id):
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT id FROM parliament_members WHERE id = %s", (member_id,))
        if cursor.fetchone() is None:
            cursor.close()
            return jsonify({"message": "العضو غير موجود."}), 404
        cursor.execute(
            """
            SELECT COUNT(DISTINCT v.id) AS total_closed_votes,
                COUNT(DISTINCT b.vote_id) AS votes_participated
            FROM parliament_votes AS v
            LEFT JOIN parliament_ballots AS b
                ON b.vote_id = v.id AND b.member_id = %s
            WHERE v.status = 'closed'
            """,
            (member_id,),
        )
        activity = cursor.fetchone()
        cursor.close()
        total = int(activity["total_closed_votes"])
        participated = int(activity["votes_participated"])
        return jsonify({
            "totalClosedVotes": total,
            "votesParticipated": participated,
            "participationRate": round(participated * 100 / total) if total else 0,
        })
    except Exception:
        current_app.logger.exception("Unable to load member voting activity")
        return jsonify({"message": "تعذر تحميل مشاركة العضو في التصويت."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/members/import")
@_authorized_roles("admin", "editor")
def import_members():
    payload = request.get_json(silent=True)
    if not isinstance(payload, list) or not payload or len(payload) > MAX_MEMBERS:
        return jsonify({"message": "قائمة الأعضاء غير صالحة أو تجاوزت الحد المسموح."}), 400
    members = [_validate_member(member) for member in payload]
    if any(member is None for member in members):
        return jsonify({"message": "تحتوي القائمة على بيانات عضو غير صالحة."}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_member_committees_table(connection)
        cursor = connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM parliament_members")
        if cursor.fetchone()[0]:
            return jsonify({"message": "قاعدة البيانات تحتوي على أعضاء بالفعل."}), 409
        for source, member in zip(payload, members):
            member_id = source.get("id")
            if not isinstance(member_id, int) or member_id < 1:
                member_id = None
            columns = "name, position, district, image, bio, social"
            values = (
                member["name"],
                member["position"],
                member["district"],
                member["image"],
                member["bio"],
                json.dumps(member["social"], ensure_ascii=False),
            )
            if member_id is None:
                cursor.execute(
                    f"INSERT INTO parliament_members ({columns}) VALUES (%s, %s, %s, %s, %s, %s)",
                    values,
                )
                member_id = cursor.lastrowid
            else:
                cursor.execute(
                    f"INSERT INTO parliament_members (id, {columns}) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (member_id, *values),
                )
            _save_member_committees(cursor, member_id, member["committees"])
        connection.commit()
        return jsonify({"status": "success", "count": len(members)}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to import parliament members")
        return jsonify({"message": "تعذر استيراد بيانات الأعضاء."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/members")
@_authorized_roles("admin", "editor")
def create_member():
    member = _validate_member(request.get_json(silent=True))
    if member is None:
        return jsonify({"message": "بيانات العضو غير صالحة."}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_member_committees_table(connection)
        cursor = connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM parliament_members")
        if cursor.fetchone()[0] >= MAX_MEMBERS:
            return jsonify({"message": "تم الوصول إلى الحد الأقصى لعدد الأعضاء (187)."}), 409
        cursor.execute(
            """
            INSERT INTO parliament_members (name, position, district, image, bio, social)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                member["name"],
                member["position"],
                member["district"],
                member["image"],
                member["bio"],
                json.dumps(member["social"], ensure_ascii=False),
            ),
        )
        member_id = cursor.lastrowid
        _save_member_committees(cursor, member_id, member["committees"])
        connection.commit()
        cursor.close()
        member["id"] = member_id
        return jsonify(member), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to create parliament member")
        return jsonify({"message": "تعذر حفظ العضو في قاعدة البيانات."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.put("/members/<int:member_id>")
@_authorized_roles("admin", "editor")
def update_member(member_id):
    member = _validate_member(request.get_json(silent=True))
    if member is None:
        return jsonify({"message": "بيانات العضو غير صالحة."}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_member_committees_table(connection)
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE parliament_members
            SET name = %s, position = %s, district = %s, image = %s, bio = %s, social = %s
            WHERE id = %s
            """,
            (
                member["name"],
                member["position"],
                member["district"],
                member["image"],
                member["bio"],
                json.dumps(member["social"], ensure_ascii=False),
                member_id,
            ),
        )
        if cursor.rowcount == 0:
            cursor.execute("SELECT id FROM parliament_members WHERE id = %s", (member_id,))
            if cursor.fetchone() is None:
                return jsonify({"message": "العضو غير موجود."}), 404
        _save_member_committees(cursor, member_id, member["committees"])
        connection.commit()
        cursor.close()
        member["id"] = member_id
        return jsonify(member)
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to update parliament member")
        return jsonify({"message": "تعذر تحديث بيانات العضو."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.delete("/members/<int:member_id>")
@_authorized_roles("admin", "editor")
def delete_member(member_id):
    connection = None
    try:
        connection = _require_database()
        cursor = connection.cursor()
        cursor.execute("DELETE FROM parliament_members WHERE id = %s", (member_id,))
        if cursor.rowcount == 0:
            return jsonify({"message": "العضو غير موجود."}), 404
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to delete parliament member")
        return jsonify({"message": "تعذر حذف العضو من قاعدة البيانات."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/member-images")
@_authorized_roles("admin", "editor")
def upload_member_image():
    uploaded_file = request.files.get("image")
    if uploaded_file is None:
        return jsonify({"message": "اختر صورة للرفع."}), 400
    image_bytes = uploaded_file.read(MAX_IMAGE_SIZE + 1)
    if not image_bytes or len(image_bytes) > MAX_IMAGE_SIZE:
        return jsonify({"message": "يجب ألا يتجاوز حجم الصورة 5 ميغابايت."}), 400

    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            image_format = image.format
            if image.width * image.height > 30_000_000:
                return jsonify({"message": "أبعاد الصورة أكبر من الحد المسموح."}), 400
            image.verify()
        extension = ALLOWED_IMAGE_FORMATS.get(image_format)
        if extension is None:
            return jsonify({"message": "صيغة الصورة المدعومة: JPEG أو PNG أو WEBP."}), 400
    except (UnidentifiedImageError, OSError):
        return jsonify({"message": "الملف المرفوع ليس صورة صالحة."}), 400

    os.makedirs(MEMBER_IMAGE_DIR, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.{extension}"
    with open(os.path.join(MEMBER_IMAGE_DIR, filename), "wb") as image_file:
        image_file.write(image_bytes)
    return jsonify({"image": f"/member-images/{filename}"}), 201


@members_api.get("/member-images/<path:filename>")
def get_member_image(filename):
    return send_from_directory(MEMBER_IMAGE_DIR, filename)
