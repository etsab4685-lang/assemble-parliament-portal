import cv2
import face_recognition
import numpy as np
from flask import Flask, Response, request, jsonify, send_from_directory
from flask_cors import CORS
from cryptography.fernet import Fernet, InvalidToken
import base64
import binascii
import hashlib
import hmac
import json
import logging
import os
import re
import threading
import time
import uuid
from dotenv import dotenv_values
from mysql.connector.errors import IntegrityError
from db_config import get_connection
from parliament_auth import auth_api
from parliament_members import (
    MemberSeatLimitError,
    _allowed_origins,
    _append_audit_event,
    _authorized_roles,
    _check_member_seat_capacity,
    _create_auth_session,
    _ensure_project_data_tables,
    _ensure_voting_tables,
    _origin_allowed,
    _require_database,
    _request_identity,
    _revoke_auth_sessions,
    _serializer,
    SessionValidationUnavailable,
    _sync_project_data_table,
    members_api,
)
import parliament_documents

for _setting, _value in dotenv_values().items():
    if _value is not None:
        os.environ.setdefault(_setting, _value)

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
if APP_ENV not in {"development", "test", "production"}:
    raise RuntimeError("APP_ENV must be development, test, or production")
if APP_ENV == "production":
    secret = os.getenv("APP_SECRET_KEY", "")
    if not secret or secret.startswith("replace_with_"):
        raise RuntimeError("APP_SECRET_KEY must be configured before production startup")
    origins = _allowed_origins()
    if not origins or any(
        origin.startswith("http://")
        or "localhost" in origin
        or "127.0.0.1" in origin
        for origin in origins
    ):
        raise RuntimeError("Production CORS origins must use public HTTPS origins")


class JsonLogFormatter(logging.Formatter):
    def format(self, record):
        entry = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


app = Flask(__name__)
for _handler in app.logger.handlers:
    _handler.setFormatter(JsonLogFormatter())
CORS(app, origins=_allowed_origins())
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
app.register_blueprint(members_api)
app.register_blueprint(auth_api)


@app.errorhandler(SessionValidationUnavailable)
def session_validation_unavailable(_error):
    return jsonify({"message": "تعذر التحقق من الجلسة حالياً."}), 503


FACE_ENROLLMENT_RETENTION_DAYS = 30
FACE_RETENTION_CHECK_INTERVAL_SECONDS = 24 * 60 * 60
FACE_RETENTION_RETRY_INTERVAL_SECONDS = 15 * 60
_face_retention_thread_started = False
_face_retention_lock = threading.Lock()

# --- قسم التشفير ---
# توليد مفتاح تشفير (يجب حفظه في مكان آمن وعدم ضياعه)
DATA_DIR = os.path.abspath(
    os.getenv("PARLIAMENT_DATA_DIR", os.path.dirname(os.path.abspath(__file__)))
)
os.makedirs(DATA_DIR, exist_ok=True)

KEY_FILE = os.path.join(DATA_DIR, "secret.key")
if not os.path.exists(KEY_FILE):
    key = Fernet.generate_key()
    with open(KEY_FILE, "wb") as kf:
        kf.write(key)
else:
    with open(KEY_FILE, "rb") as kf:
        key = kf.read()
os.chmod(KEY_FILE, 0o600)

cipher_suite = Fernet(key) # مفتاح التشفير
PRIMITIVE_DIR = os.path.join(DATA_DIR, "primitive_faces")
PENDING_DIR = os.path.join(DATA_DIR, "pending_requests")
APPROVED_PROFILE_DIR = os.path.join(DATA_DIR, "approved_profiles")
LOG_FILE = os.path.join(DATA_DIR, "admin_actions.log")

def log_admin_action(action, details):
    """Append an administrative action to the database audit chain."""
    try:
        identity = _request_identity()
        if identity is None:
            raise RuntimeError("An authenticated administrator is required for audit logging")
        _append_audit_event(
            action[:120],
            identity["username"],
            identity["role"],
        )
    except Exception:
        app.logger.exception("Unable to record administrative action in audit chain")

if not os.path.exists(PENDING_DIR):
    os.makedirs(PENDING_DIR)
os.makedirs(APPROVED_PROFILE_DIR, exist_ok=True)
primitive_encodings = []


def _purge_expired_face_requests():
    connection = _require_database()
    cursor = None
    try:
        _ensure_voting_tables(connection)
        cursor = connection.cursor()
        cursor.execute(
            """
            DELETE FROM parliament_face_enrollment_requests
            WHERE created_at < DATE_SUB(NOW(), INTERVAL %s DAY)
            """,
            (FACE_ENROLLMENT_RETENTION_DAYS,),
        )
        expired_count = cursor.rowcount
        connection.commit()
        if expired_count:
            app.logger.info("Deleted %s expired face enrollment requests", expired_count)
    except Exception:
        connection.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def _face_retention_worker():
    while True:
        try:
            _purge_expired_face_requests()
            time.sleep(FACE_RETENTION_CHECK_INTERVAL_SECONDS)
        except Exception:
            app.logger.exception("Scheduled face enrollment retention cleanup failed")
            time.sleep(FACE_RETENTION_RETRY_INTERVAL_SECONDS)


def _existing_ballot_response(cursor, vote_id, member_id, choice):
    cursor.execute(
        """
        SELECT choice, cast_at FROM parliament_ballots
        WHERE vote_id = %s AND member_id = %s
        """,
        (vote_id, member_id),
    )
    previous_ballot = cursor.fetchone()
    if previous_ballot and previous_ballot["choice"] == choice:
        cast_at = previous_ballot["cast_at"]
        return jsonify({
            "status": "success",
            "alreadyRecorded": True,
            "castAt": cast_at.isoformat() if hasattr(cast_at, "isoformat") else str(cast_at),
            "message": "تم تسجيل صوتك مسبقاً.",
        }), 200
    return None


@app.before_request
def _start_face_retention_worker():
    global _face_retention_thread_started
    if app.testing or _face_retention_thread_started:
        return
    with _face_retention_lock:
        if _face_retention_thread_started:
            return
        worker = threading.Thread(
            target=_face_retention_worker,
            name="face-enrollment-retention",
            daemon=True,
        )
        worker.start()
        _face_retention_thread_started = True


@app.get("/health")
def health_check():
    connection = None
    try:
        connection = get_connection()
        return jsonify({"status": "ok", "database": "ok"})
    except Exception:
        app.logger.exception("Face verification service health check failed")
        return jsonify({
            "status": "unavailable",
            "database": "unavailable",
            "message": "خادم التحقق أو قاعدة البيانات غير متاحين.",
        }), 503
    finally:
        if connection is not None:
            connection.close()


PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
PUBLIC_FILE_EXTENSIONS = {
    ".css", ".html", ".ico", ".jpeg", ".jpg", ".js", ".json",
    ".pdf", ".png", ".svg", ".webp",
}


@app.get("/")
def serve_index():
    return send_from_directory(PROJECT_ROOT, "index.html")


@app.get("/account-images/<path:filename>")
def serve_account_image(filename):
    data_dir = os.path.abspath(
        os.getenv("PARLIAMENT_DATA_DIR", os.path.dirname(os.path.abspath(__file__)))
    )
    return send_from_directory(os.path.join(data_dir, "account-images"), filename)


@app.get("/<path:filename>")
def serve_public_file(filename):
    if filename.startswith("."):
        return jsonify({"message": "غير موجود."}), 404

    extension = os.path.splitext(filename)[1].lower()
    file_path = os.path.abspath(os.path.join(PROJECT_ROOT, filename))
    if (
        extension not in PUBLIC_FILE_EXTENSIONS
        or os.path.commonpath((PROJECT_ROOT, file_path)) != PROJECT_ROOT
        or not os.path.isfile(file_path)
    ):
        return jsonify({"message": "غير موجود."}), 404

    return send_from_directory(PROJECT_ROOT, filename)


def validate_profile(profile):
    if not isinstance(profile, dict):
        return None

    field_limits = {
        "full_name": 120,
        "position": 120,
        "district": 120,
        "bio": 1000,
        "facebook": 300,
        "x": 300,
        "email": 254,
    }
    clean_profile = {}
    for field, max_length in field_limits.items():
        value = profile.get(field, "")
        if not isinstance(value, str) or len(value) > max_length:
            return None
        clean_profile[field] = value.strip()

    return clean_profile


def load_primitive_faces():
    """Load legacy primitive faces and decrypt files created by the admin route."""
    global primitive_encodings
    primitive_encodings = []
    os.makedirs(PRIMITIVE_DIR, exist_ok=True)

    for filename in os.listdir(PRIMITIVE_DIR):
        path = os.path.join(PRIMITIVE_DIR, filename)
        if filename.lower().endswith(".enc"):
            try:
                with open(path, "rb") as image_file:
                    image_bytes = cipher_suite.decrypt(image_file.read())
            except (OSError, InvalidToken):
                app.logger.exception("Unable to decrypt primitive face image %s", filename)
                continue
            image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
            if image is None:
                app.logger.warning("Skipping unreadable primitive face image %s", filename)
                continue
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        elif filename.lower().endswith((".jpg", ".png", ".jpeg")):
            image = face_recognition.load_image_file(path)
        else:
            continue
        encodings = face_recognition.face_encodings(image)
        if encodings:
            primitive_encodings.append(encodings[0])

    app.logger.info("Loaded %s primitive face encodings", len(primitive_encodings))


def save_user_face_to_db(
    username,
    face_encoding_list,
    image_bytes,
    profile=None,
    pending_vote=None,
    request_id=None,
    allow_create_member=False,
):
    """Encrypt and bind a face descriptor and source image to one member."""
    connection = None
    cursor = None
    try:
        encrypted = cipher_suite.encrypt(
            json.dumps(face_encoding_list).encode()
        ).decode()
        encrypted_image = cipher_suite.encrypt(image_bytes)
        image_hash = hmac.new(key, image_bytes, hashlib.sha256).hexdigest()
        profile = profile or {}
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT id FROM parliament_members WHERE name = %s",
            (username.strip(),),
        )
        matching_members = cursor.fetchall()
        if allow_create_member and len(matching_members) <= 1:
            _check_member_seat_capacity(
                cursor,
                profile.get("district"),
                matching_members[0]["id"] if matching_members else None,
            )
        if not matching_members and allow_create_member:
            profile = profile or {}
            cursor.execute(
                """
                INSERT INTO parliament_members (name, position, district, image, bio, social)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    username.strip(),
                    profile.get("position") or "عضو برلماني",
                    profile.get("district") or "",
                    "/img/assm.jpeg",
                    profile.get("bio") or "",
                    json.dumps({}, ensure_ascii=False),
                ),
            )
            member_id = cursor.lastrowid
            matching_members = [{"id": member_id}]
        if len(matching_members) != 1:
            connection.rollback()
            cursor.close()
            return False
        member_id = matching_members[0]["id"]
        if pending_vote and pending_vote.get("member_id") != member_id:
            connection.rollback()
            cursor.close()
            return False
        cursor.execute(
            """
            INSERT INTO parliament_member_faces (member_id, face_descriptor)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE face_descriptor = VALUES(face_descriptor)
            """,
            (member_id, encrypted),
        )
        cursor.execute(
            """
            INSERT INTO parliament_member_face_images
                (member_id, encrypted_image, image_hash, media_type)
            VALUES (%s, %s, %s, 'image/jpeg')
            ON DUPLICATE KEY UPDATE
                encrypted_image = VALUES(encrypted_image),
                image_hash = VALUES(image_hash),
                media_type = VALUES(media_type)
            """,
            (member_id, encrypted_image, image_hash),
        )
        social = {
            field: profile[field]
            for field in ("facebook", "x")
            if profile.get(field)
        }
        cursor.execute(
            """
            UPDATE parliament_members
            SET position = COALESCE(NULLIF(%s, ''), position),
                district = COALESCE(NULLIF(%s, ''), district),
                bio = COALESCE(NULLIF(%s, ''), bio),
                social = CASE WHEN %s = '{}' THEN social ELSE %s END
            WHERE id = %s
            """,
            (
                profile.get("position", ""),
                profile.get("district", ""),
                profile.get("bio", ""),
                json.dumps(social, ensure_ascii=False),
                json.dumps(social, ensure_ascii=False),
                member_id,
            ),
        )
        if pending_vote:
            vote_id = pending_vote.get("vote_id")
            choice = pending_vote.get("choice")
            if (
                not isinstance(vote_id, int)
                or vote_id < 1
                or not isinstance(choice, str)
                or choice not in {"yes", "no", "abstain"}
            ):
                connection.rollback()
                cursor.close()
                return False
            cursor.execute(
                "SELECT project_id FROM parliament_votes WHERE id = %s",
                (vote_id,),
            )
            vote = cursor.fetchone()
            if vote is None or vote["project_id"] is None:
                connection.rollback()
                cursor.close()
                return False
            cursor.execute(
                "SELECT id FROM parliament_projects WHERE id = %s FOR UPDATE",
                (vote["project_id"],),
            )
            if cursor.fetchone() is None:
                connection.rollback()
                cursor.close()
                return False
            cursor.execute(
                """
                SELECT id FROM parliament_votes
                WHERE id = %s AND status = 'active'
                    AND CURRENT_DATE BETWEEN start_date AND end_date
                FOR UPDATE
                """,
                (vote_id,),
            )
            if cursor.fetchone() is None:
                connection.rollback()
                cursor.close()
                return False
            cursor.execute(
                """
                INSERT INTO parliament_ballots (vote_id, member_id, choice)
                VALUES (%s, %s, %s)
                """,
                (vote_id, member_id, choice),
            )
            _sync_project_data_table(connection, vote["project_id"])
        if request_id:
            cursor.execute(
                "DELETE FROM parliament_face_enrollment_requests WHERE request_id = %s",
                (request_id,),
            )
            if cursor.rowcount != 1:
                connection.rollback()
                cursor.close()
                return False
        connection.commit()
        cursor.close()
        cursor = None
        return True
    except MemberSeatLimitError:
        if connection is not None:
            connection.rollback()
        if cursor is not None:
            cursor.close()
        raise
    except Exception:
        if connection is not None:
            connection.rollback()
        app.logger.exception("Unable to register face for member %s", username)
        return False
    finally:
        if connection is not None:
            connection.close()


def load_all_user_faces_from_db():
    """Load registered, encrypted member descriptors for face matching."""
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT m.id AS member_id, m.name AS username, f.face_descriptor
            FROM parliament_member_faces AS f
            JOIN parliament_members AS m ON m.id = f.member_id
            """
        )
        rows = cursor.fetchall()
        cursor.close()
        return [
            {
                "member_id": row["member_id"],
                "username": row["username"],
                "descriptor": json.loads(
                    cipher_suite.decrypt(row["face_descriptor"].encode()).decode()
                ),
            }
            for row in rows
        ]
    except Exception:
        app.logger.exception("Unable to load registered member face descriptors")
        raise
    finally:
        if connection is not None:
            connection.close()


# --- منطق التعرف على الوجه ---

@app.route('/verify_face', methods=['POST'])
def verify_face():
    try:
        if not _origin_allowed():
            return jsonify({"status": "error", "message": "هذا المصدر غير مسموح له بالتحقق."}), 403
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return jsonify({"status": "error", "message": "بيانات التحقق غير صالحة."}), 400
        if data.get("consent") is not True:
            return jsonify({"status": "error", "message": "يجب الموافقة على إرسال الصورة للتحقق."}), 400
        image_data = data.get('image', '')
        profile = validate_profile(data.get("profile"))
        if profile is None:
            return jsonify({"status": "error", "message": "بيانات التعريف غير صالحة أو الاسم الكامل مفقود"}), 400
        if not isinstance(image_data, str) or not image_data.startswith('data:image/'):
            return jsonify({"status": "error", "message": "يرجى إرسال ملف صورة صالح"}), 400
        if ',' not in image_data:
            return jsonify({"status": "error", "message": "تنسيق الصورة غير صالح"}), 400

        # تحويل الصورة من Base64 إلى OpenCV format
        encoded_image = image_data.split(",", 1)[1]
        if len(encoded_image) > ((8 * 1024 * 1024 + 2) // 3) * 4:
            return jsonify({"status": "error", "message": "حجم الصورة يتجاوز الحد المسموح"}), 413
        try:
            img_bytes = base64.b64decode(encoded_image, validate=True)
        except (binascii.Error, ValueError):
            return jsonify({"status": "error", "message": "ترميز الصورة غير صالح"}), 400
        if len(img_bytes) > 8 * 1024 * 1024:
            return jsonify({"status": "error", "message": "حجم الصورة يتجاوز الحد المسموح"}), 413
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return jsonify({"status": "error", "message": "تعذر قراءة ملف الصورة"}), 400
        rgb_img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        # استخراج بصمة الوجه من الصورة الحالية
        current_encodings = face_recognition.face_encodings(rgb_img)
        if len(current_encodings) != 1:
            return jsonify({
                "status": "error",
                "message": "يجب أن يظهر وجه عضو واحد فقط أمام الكاميرا.",
            }), 400

        known_faces = load_all_user_faces_from_db()
        matches = [
            member
            for member in known_faces
            if face_recognition.compare_faces(
                [np.asarray(member["descriptor"])],
                current_encodings[0],
                tolerance=0.5,
            )[0]
        ]

        if len(matches) > 1:
            return jsonify({
                "status": "error",
                "message": "تعذر تحديد هوية واحدة؛ يرجى مراجعة تسجيل الوجه.",
            }), 409
        if matches:
            member = matches[0]
            identity = {
                "username": member["username"],
                "role": "member",
                "member_id": member["member_id"],
            }
            connection = _require_database()
            try:
                _ensure_voting_tables(connection)
                token = _create_auth_session(connection, identity, auth_method="face")
                connection.commit()
            except Exception:
                connection.rollback()
                app.logger.exception("Unable to create face-authenticated session")
                return jsonify({"status": "error", "message": "تعذر إنشاء جلسة الدخول."}), 503
            finally:
                connection.close()
            return jsonify({
                "status": "success",
                "message": "تم التحقق من هوية عضو البرلمان.",
                "token": token,
                "username": member["username"],
                "role": "member",
                "memberId": member["member_id"],
                "users": [{
                    "name": member["username"],
                    "role": "member",
                    "memberId": member["member_id"],
                }],
            })
        else:
            # Normalize images before comparing/saving to catch repeated uploads.
            success, normalized_image = cv2.imencode(".jpg", img)
            if not success:
                return jsonify({"status": "error", "message": "تعذر تجهيز الصورة للمراجعة"}), 500
            image_bytes = normalized_image.tobytes()
            image_hash = hmac.new(key, image_bytes, hashlib.sha256).hexdigest()

            connection = _require_database()
            cursor = None
            try:
                _ensure_voting_tables(connection)
                cursor = connection.cursor(dictionary=True)
                matching_members = []
                if profile["full_name"]:
                    cursor.execute(
                        "SELECT id FROM parliament_members WHERE name = %s",
                        (profile["full_name"],),
                    )
                    matching_members = cursor.fetchall()
                if profile["full_name"] and len(matching_members) != 1:
                    return jsonify({
                        "status": "error",
                        "message": "الاسم غير مرتبط بعضو واحد في قائمة البرلمان. راجع المسؤول.",
                    }), 400
                cursor.execute(
                    """
                    SELECT request_id
                    FROM parliament_face_enrollment_requests
                    WHERE image_hash = %s
                    """,
                    (image_hash,),
                )
                existing_request = cursor.fetchone()
                if existing_request:
                    return jsonify({
                        "status": "pending",
                        "message": "هذا الطلب موجود بالفعل وينتظر مراجعة المسؤول.",
                        "request_id": existing_request["request_id"],
                    })

                request_id = f"req_{uuid.uuid4().hex}"
                encrypted_image = cipher_suite.encrypt(image_bytes)
                cursor.execute(
                    """
                    INSERT INTO parliament_face_enrollment_requests
                        (request_id, image_hash, encrypted_image, profile)
                    VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE image_hash = VALUES(image_hash)
                    """,
                    (
                        request_id,
                        image_hash,
                        encrypted_image,
                        json.dumps(profile, ensure_ascii=False),
                    ),
                )
                cursor.execute(
                    """
                    SELECT request_id
                    FROM parliament_face_enrollment_requests
                    WHERE image_hash = %s
                    """,
                    (image_hash,),
                )
                request_id = cursor.fetchone()["request_id"]
                connection.commit()
            except Exception:
                connection.rollback()
                app.logger.exception("Unable to store pending face enrollment")
                raise
            finally:
                if cursor is not None:
                    cursor.close()
                connection.close()
            
            return jsonify({
                "status": "pending", 
                "message": "وجه غير معروف. تم إرسال صورتك للمسؤول للموافقة.",
                "request_id": request_id
            })

    except Exception:
        app.logger.exception("Unable to process face verification request")
        return jsonify({
            "status": "error",
            "message": "تعذر إكمال التحقق الآن. حاول مجدداً أو استخدم كلمة المرور.",
        }), 503


@app.delete("/face-enrollment-requests/<string:request_id>")
def cancel_face_enrollment_request(request_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإلغاء الطلب."}), 403
    if not re.fullmatch(r"req_[0-9a-f]{32}", request_id):
        return jsonify({"message": "معرف الطلب غير صالح."}), 400

    connection = None
    cursor = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT profile FROM parliament_face_enrollment_requests
            WHERE request_id = %s FOR UPDATE
            """,
            (request_id,),
        )
        enrollment = cursor.fetchone()
        if enrollment is None:
            return jsonify({"message": "الطلب غير موجود أو سبق حذفه."}), 404
        profile = enrollment["profile"]
        if isinstance(profile, str):
            profile = json.loads(profile)
        if isinstance(profile, dict) and profile.get("pending_vote"):
            return jsonify({
                "message": "لا يمكن إلغاء طلب تصويت معلق من مسار حذف التسجيل.",
            }), 409

        cursor.execute(
            """
            DELETE FROM parliament_face_enrollment_requests
            WHERE request_id = %s
            """,
            (request_id,),
        )
        connection.commit()
        log_admin_action("CANCEL_FACE_ENROLLMENT", f"تم حذف طلب تسجيل الوجه {request_id}")
        return jsonify({"status": "success", "message": "تم حذف طلب الوجه وصورته المشفرة."})
    except Exception:
        if connection is not None:
            connection.rollback()
        app.logger.exception("Unable to cancel face enrollment request %s", request_id)
        return jsonify({"message": "تعذر حذف طلب الوجه حالياً."}), 503
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


@app.delete("/account/face-data")
@_authorized_roles("member")
def delete_member_face_data():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بحذف بيانات الوجه."}), 403
    identity = _request_identity()
    member_id = identity.get("member_id") if identity else None
    if not isinstance(member_id, int) or member_id < 1:
        return jsonify({"message": "الحساب غير مرتبط بعضو برلماني."}), 403

    connection = None
    cursor = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "DELETE FROM parliament_member_faces WHERE member_id = %s",
            (member_id,),
        )
        deleted_faces = cursor.rowcount
        cursor.execute(
            "DELETE FROM parliament_member_face_images WHERE member_id = %s",
            (member_id,),
        )
        deleted_images = cursor.rowcount
        cursor.execute(
            "SELECT name FROM parliament_members WHERE id = %s",
            (member_id,),
        )
        member = cursor.fetchone()
        deleted_requests = 0
        if member is not None:
            cursor.execute(
                """
                SELECT request_id, profile
                FROM parliament_face_enrollment_requests
                WHERE JSON_UNQUOTE(JSON_EXTRACT(profile, '$.full_name')) = %s
                FOR UPDATE
                """,
                (member["name"],),
            )
            for enrollment in cursor.fetchall():
                profile = enrollment["profile"]
                if isinstance(profile, str):
                    profile = json.loads(profile)
                cursor.execute(
                    """
                    DELETE FROM parliament_face_enrollment_requests
                    WHERE request_id = %s
                    """,
                    (enrollment["request_id"],),
                )
                deleted_requests += cursor.rowcount

        if member is not None:
            _revoke_auth_sessions(connection, identity["username"])
        connection.commit()
        return jsonify({
            "status": "success",
            "deleted": {
                "faceDescriptors": deleted_faces,
                "faceImages": deleted_images,
                "pendingEnrollments": deleted_requests,
            },
            "message": "تم حذف بيانات الوجه وطلبات التسجيل المعلقة. لم تُحذف الحسابات أو سجلات التصويت.",
        })
    except Exception:
        if connection is not None:
            connection.rollback()
        app.logger.exception("Unable to delete face data for member %s", member_id)
        return jsonify({"message": "تعذر حذف بيانات الوجه حالياً."}), 503
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


@app.post("/votes/<int:vote_id>/cast")
def cast_member_vote(vote_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بالتصويت."}), 403
    identity = _request_identity()
    if identity is None:
        return jsonify({"message": "سجّل الدخول قبل التصويت."}), 401
    if identity.get("role") != "member" or not isinstance(identity.get("member_id"), int):
        return jsonify({"message": "التصويت متاح لأعضاء البرلمان فقط."}), 403

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"message": "بيانات التصويت غير صالحة."}), 400
    image_data = data.get("image")
    choice = data.get("choice")
    if not isinstance(choice, str) or choice not in {"yes", "no", "abstain"}:
        return jsonify({"message": "خيار التصويت غير صالح."}), 400
    if not isinstance(image_data, str) or not image_data.startswith("data:image/"):
        return jsonify({"message": "يرجى التقاط صورة بالكاميرا للتحقق من الهوية."}), 400

    connection = None
    cursor = None
    try:
        encoded_image = image_data.split(",", 1)[1]
        if len(encoded_image) > ((8 * 1024 * 1024 + 2) // 3) * 4:
            return jsonify({"message": "حجم الصورة يتجاوز الحد المسموح."}), 413
        image_bytes = base64.b64decode(encoded_image, validate=True)
        if len(image_bytes) > 8 * 1024 * 1024:
            return jsonify({"message": "حجم الصورة يتجاوز الحد المسموح."}), 413
        image_array = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
        if image is None:
            return jsonify({"message": "تعذر قراءة صورة الكاميرا."}), 400
        encodings = face_recognition.face_encodings(
            cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        )
        if len(encodings) != 1:
            return jsonify({
                "message": "يجب أن يظهر وجه عضو واحد فقط أمام الكاميرا."
            }), 400

        connection = _require_database()
        _ensure_voting_tables(connection)
        _ensure_project_data_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT m.id, f.face_descriptor
            FROM parliament_member_faces AS f
            JOIN parliament_members AS m ON m.id = f.member_id
            """
        )
        registered_faces = cursor.fetchall()
        matches = []
        for row in registered_faces:
            descriptor = json.loads(
                cipher_suite.decrypt(row["face_descriptor"].encode()).decode()
            )
            if face_recognition.compare_faces(
                [np.asarray(descriptor)], encodings[0], tolerance=0.5
            )[0]:
                matches.append(row["id"])
        if len(matches) != 1:
            if matches:
                return jsonify({
                    "message": "تعذر تحديد هوية واحدة؛ يرجى مراجعة تسجيل الوجه."
                }), 409
            return jsonify({
                "message": "لم يُطابق الوجه عضواً مسجلاً. راجع الإدارة لتسجيل وجهك."
            }), 403
        if matches[0] != identity["member_id"]:
            return jsonify({
                "message": "الصورة لا تطابق العضو المرتبط بهذا الحساب."
            }), 403

        cursor.execute(
            "SELECT project_id FROM parliament_votes WHERE id = %s",
            (vote_id,),
        )
        vote = cursor.fetchone()
        if vote is None or vote["project_id"] is None:
            connection.rollback()
            return jsonify({
                "message": "جلسة التصويت غير مرتبطة بمشروع أو غير موجودة."
            }), 409

        cursor.execute(
            "SELECT id FROM parliament_projects WHERE id = %s FOR UPDATE",
            (vote["project_id"],),
        )
        if cursor.fetchone() is None:
            connection.rollback()
            return jsonify({"message": "المشروع المرتبط بالجلسة غير موجود."}), 409

        cursor.execute(
            """
            SELECT id FROM parliament_votes
            WHERE id = %s AND status = 'active'
                AND CURRENT_DATE BETWEEN start_date AND end_date
            FOR UPDATE
            """,
            (vote_id,),
        )
        if cursor.fetchone() is None:
            connection.rollback()
            return jsonify({
                "message": "جلسة التصويت غير مفتوحة أو انتهت مدتها."
            }), 409

        cursor.execute(
            """
            INSERT INTO parliament_ballots (vote_id, member_id, choice)
            VALUES (%s, %s, %s)
            """,
            (vote_id, matches[0], choice),
        )
        _sync_project_data_table(connection, vote["project_id"])
        connection.commit()
        return jsonify({
            "status": "success",
            "message": "تم التحقق من الوجه وتسجيل صوتك بنجاح.",
        }), 201
    except IntegrityError as error:
        if connection is not None:
            connection.rollback()
        if error.errno == 1062:
            if cursor is not None:
                existing_ballot = _existing_ballot_response(
                    cursor,
                    vote_id,
                    identity["member_id"],
                    choice,
                )
                if existing_ballot is not None:
                    return existing_ballot
            return jsonify({"message": "سبق أن صوّت هذا العضو في هذه الجلسة."}), 409
        app.logger.exception("Database rejected parliamentary ballot")
        return jsonify({"message": "تعذر تسجيل الصوت في قاعدة البيانات."}), 503
    except (binascii.Error, ValueError):
        if connection is not None:
            connection.rollback()
        return jsonify({"message": "بيانات الصورة غير صالحة."}), 400
    except Exception:
        if connection is not None:
            connection.rollback()
        app.logger.exception("Unable to record parliamentary ballot")
        return jsonify({"message": "تعذر التحقق من الهوية أو تسجيل الصوت."}), 503
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


@app.get("/votes/<int:vote_id>/status")
def member_vote_status(vote_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بعرض حالة التصويت."}), 403
    identity = _request_identity()
    if identity is None:
        return jsonify({"message": "سجّل الدخول قبل عرض حالة التصويت."}), 401
    if identity.get("role") != "member" or not isinstance(identity.get("member_id"), int):
        return jsonify({"message": "حالة التصويت متاحة لأعضاء البرلمان فقط."}), 403

    connection = None
    cursor = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT cast_at FROM parliament_ballots
            WHERE vote_id = %s AND member_id = %s
            """,
            (vote_id, identity["member_id"]),
        )
        ballot = cursor.fetchone()
        if ballot:
            return jsonify({
                "status": "recorded",
                "voted": True,
                "castAt": ballot["cast_at"].isoformat(),
            })
        cursor.execute(
            """
            SELECT request_id FROM parliament_face_enrollment_requests
            WHERE JSON_UNQUOTE(JSON_EXTRACT(profile, '$.pending_vote.vote_id')) = %s
                AND JSON_UNQUOTE(JSON_EXTRACT(profile, '$.pending_vote.member_id')) = %s
                AND created_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
            LIMIT 1
            """,
            (str(vote_id), str(identity["member_id"]), FACE_ENROLLMENT_RETENTION_DAYS),
        )
        pending = cursor.fetchone()
        return jsonify({
            "status": "pending_review" if pending else "not_recorded",
            "voted": False,
            "pendingReview": bool(pending),
        })
    except Exception:
        app.logger.exception("Unable to load ballot status for vote %s", vote_id)
        return jsonify({"message": "تعذر التحقق من حالة التصويت حالياً."}), 503
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


@app.post("/votes/<int:vote_id>/submit-for-review")
def submit_vote_for_face_review(vote_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإرسال التصويت."}), 403
    identity = _request_identity()
    if identity is None:
        return jsonify({"message": "سجّل الدخول قبل إرسال التصويت."}), 401
    if identity.get("role") != "member" or not isinstance(identity.get("member_id"), int):
        return jsonify({"message": "التصويت متاح لأعضاء البرلمان فقط."}), 403

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"message": "بيانات طلب التصويت غير صالحة."}), 400
    image_data = data.get("image") if isinstance(data, dict) else None
    choice = data.get("choice") if isinstance(data, dict) else None
    if not isinstance(choice, str) or choice not in {"yes", "no", "abstain"}:
        return jsonify({"message": "خيار التصويت غير صالح."}), 400
    if data.get("consent") is not True:
        return jsonify({"message": "يجب الموافقة على إرسال الصورة لمراجعة المسؤول."}), 400
    if not isinstance(image_data, str) or not image_data.startswith("data:image/"):
        return jsonify({"message": "اختر صورة صالحة للرفع."}), 400

    connection = None
    cursor = None
    try:
        encoded_image = image_data.split(",", 1)[1]
        if len(encoded_image) > ((8 * 1024 * 1024 + 2) // 3) * 4:
            return jsonify({"message": "حجم الصورة يتجاوز الحد المسموح."}), 413
        image_bytes = base64.b64decode(encoded_image, validate=True)
        if len(image_bytes) > 8 * 1024 * 1024:
            return jsonify({"message": "حجم الصورة يتجاوز الحد المسموح."}), 413
        image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            return jsonify({"message": "تعذرت قراءة الصورة المرفوعة."}), 400
        encodings = face_recognition.face_encodings(
            cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        )
        if len(encodings) != 1:
            return jsonify({
                "message": "يجب أن تحتوي الصورة على وجه واحد واضح فقط."
            }), 400
        success, normalized_image = cv2.imencode(".jpg", image)
        if not success:
            return jsonify({"message": "تعذر تجهيز الصورة للمراجعة."}), 500
        image_bytes = normalized_image.tobytes()
        image_hash = hmac.new(key, image_bytes, hashlib.sha256).hexdigest()

        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT name FROM parliament_members WHERE id = %s",
            (identity["member_id"],),
        )
        member = cursor.fetchone()
        if member is None:
            return jsonify({"message": "الحساب غير مرتبط بعضو برلماني."}), 403
        cursor.execute(
            """
            SELECT project_id FROM parliament_votes
            WHERE id = %s AND status = 'active'
                AND CURRENT_DATE BETWEEN start_date AND end_date
            """,
            (vote_id,),
        )
        vote = cursor.fetchone()
        if vote is None or vote["project_id"] is None:
            return jsonify({"message": "جلسة التصويت غير مفتوحة أو غير موجودة."}), 409
        cursor.execute(
            "SELECT id FROM parliament_ballots WHERE vote_id = %s AND member_id = %s",
            (vote_id, identity["member_id"]),
        )
        if cursor.fetchone():
            return jsonify({"message": "سبق أن صوّت هذا العضو في هذه الجلسة."}), 409
        cursor.execute(
            """
            SELECT request_id
            FROM parliament_face_enrollment_requests
            WHERE JSON_UNQUOTE(JSON_EXTRACT(profile, '$.pending_vote.vote_id')) = %s
                AND JSON_UNQUOTE(JSON_EXTRACT(profile, '$.pending_vote.member_id')) = %s
            """,
            (str(vote_id), str(identity["member_id"])),
        )
        pending = cursor.fetchone()
        if pending:
            return jsonify({
                "status": "pending",
                "requestId": pending["request_id"],
                "message": "لديك بالفعل صورة تنتظر مراجعة المسؤول لهذا التصويت.",
            }), 202

        request_id = f"req_{uuid.uuid4().hex}"
        profile = {
            "full_name": member["name"],
            "pending_vote": {
                "vote_id": vote_id,
                "choice": choice,
                "member_id": identity["member_id"],
            },
        }
        cursor.execute(
            """
            INSERT INTO parliament_face_enrollment_requests
                (request_id, image_hash, encrypted_image, profile)
            VALUES (%s, %s, %s, %s)
            """,
            (
                request_id,
                image_hash,
                cipher_suite.encrypt(image_bytes),
                json.dumps(profile, ensure_ascii=False),
            ),
        )
        connection.commit()
        return jsonify({
            "status": "pending",
            "requestId": request_id,
            "message": "تم حفظ الصورة مشفرة. لن يُحتسب الصوت حتى يوافق المسؤول.",
        }), 202
    except IntegrityError as error:
        if connection is not None:
            connection.rollback()
        if error.errno == 1062:
            return jsonify({"message": "تم إرسال هذه الصورة للمراجعة بالفعل."}), 409
        app.logger.exception("Database rejected a pending vote verification request")
        return jsonify({"message": "تعذر حفظ طلب مراجعة الصورة."}), 503
    except (binascii.Error, ValueError):
        if connection is not None:
            connection.rollback()
        return jsonify({"message": "بيانات الصورة غير صالحة."}), 400
    except Exception:
        if connection is not None:
            connection.rollback()
        app.logger.exception("Unable to save pending vote verification request")
        return jsonify({"message": "تعذر إرسال الصورة للمراجعة."}), 503
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


@app.post("/face-enrollment-requests")
def submit_face_enrollment_request():
    if not _origin_allowed():
        return jsonify({"status": "error", "message": "هذا المصدر غير مسموح بإرسال طلب الوجه."}), 403
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict) or data.get("consent") is not True:
        return jsonify({"status": "error", "message": "يجب الموافقة قبل إرسال صورة الوجه للمراجعة."}), 400

    image_data = data.get("image")
    profile = validate_profile(data.get("profile"))
    if profile is None:
        return jsonify({"status": "error", "message": "بيانات التعريف غير صالحة."}), 400
    if not isinstance(image_data, str) or not image_data.startswith("data:image/") or "," not in image_data:
        return jsonify({"status": "error", "message": "صورة الوجه غير صالحة."}), 400
    try:
        encoded_image = image_data.split(",", 1)[1]
        image_bytes = base64.b64decode(encoded_image, validate=True)
        image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("invalid image")
        success, normalized = cv2.imencode(".jpg", image)
        if not success:
            raise ValueError("cannot normalize image")
        image_bytes = normalized.tobytes()
    except (binascii.Error, ValueError):
        return jsonify({"status": "error", "message": "تعذر معالجة صورة الوجه."}), 400

    image_hash = hmac.new(key, image_bytes, hashlib.sha256).hexdigest()
    connection = None
    cursor = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        if profile["full_name"]:
            cursor.execute("SELECT id FROM parliament_members WHERE name=%s", (profile["full_name"],))
            matches = cursor.fetchall()
            if len(matches) != 1:
                return jsonify({"status": "error", "message": "الاسم غير مرتبط بعضو واحد في قائمة البرلمان."}), 400
        cursor.execute(
            "SELECT request_id FROM parliament_face_enrollment_requests WHERE image_hash=%s",
            (image_hash,),
        )
        existing = cursor.fetchone()
        if existing:
            return jsonify({
                "status": "pending",
                "requestId": existing["request_id"],
                "message": "هذا الطلب موجود بالفعل وينتظر مراجعة المسؤول.",
            }), 202

        request_id = f"req_{uuid.uuid4().hex}"
        cursor.execute(
            """
            INSERT INTO parliament_face_enrollment_requests
                (request_id, image_hash, encrypted_image, profile)
            VALUES (%s, %s, %s, %s)
            """,
            (
                request_id,
                image_hash,
                cipher_suite.encrypt(image_bytes),
                json.dumps(profile, ensure_ascii=False),
            ),
        )
        connection.commit()
        return jsonify({
            "status": "pending",
            "requestId": request_id,
            "message": "تم إرسال الصورة مشفرة للمراجعة من المسؤول.",
        }), 202
    except IntegrityError:
        if connection is not None:
            connection.rollback()
        return jsonify({"status": "error", "message": "تم إرسال هذه الصورة للمراجعة بالفعل."}), 409
    except Exception:
        if connection is not None:
            connection.rollback()
        app.logger.exception("Unable to submit face enrollment request")
        return jsonify({"status": "error", "message": "تعذر إرسال الصورة للمراجعة."}), 503
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


@app.route('/register_face', methods=['POST'])
@_authorized_roles("admin", "editor")
def register_face():
    """تسجيل بصمة وجه جديدة مشفرة"""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "بيانات التسجيل غير صالحة."}), 400
    username = data.get("username")
    image_data = data.get("image")
    if not isinstance(username, str) or not username.strip():
        return jsonify({"status": "error", "message": "اسم العضو مطلوب."}), 400
    if not isinstance(image_data, str) or not image_data.startswith("data:image/"):
        return jsonify({"status": "error", "message": "صورة الوجه غير صالحة."}), 400
    try:
        image_bytes = base64.b64decode(image_data.split(",", 1)[1], validate=True)
        image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            return jsonify({"status": "error", "message": "تعذرت قراءة الصورة."}), 400
        encodings = face_recognition.face_encodings(
            cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        )
        if len(encodings) != 1:
            return jsonify({
                "status": "error",
                "message": "يجب أن تحتوي الصورة على وجه واحد فقط.",
            }), 400
        if not save_user_face_to_db(
            username, encodings[0].tolist(), image_bytes
        ):
            return jsonify({
                "status": "error",
                "message": "لم يُحفظ الوجه؛ طابق الاسم مع عضو واحد في قائمة البرلمان.",
            }), 400
        return jsonify({"status": "success", "message": "تم تسجيل وجه العضو بنجاح."})
    except (binascii.Error, ValueError, IndexError):
        return jsonify({"status": "error", "message": "بيانات الصورة غير صالحة."}), 400
    except Exception:
        app.logger.exception("Unable to register member face")
        return jsonify({"status": "error", "message": "تعذر تسجيل وجه العضو."}), 503

@app.route('/add_primitive', methods=['POST'])
@_authorized_roles("admin")
def add_primitive():
    """Add an encrypted administrator face image for legacy local matching."""
    if not _origin_allowed():
        return jsonify({"status": "error", "message": "هذا المصدر غير مسموح له."}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "بيانات الصورة غير صالحة."}), 400
    image_data = data.get("image")
    if not isinstance(image_data, str) or not image_data.startswith("data:image/"):
        return jsonify({"status": "error", "message": "صورة الوجه غير صالحة."}), 400
    if data.get("consent") is not True:
        return jsonify({"status": "error", "message": "يجب تأكيد الموافقة على حفظ الصورة."}), 400
    try:
        image_bytes = base64.b64decode(image_data.split(",", 1)[1], validate=True)
    except (binascii.Error, ValueError, IndexError):
        return jsonify({"status": "error", "message": "ترميز الصورة غير صالح."}), 400
    if not image_bytes or len(image_bytes) > 8 * 1024 * 1024:
        return jsonify({"status": "error", "message": "حجم الصورة غير صالح."}), 400

    image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return jsonify({"status": "error", "message": "تعذرت قراءة الصورة."}), 400
    if len(face_recognition.face_encodings(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))) != 1:
        return jsonify({"status": "error", "message": "يجب أن تحتوي الصورة على وجه واحد فقط."}), 400

    filename = f"{uuid.uuid4().hex}.enc"
    try:
        os.makedirs(PRIMITIVE_DIR, exist_ok=True)
        with open(os.path.join(PRIMITIVE_DIR, filename), "xb") as image_file:
            image_file.write(cipher_suite.encrypt(image_bytes))
        load_primitive_faces()
        log_admin_action("ADD_PRIMITIVE", f"تمت إضافة بصمة نظام جديدة: {filename}")
        return jsonify({"status": "success", "message": "تمت إضافة صورة الوجه بنجاح."})
    except OSError:
        app.logger.exception("Unable to persist encrypted primitive face image")
        return jsonify({"status": "error", "message": "تعذر حفظ صورة الوجه."}), 503


def _migrate_legacy_pending_face_requests(connection):
    legacy_images = [
        filename for filename in os.listdir(PENDING_DIR)
        if filename.lower().endswith(".jpg")
    ]
    if not legacy_images:
        return

    cursor = connection.cursor()
    migrated_paths = []
    try:
        for filename in legacy_images:
            request_id = os.path.splitext(filename)[0]
            if not re.fullmatch(r"req_[0-9a-f]{32}", request_id):
                app.logger.warning("Skipping invalid legacy face request %s", filename)
                continue
            image_path = os.path.join(PENDING_DIR, filename)
            profile_path = os.path.join(PENDING_DIR, f"{request_id}.json")
            with open(image_path, "rb") as image_file:
                image_bytes = image_file.read()
            profile = {"full_name": ""}
            if os.path.isfile(profile_path):
                with open(profile_path, "r", encoding="utf-8") as profile_file:
                    profile = validate_profile(json.load(profile_file))
            if profile is None:
                app.logger.warning("Skipping legacy face request with invalid profile %s", request_id)
                continue

            cursor.execute(
                """
                INSERT IGNORE INTO parliament_face_enrollment_requests
                    (request_id, image_hash, encrypted_image, profile)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    request_id,
                    hmac.new(key, image_bytes, hashlib.sha256).hexdigest(),
                    cipher_suite.encrypt(image_bytes),
                    json.dumps(profile, ensure_ascii=False),
                ),
            )
            migrated_paths.append((image_path, profile_path))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()

    for image_path, profile_path in migrated_paths:
        if os.path.isfile(image_path):
            os.remove(image_path)
        if os.path.isfile(profile_path):
            os.remove(profile_path)


@app.route('/get_pending_requests', methods=['GET'])
@_authorized_roles("admin")
def get_pending_requests():
    """جلب قائمة طلبات الدخول المعلقة للمسؤول"""
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        _migrate_legacy_pending_face_requests(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT request_id, encrypted_image, profile
            FROM parliament_face_enrollment_requests
            WHERE created_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
            ORDER BY created_at
            """,
            (FACE_ENROLLMENT_RETENTION_DAYS,),
        )
        pending_requests = cursor.fetchall()
        cursor.close()
        return jsonify([
            {
                "id": row["request_id"],
                "image": "data:image/jpeg;base64," + base64.b64encode(
                    cipher_suite.decrypt(row["encrypted_image"])
                ).decode(),
                "profile": (
                    json.loads(row["profile"])
                    if isinstance(row["profile"], str)
                    else row["profile"]
                ),
            }
            for row in pending_requests
        ])
    except Exception:
        app.logger.exception("Unable to load pending face enrollment requests")
        return jsonify({"message": "تعذر تحميل طلبات تسجيل الوجه."}), 503
    finally:
        if connection is not None:
            connection.close()

@app.route('/approve_request', methods=['POST'])
@_authorized_roles("admin")
def approve_request():
    """موافقة المسؤول على وجه معين وإضافته للنظام"""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "بيانات الطلب غير صالحة"}), 400
    req_id = data.get('request_id')
    username = data.get('username')
    if not isinstance(req_id, str) or not re.fullmatch(r"req_[0-9a-f]{32}", req_id) or (username is not None and not isinstance(username, str)):
        return jsonify({"status": "error", "message": "بيانات الطلب أو اسم المستخدم غير صالحة"}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT encrypted_image, profile
            FROM parliament_face_enrollment_requests
            WHERE request_id = %s
                AND created_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
            """,
            (req_id, FACE_ENROLLMENT_RETENTION_DAYS),
        )
        pending_request = cursor.fetchone()
        cursor.close()
    except Exception:
        app.logger.exception("Unable to load face enrollment request %s", req_id)
        return jsonify({"status": "error", "message": "تعذر تحميل طلب الوجه."}), 503
    finally:
        if connection is not None:
            connection.close()

    if pending_request is None:
        return jsonify({"status": "error", "message": "الطلب غير موجود"}), 404

    image_bytes = cipher_suite.decrypt(pending_request["encrypted_image"])
    image_array = np.frombuffer(image_bytes, np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
    if image is None:
        return jsonify({"status": "error", "message": "تعذر قراءة صورة طلب الوجه."}), 400
    encodings = face_recognition.face_encodings(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
    
    if len(encodings) == 1:
        stored_profile = (
            json.loads(pending_request["profile"])
            if isinstance(pending_request["profile"], str)
            else pending_request["profile"]
        )
        pending_vote = (
            stored_profile.get("pending_vote")
            if isinstance(stored_profile, dict)
            else None
        )
        profile = stored_profile
        if "profile" in data:
            submitted_profile = validate_profile(data["profile"])
            if submitted_profile is None:
                return jsonify({"status": "error", "message": "بيانات التعريف المرسلة غير صالحة"}), 400
            if not submitted_profile["full_name"] and isinstance(username, str):
                submitted_profile["full_name"] = username.strip()
            if pending_vote and submitted_profile["full_name"] != stored_profile.get("full_name"):
                return jsonify({
                    "status": "error",
                    "message": "لا يمكن تغيير العضو المرتبط بطلب التصويت.",
                }), 400
            if not pending_vote:
                submitted_profile["full_name"] = username.strip() if isinstance(username, str) else submitted_profile["full_name"]
            profile = submitted_profile
        elif not profile:
            profile = {"full_name": username.strip()}
        if not isinstance(username, str) or not username.strip():
            username = str(profile.get("full_name") or "").strip()
        if not username:
            return jsonify({"status": "error", "message": "يرجى كتابة الاسم البرلماني قبل الموافقة."}), 400
        try:
            face_saved = save_user_face_to_db(
                username.strip(),
                encodings[0].tolist(),
                image_bytes,
                profile,
                pending_vote=pending_vote,
                request_id=req_id if pending_vote else None,
                allow_create_member=not pending_vote,
            )
        except MemberSeatLimitError as error:
            return jsonify({"status": "error", "message": str(error)}), 409
        if not face_saved:
            return jsonify({
                "status": "error",
                "message": (
                    "تعذر اعتماد الصورة أو تسجيل الصوت؛ تحقق من حالة التصويت والعضو."
                    if pending_vote
                    else "تعذر اعتماد الصورة وتسجيل العضو."
                ),
            }), 400

        if not pending_vote:
            connection = None
            try:
                connection = _require_database()
                _ensure_voting_tables(connection)
                cursor = connection.cursor()
                cursor.execute(
                    "DELETE FROM parliament_face_enrollment_requests WHERE request_id = %s",
                    (req_id,),
                )
                connection.commit()
                cursor.close()
            except Exception:
                if connection is not None:
                    connection.rollback()
                app.logger.exception("Unable to remove approved face enrollment request %s", req_id)
                return jsonify({
                    "status": "error",
                    "message": "تم حفظ بصمة الوجه لكن تعذر حذف صورة الطلب المؤقتة.",
                }), 503
            finally:
                if connection is not None:
                    connection.close()

        log_admin_action("APPROVE_REQUEST", f"الموافقة على المستخدم: {username} (ID الطلب: {req_id})")
        return jsonify({
            "status": "success",
            "message": (
                f"تم اعتماد صورة {username} وتسجيل الصوت المعلق."
                if pending_vote
                else f"تم اعتماد الصورة وحفظ العضو «{username}» في قائمة الأعضاء بنجاح."
            ),
        })
    
    return jsonify({"status": "error", "message": "فشل استخراج بصمة الوجه من الصورة"}), 400

@app.route('/reject_request', methods=['POST'])
@_authorized_roles("admin")
def reject_request():
    """رفض طلب الدخول"""
    data = request.get_json(silent=True) or {}
    req_id = data.get('request_id')
    reason = data.get('reason')
    if reason is not None and (not isinstance(reason, str) or len(reason.strip()) > 500):
        return jsonify({"status": "error", "message": "سبب الرفض يجب ألا يتجاوز 500 حرف."}), 400
    reason = reason.strip() if isinstance(reason, str) else ""
    if not isinstance(req_id, str) or not re.fullmatch(r"req_[0-9a-f]{32}", req_id):
        return jsonify({"status": "error", "message": "معرف الطلب غير صالح"}), 400
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor()
        cursor.execute(
            "DELETE FROM parliament_face_enrollment_requests WHERE request_id = %s",
            (req_id,),
        )
        connection.commit()
        cursor.close()
    except Exception:
        if connection is not None:
            connection.rollback()
        app.logger.exception("Unable to reject face enrollment request %s", req_id)
        return jsonify({"status": "error", "message": "تعذر رفض طلب الوجه."}), 503
    finally:
        if connection is not None:
            connection.close()
    log_admin_action(
        "REJECT_REQUEST",
        f"تم رفض طلب الدخول ذو المعرف: {req_id}" + (f". السبب: {reason}" if reason else ""),
    )
    return jsonify({"status": "success"})

@app.route('/get_admin_logs', methods=['GET'])
@_authorized_roles("admin")
def get_admin_logs():
    """Return recent authenticated events and validate their hash-chain links."""
    connection = None
    cursor = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT current_hash FROM parliament_audit_chain_head WHERE id = 1"
        )
        head = cursor.fetchone()
        cursor.execute(
            """
            SELECT id, actor, role, action, response_status, previous_hash,
                event_hash, created_at
            FROM parliament_audit_events
            ORDER BY id DESC
            LIMIT 500
            """
        )
        events = cursor.fetchall()
        oldest_to_newest = list(reversed(events))
        integrity_valid = True
        for index, event in enumerate(oldest_to_newest):
            event_data = {
                "actor": event["actor"],
                "role": event["role"],
                "action": event["action"],
                "status": int(event["response_status"]),
                "previous_hash": event["previous_hash"],
            }
            expected_hash = hashlib.sha256(
                json.dumps(event_data, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
            if expected_hash != event["event_hash"]:
                integrity_valid = False
            if index and event["previous_hash"] != oldest_to_newest[index - 1]["event_hash"]:
                integrity_valid = False
        if events:
            integrity_valid = integrity_valid and head is not None and head["current_hash"] == events[0]["event_hash"]
        return jsonify({
            "status": "success",
            "integrityValid": integrity_valid,
            "logs": [{
                "id": event["id"],
                "actor": event["actor"],
                "role": event["role"],
                "action": event["action"],
                "status": event["response_status"],
                "createdAt": event["created_at"].isoformat(),
            } for event in events],
        })
    except Exception:
        app.logger.exception("Unable to read administrator audit chain")
        return jsonify({"status": "error", "message": "تعذر قراءة سجل الإدارة."}), 503
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()

@app.route('/download_admin_logs', methods=['GET'])
@_authorized_roles("admin")
def download_admin_logs():
    response = get_admin_logs()
    if response.status_code >= 400:
        return response
    payload = response.get_json()
    lines = [
        f"{event['createdAt']} | {event['actor']} ({event['role']}) | "
        f"{event['action']} | HTTP {event['status']}"
        for event in payload["logs"]
    ]
    body = f"Integrity valid: {payload['integrityValid']}\n" + "\n".join(lines)
    return Response(
        body,
        mimetype="text/plain",
        headers={"Content-Disposition": "attachment; filename=admin-audit.log"},
    )

@app.route('/reject_all_requests', methods=['POST'])
@_authorized_roles("admin")
def reject_all_requests():
    """رفض وحذف جميع طلبات الدخول المعلقة دفعة واحدة"""
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor()
        cursor.execute("DELETE FROM parliament_face_enrollment_requests")
        connection.commit()
        cursor.close()
        log_admin_action("REJECT_ALL", "تم تنظيف قائمة الطلبات المعلقة ورفض الجميع")
        return jsonify({"status": "success", "message": "تم رفض جميع الطلبات بنجاح"})
    except Exception:
        if connection is not None:
            connection.rollback()
        app.logger.exception("Unable to reject all pending face enrollments")
        return jsonify({"status": "error", "message": "تعذر حذف طلبات الوجه المعلقة."}), 503
    finally:
        if connection is not None:
            connection.close()

if __name__ == '__main__':
    load_primitive_faces() # تحميل الصور البدائية عند بدء التشغيل
    print("خادم التشفير والتعرف على الوجه يعمل...")
    app.run(host='127.0.0.1', port=5000, debug=False)