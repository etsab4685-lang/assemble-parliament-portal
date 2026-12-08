import hashlib
import hmac
import os
import secrets
import smtplib
import ssl
import uuid
import io
import os
from pathlib import Path
from PIL import Image, UnidentifiedImageError
from email.message import EmailMessage

from flask import Blueprint, current_app, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from parliament_members import (
    _authorized_roles,
    _create_auth_session,
    _ensure_voting_tables,
    _origin_allowed,
    _request_identity,
    _revoke_auth_sessions,
    _require_database,
    _serializer,
)


auth_api = Blueprint("parliament_auth", __name__)
LOGIN_WINDOW_MINUTES = 15
LOGIN_MAX_ATTEMPTS = 5
AUTH_CHALLENGE_MINUTES = 10


def _login_bucket_key(username):
    secret = os.getenv("APP_SECRET_KEY", "")
    if not secret:
        raise RuntimeError("APP_SECRET_KEY is not configured")
    material = f"{username.casefold()}|{request.remote_addr or 'unknown'}"
    return hmac.new(secret.encode(), material.encode(), hashlib.sha256).hexdigest()


def _login_throttle_state(cursor, bucket_key):
    cursor.execute(
        """
        DELETE FROM parliament_auth_login_throttles
        WHERE window_started_at < DATE_SUB(NOW(), INTERVAL 1 DAY)
            AND (locked_until IS NULL OR locked_until < NOW())
        """
    )
    cursor.execute(
        """
        INSERT IGNORE INTO parliament_auth_login_throttles
            (bucket_key, attempts, window_started_at)
        VALUES (%s, 0, NOW())
        """,
        (bucket_key,),
    )
    cursor.execute(
        "SELECT attempts, (locked_until > NOW()) AS is_locked FROM parliament_auth_login_throttles WHERE bucket_key = %s FOR UPDATE",
        (bucket_key,),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("Unable to initialize login attempt counter")
    return bool(row["is_locked"])


def _record_login_failure(cursor, bucket_key):
    cursor.execute(
        """
        UPDATE parliament_auth_login_throttles
        SET locked_until = CASE
                WHEN window_started_at < DATE_SUB(NOW(), INTERVAL %s MINUTE)
                    THEN NULL
                WHEN attempts + 1 >= %s
                    THEN DATE_ADD(NOW(), INTERVAL %s MINUTE)
                ELSE locked_until
            END,
            attempts = CASE
                WHEN window_started_at < DATE_SUB(NOW(), INTERVAL %s MINUTE)
                    THEN 1
                ELSE attempts + 1
            END,
            window_started_at = CASE
                WHEN window_started_at < DATE_SUB(NOW(), INTERVAL %s MINUTE)
                    THEN NOW()
                ELSE window_started_at
            END
        WHERE bucket_key = %s
        """,
        (
            LOGIN_WINDOW_MINUTES,
            LOGIN_MAX_ATTEMPTS,
            LOGIN_WINDOW_MINUTES,
            LOGIN_WINDOW_MINUTES,
            LOGIN_WINDOW_MINUTES,
            bucket_key,
        ),
    )


def _clear_login_failures(cursor, bucket_key):
    cursor.execute(
        "DELETE FROM parliament_auth_login_throttles WHERE bucket_key = %s",
        (bucket_key,),
    )


def _staff_email(role):
    address = os.getenv(f"PARLIAMENT_{role.upper()}_EMAIL", "").strip()
    if not address or "@" not in address:
        raise RuntimeError(f"PARLIAMENT_{role.upper()}_EMAIL is not configured")
    return address


def _send_login_code(role, code):
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_FROM", "").strip()
    if not host or not sender:
        raise RuntimeError("SMTP_HOST and SMTP_FROM must be configured for administrator email verification")
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError as error:
        raise RuntimeError("SMTP_PORT must be an integer") from error
    message = EmailMessage()
    message["Subject"] = "رمز التحقق لتسجيل الدخول"
    message["From"] = sender
    message["To"] = _staff_email(role)
    message.set_content(
        f"رمز التحقق لتسجيل الدخول إلى لوحة الجمعية الوطنية هو {code}. "
        f"تنتهي صلاحيته خلال {AUTH_CHALLENGE_MINUTES} دقائق."
    )
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    if os.getenv("SMTP_USE_SSL", "false").strip().lower() == "true":
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=15) as server:
            if username:
                server.login(username, password)
            server.send_message(message)
    else:
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.starttls(context=ssl.create_default_context())
            if username:
                server.login(username, password)
            server.send_message(message)


def _challenge_hash(challenge_id, code):
    secret = os.getenv("APP_SECRET_KEY", "")
    return hmac.new(
        secret.encode(),
        f"{challenge_id}:{code}".encode(),
        hashlib.sha256,
    ).hexdigest()


def _create_staff_challenge(connection, username, role):
    challenge_id = str(uuid.uuid4())
    development_code = os.getenv("PARLIAMENT_DEV_TWO_FACTOR_CODE", "").strip()
    if (
        os.getenv("APP_ENV", "development").strip().lower() == "development"
        and len(development_code) == 6
        and development_code.isdigit()
    ):
        code = development_code
    else:
        code = f"{secrets.randbelow(1_000_000):06d}"
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            DELETE FROM parliament_auth_challenges
            WHERE expires_at < NOW() OR consumed_at < DATE_SUB(NOW(), INTERVAL 1 DAY)
            """
        )
        cursor.execute(
            "DELETE FROM parliament_auth_challenges WHERE username = %s AND consumed_at IS NULL",
            (username,),
        )
        cursor.execute(
            """
            INSERT INTO parliament_auth_challenges
                (challenge_id, username, role, code_hash, expires_at)
            VALUES (%s, %s, %s, %s, DATE_ADD(NOW(), INTERVAL %s MINUTE))
            """,
            (challenge_id, username, role, _challenge_hash(challenge_id, code), AUTH_CHALLENGE_MINUTES),
        )
        connection.commit()
        if os.getenv("APP_ENV", "development").strip().lower() != "development":
            try:
                _send_login_code(role, code)
            except Exception:
                cursor.execute(
                    "DELETE FROM parliament_auth_challenges WHERE challenge_id = %s",
                    (challenge_id,),
                )
                connection.commit()
                raise
        return challenge_id
    finally:
        cursor.close()


@auth_api.post("/auth/login")
def login():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بتسجيل الدخول."}), 403
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify({"message": "أدخل اسم المستخدم وكلمة المرور."}), 400
    username = payload.get("username")
    password = payload.get("password")
    if (
        not isinstance(username, str)
        or not isinstance(password, str)
        or len(username) > 120
        or len(password) > 256
    ):
        return jsonify({"message": "أدخل اسم المستخدم وكلمة المرور."}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        bucket_key = _login_bucket_key(username)
        if _login_throttle_state(cursor, bucket_key):
            connection.commit()
            return jsonify({"message": "محاولات كثيرة. انتظر 15 دقيقة ثم أعد المحاولة."}), 429
        cursor.execute(
            """
            SELECT username, role, password_hash
            FROM parliament_staff_accounts
            WHERE username = %s AND is_active = TRUE
            """,
            (username,),
        )
        account = cursor.fetchone()
        if account is None:
            cursor.execute(
                """
                SELECT username, role, password_hash, member_id
                FROM parliament_user_accounts
                WHERE username = %s AND is_active = TRUE
                """,
                (username,),
            )
            account = cursor.fetchone()
        cursor.close()
        if account is None:
            cursor = connection.cursor()
            _record_login_failure(cursor, bucket_key)
            connection.commit()
            cursor.close()
            return jsonify({"message": "بيانات الدخول غير صحيحة."}), 401
        if not account["password_hash"]:
            return jsonify({
                "message": "لم تُضبط كلمة مرور هذا الحساب بعد. شغّل أداة إعداد حسابات الإدارة."
            }), 503
        if not check_password_hash(account["password_hash"], password):
            cursor = connection.cursor()
            _record_login_failure(cursor, bucket_key)
            connection.commit()
            cursor.close()
            return jsonify({"message": "بيانات الدخول غير صحيحة."}), 401

        try:
            cursor = connection.cursor()
            if account["role"] in {"admin", "editor"}:
                _record_login_failure(cursor, bucket_key)
                cursor.close()
                challenge_id = _create_staff_challenge(
                    connection,
                    account["username"],
                    account["role"],
                )
                response = {
                    "requiresTwoFactor": True,
                    "challengeId": challenge_id,
                    "message": "أُرسل رمز التحقق إلى البريد المسجل للحساب.",
                }
                if os.getenv("APP_ENV", "development").strip().lower() == "development":
                    development_code = os.getenv("PARLIAMENT_DEV_TWO_FACTOR_CODE", "").strip()
                    if len(development_code) == 6 and development_code.isdigit():
                        response["developmentCode"] = development_code
                        response["message"] = "أدخل رمز التحقق التطويري للحساب."
                return jsonify(response)
            _clear_login_failures(cursor, bucket_key)
            cursor.close()
            identity = {
                "username": account["username"],
                "role": account["role"],
            }
            if account.get("member_id") is not None:
                identity["member_id"] = account["member_id"]
            token = _create_auth_session(connection, identity)
            connection.commit()
        except RuntimeError as error:
            current_app.logger.error("%s", error)
            return jsonify({"message": "إعداد المصادقة أو البريد غير مكتمل على الخادم."}), 503
        return jsonify({
            "token": token,
            "username": account["username"],
            "role": account["role"],
            "memberId": account.get("member_id"),
        })
    except Exception:
        current_app.logger.exception("Unable to authenticate a staff account")
        return jsonify({"message": "تعذر التحقق من بيانات الدخول."}), 503
    finally:
        if connection is not None:
            connection.close()


@auth_api.post("/auth/verify-two-factor")
def verify_two_factor():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بالتحقق."}), 403
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": "أدخل معرف الطلب ورمز التحقق."}), 400
    challenge_id = payload.get("challengeId")
    code = payload.get("code")
    if (
        not isinstance(challenge_id, str)
        or not isinstance(code, str)
        or len(code) != 6
        or not code.isdigit()
    ):
        return jsonify({"message": "رمز التحقق غير صالح."}), 400

    connection = None
    cursor = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT username, role, code_hash, attempts,
                (expires_at > NOW()) AS is_valid
            FROM parliament_auth_challenges
            WHERE challenge_id = %s AND consumed_at IS NULL
            FOR UPDATE
            """,
            (challenge_id,),
        )
        challenge = cursor.fetchone()
        if challenge is None or not challenge["is_valid"] or challenge["attempts"] >= 5:
            connection.rollback()
            return jsonify({"message": "انتهت صلاحية رمز التحقق أو أنه غير صالح."}), 401
        expected = _challenge_hash(challenge_id, code)
        if not hmac.compare_digest(challenge["code_hash"], expected):
            cursor.execute(
                "UPDATE parliament_auth_challenges SET attempts = attempts + 1 WHERE challenge_id = %s",
                (challenge_id,),
            )
            connection.commit()
            return jsonify({"message": "رمز التحقق غير صحيح."}), 401

        identity = {"username": challenge["username"], "role": challenge["role"]}
        cursor.execute(
            "UPDATE parliament_auth_challenges SET consumed_at = NOW() WHERE challenge_id = %s",
            (challenge_id,),
        )
        _clear_login_failures(cursor, _login_bucket_key(challenge["username"]))
        token = _create_auth_session(connection, identity)
        connection.commit()
        return jsonify({
            "token": token,
            "username": identity["username"],
            "role": identity["role"],
            "memberId": None,
        })
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to verify administrator email challenge")
        return jsonify({"message": "تعذر التحقق من الرمز حالياً."}), 503
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


@auth_api.post("/auth/logout")
@_authorized_roles("admin", "editor", "employee", "member")
def logout():
    identity = _request_identity()
    if identity is None:
        return jsonify({"message": "انتهت الجلسة."}), 401
    connection = None
    try:
        connection = _require_database()
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE parliament_auth_sessions SET revoked_at = NOW() WHERE session_id = %s AND revoked_at IS NULL",
            (identity["sid"],),
        )
        connection.commit()
        cursor.close()
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to revoke current authentication session")
        return jsonify({"message": "تعذر إنهاء الجلسة حالياً."}), 503
    finally:
        if connection is not None:
            connection.close()


@auth_api.post("/auth/logout-all")
@_authorized_roles("admin", "editor", "employee", "member")
def logout_all():
    identity = _request_identity()
    if identity is None:
        return jsonify({"message": "انتهت الجلسة."}), 401
    connection = None
    try:
        connection = _require_database()
        _revoke_auth_sessions(connection, identity["username"])
        connection.commit()
        return jsonify({"status": "success", "message": "تم إنهاء جميع جلسات الحساب."})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to revoke all account sessions")
        return jsonify({"message": "تعذر إنهاء الجلسات حالياً."}), 503
    finally:
        if connection is not None:
            connection.close()


@auth_api.post("/auth/register")
def register_user_account():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإنشاء حساب."}), 403
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify({"message": "بيانات التسجيل غير صالحة."}), 400
    username = payload.get("username")
    password = payload.get("password")
    account_type = payload.get("accountType")
    full_name = payload.get("fullName")
    if (
        not isinstance(username, str)
        or not username.strip()
        or len(username.strip()) > 120
        or not isinstance(password, str)
        or len(password) < 10
        or len(password) > 256
        or not isinstance(account_type, str)
        or account_type not in {"employee", "member"}
    ):
        return jsonify({
            "message": "أدخل اسم مستخدم صالحاً وكلمة مرور من 10 أحرف على الأقل، وحدد نوع الحساب."
        }), 400

    username = username.strip()
    member_id = None
    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT 1 FROM parliament_staff_accounts WHERE username = %s
            UNION ALL
            SELECT 1 FROM parliament_user_accounts WHERE username = %s
            LIMIT 1
            """,
            (username, username),
        )
        if cursor.fetchone():
            return jsonify({"message": "اسم المستخدم مستخدم بالفعل."}), 409

        if account_type == "member":
            if isinstance(full_name, str) and full_name.strip():
                if len(full_name.strip()) > 120:
                    return jsonify({"message": "يجب ألا يتجاوز الاسم الكامل 120 حرفاً."}), 400
                cursor.execute(
                    "SELECT id FROM parliament_members WHERE name = %s",
                    (full_name.strip(),),
                )
                matching_members = cursor.fetchall()
                if len(matching_members) != 1:
                    return jsonify({
                        "message": "الاسم غير مرتبط بعضو واحد في قائمة البرلمان. راجع الإدارة."
                    }), 400
                member_id = matching_members[0]["id"]

        cursor.execute(
            """
            INSERT INTO parliament_user_accounts
                (username, password_hash, role, member_id)
            VALUES (%s, %s, %s, %s)
            """,
            (username, generate_password_hash(password), account_type, member_id),
        )
        token = _create_auth_session(connection, {
            "username": username,
            "role": account_type,
            **({"member_id": member_id} if member_id is not None else {}),
        })
        connection.commit()
        return jsonify({
            "token": token,
            "username": username,
            "role": account_type,
            "memberId": member_id,
        }), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to register a parliamentary user account")
        return jsonify({"message": "تعذر إنشاء الحساب حالياً."}), 503
    finally:
        if connection is not None:
            connection.close()


@auth_api.post("/auth/avatar")
@_authorized_roles("admin", "editor", "employee", "member")
def upload_account_avatar():
    identity = _request_identity()
    uploaded_file = request.files.get("image")
    if identity is None or uploaded_file is None:
        return jsonify({"message": "اختر صورة للرفع."}), 400

    image_bytes = uploaded_file.read(5 * 1024 * 1024 + 1)
    if not image_bytes or len(image_bytes) > 5 * 1024 * 1024:
        return jsonify({"message": "يجب ألا يتجاوز حجم الصورة 5 ميغابايت."}), 400
    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            image_format = image.format
            image.verify()
    except (UnidentifiedImageError, OSError):
        return jsonify({"message": "الملف المرفوع ليس صورة صالحة."}), 400
    extension = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}.get(image_format)
    if extension is None:
        return jsonify({"message": "الصيغ المدعومة: JPEG أو PNG أو WEBP."}), 400

    data_dir = os.path.abspath(os.getenv("PARLIAMENT_DATA_DIR", os.path.dirname(os.path.abspath(__file__))))
    avatar_dir = os.path.join(data_dir, "account-images")
    os.makedirs(avatar_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.{extension}"
    Path(os.path.join(avatar_dir, filename)).write_bytes(image_bytes)
    avatar_url = f"/account-images/{filename}"

    connection = None
    try:
        connection = _require_database()
        table = "parliament_staff_accounts" if identity["role"] in {"admin", "editor"} else "parliament_user_accounts"
        cursor = connection.cursor()
        cursor.execute(
            f"UPDATE {table} SET avatar_url = %s WHERE username = %s AND role = %s",
            (avatar_url, identity["username"], identity["role"]),
        )
        connection.commit()
        cursor.close()
        return jsonify({"status": "success", "avatarUrl": avatar_url}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to save account avatar")
        return jsonify({"message": "تعذر حفظ صورة الحساب حالياً."}), 503
    finally:
        if connection is not None:
            connection.close()


@auth_api.post("/auth/admin/register-member")
@_authorized_roles("admin")
def admin_register_member_account():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بإنشاء الحسابات."}), 403
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"message": "بيانات التسجيل غير صالحة."}), 400

    username = payload.get("username")
    password = payload.get("password")
    full_name = payload.get("fullName")
    position = payload.get("position")
    district = payload.get("district")
    create_member = payload.get("createMember") is True
    if (
        not isinstance(username, str)
        or not username.strip()
        or len(username.strip()) > 120
        or not isinstance(password, str)
        or len(password) < 12
        or len(password) > 256
        or not isinstance(full_name, str)
        or not full_name.strip()
        or len(full_name.strip()) > 120
    ):
        return jsonify({"message": "أدخل بيانات صالحة وكلمة مرور من 12 حرفاً على الأقل."}), 400

    connection = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT 1 FROM parliament_staff_accounts WHERE username=%s UNION ALL SELECT 1 FROM parliament_user_accounts WHERE username=%s LIMIT 1",
            (username.strip(), username.strip()),
        )
        if cursor.fetchone():
            return jsonify({"message": "اسم المستخدم مستخدم بالفعل."}), 409

        cursor.execute("SELECT id FROM parliament_members WHERE name=%s", (full_name.strip(),))
        matches = cursor.fetchall()
        if create_member:
            if len(matches) != 0:
                return jsonify({"message": "يوجد عضو بهذا الاسم بالفعل."}), 409
            cursor.execute(
                """
                INSERT INTO parliament_members (name, position, district, image, bio, social)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    full_name.strip(),
                    position if isinstance(position, str) and position.strip() else "عضو برلماني",
                    district if isinstance(district, str) and district.strip() else "",
                    "/img/assm.jpeg",
                    "",
                    "{}",
                ),
            )
            member_id = cursor.lastrowid
        else:
            if len(matches) != 1:
                return jsonify({"message": "الاسم غير مرتبط بعضو واحد في قائمة البرلمان."}), 400
            member_id = matches[0]["id"]

        cursor.execute(
            """
            INSERT INTO parliament_user_accounts
                (username, password_hash, role, member_id)
            VALUES (%s, %s, 'member', %s)
            """,
            (username.strip(), generate_password_hash(password), member_id),
        )
        connection.commit()
        cursor.close()
        return jsonify({
            "status": "success",
            "message": "تم إنشاء الحساب البرلماني بنجاح.",
            "memberId": member_id,
            "username": username.strip(),
        }), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to register parliamentary member account")
        return jsonify({"message": "تعذر إنشاء الحساب البرلماني حالياً."}), 503
    finally:
        if connection is not None:
            connection.close()


@auth_api.get("/auth/verify")
@_authorized_roles("admin", "editor", "employee", "member")
def verify_login():
    authorization = request.headers.get("Authorization", "")
    token = authorization.partition(" ")[2]
    identity = _serializer().loads(token, max_age=43200)
    result = {
        "username": identity["username"],
        "role": identity["role"],
        "memberId": identity.get("member_id"),
        "avatarUrl": None,
    }
    connection = None
    try:
        connection = _require_database()
        table = "parliament_staff_accounts" if identity["role"] in {"admin", "editor"} else "parliament_user_accounts"
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            f"SELECT avatar_url FROM {table} WHERE username=%s AND role=%s",
            (identity["username"], identity["role"]),
        )
        row = cursor.fetchone()
        cursor.close()
        if row:
            result["avatarUrl"] = row["avatar_url"]
    finally:
        if connection is not None:
            connection.close()
    return jsonify(result)


@auth_api.get("/auth/me")
@_authorized_roles("admin", "editor", "employee", "member")
def current_account():
    identity = _request_identity()
    result = {
        "username": identity["username"],
        "role": identity["role"],
        "memberId": identity.get("member_id"),
        "avatarUrl": None,
    }
    connection = None
    try:
        connection = _require_database()
        table = "parliament_staff_accounts" if identity["role"] in {"admin", "editor"} else "parliament_user_accounts"
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            f"SELECT avatar_url FROM {table} WHERE username=%s AND role=%s",
            (identity["username"], identity["role"]),
        )
        row = cursor.fetchone()
        cursor.close()
        if row:
            result["avatarUrl"] = row["avatar_url"]
    finally:
        if connection is not None:
            connection.close()
    return jsonify(result)


@auth_api.post("/auth/change-password")
@_authorized_roles("admin", "editor", "employee", "member")
def change_password():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بتغيير كلمة المرور."}), 403
    identity = _request_identity()
    payload = request.get_json(silent=True)
    if identity is None or not isinstance(payload, dict):
        return jsonify({"message": "بيانات الطلب غير صالحة."}), 400
    current_password = payload.get("currentPassword")
    new_password = payload.get("newPassword")
    if (
        not isinstance(current_password, str)
        or not isinstance(new_password, str)
        or len(new_password) < 12
        or len(new_password) > 256
    ):
        return jsonify({"message": "كلمة المرور الجديدة يجب ألا تقل عن 12 حرفاً."}), 400

    connection = None
    cursor = None
    try:
        connection = _require_database()
        _ensure_voting_tables(connection)
        cursor = connection.cursor(dictionary=True)
        table = (
            "parliament_staff_accounts"
            if identity["role"] in {"admin", "editor"}
            else "parliament_user_accounts"
        )
        cursor.execute(
            f"SELECT password_hash FROM {table} WHERE username = %s AND role = %s AND is_active = TRUE FOR UPDATE",
            (identity["username"], identity["role"]),
        )
        account = cursor.fetchone()
        if account is None or not check_password_hash(account["password_hash"], current_password):
            connection.rollback()
            return jsonify({"message": "كلمة المرور الحالية غير صحيحة."}), 403
        cursor.execute(
            f"UPDATE {table} SET password_hash = %s WHERE username = %s AND role = %s",
            (
                generate_password_hash(new_password),
                identity["username"],
                identity["role"],
            ),
        )
        if cursor.rowcount != 1:
            connection.rollback()
            return jsonify({"message": "لم يتم تحديث كلمة المرور؛ تحقق من حالة الحساب."}), 409
        _revoke_auth_sessions(connection, identity["username"])
        connection.commit()
        return jsonify({"status": "success", "message": "تم تغيير كلمة المرور. سجّل الدخول مجدداً."})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to change account password")
        return jsonify({"message": "تعذر تغيير كلمة المرور حالياً."}), 503
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()
