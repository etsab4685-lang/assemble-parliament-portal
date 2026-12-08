import os
import uuid
from datetime import date

from flask import current_app, jsonify, request, send_from_directory

from parliament_members import (
    MAX_PARLIAMENT_DOCUMENT_SIZE,
    PARLIAMENT_DOCUMENT_DIR,
    PARLIAMENT_DOCUMENT_TYPES,
    _authorized_roles,
    _notify_whatsapp_subscribers,
    _origin_allowed,
    _require_database,
    _serializer,
    members_api,
)


def _ensure_parliament_documents_table(connection):
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS parliament_documents (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                file_key CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
                title VARCHAR(255) NOT NULL,
                document_type ENUM(
                    'session_minutes', 'bill', 'report', 'other'
                ) NOT NULL DEFAULT 'other',
                document_date DATE NULL,
                original_name VARCHAR(255) NOT NULL,
                created_by VARCHAR(120) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_parliament_documents_type_date
                    (document_type, document_date, created_at)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            """
        )
        connection.commit()
    finally:
        cursor.close()


@members_api.get("/documents")
def list_public_parliament_documents():
    connection = None
    try:
        connection = _require_database()
        _ensure_parliament_documents_table(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, title, document_type, document_date, created_at
            FROM parliament_documents
            ORDER BY COALESCE(document_date, DATE(created_at)) DESC, id DESC
            """
        )
        documents = [
            {
                "id": row["id"],
                "title": row["title"],
                "type": row["document_type"],
                "documentDate": (
                    row["document_date"].isoformat()
                    if row["document_date"]
                    else row["created_at"].date().isoformat()
                ),
                "downloadUrl": f"/documents/{row['id']}/download",
            }
            for row in cursor.fetchall()
        ]
        cursor.close()
        return jsonify(documents)
    except Exception:
        current_app.logger.exception("Unable to load parliamentary documents")
        return jsonify({"message": "تعذر تحميل مكتبة الوثائق البرلمانية."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/documents/manage")
@_authorized_roles("admin", "editor")
def list_parliament_documents_for_management():
    connection = None
    try:
        connection = _require_database()
        _ensure_parliament_documents_table(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, title, document_type, document_date, original_name, created_at
            FROM parliament_documents
            ORDER BY COALESCE(document_date, DATE(created_at)) DESC, id DESC
            """
        )
        documents = [
            {
                "id": row["id"],
                "title": row["title"],
                "type": row["document_type"],
                "documentDate": (
                    row["document_date"].isoformat()
                    if row["document_date"]
                    else row["created_at"].date().isoformat()
                ),
                "originalName": row["original_name"],
                "downloadUrl": f"/documents/{row['id']}/download",
            }
            for row in cursor.fetchall()
        ]
        cursor.close()
        return jsonify(documents)
    except Exception:
        current_app.logger.exception("Unable to load parliamentary documents for management")
        return jsonify({"message": "تعذر تحميل مكتبة الوثائق."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.post("/documents")
@_authorized_roles("admin", "editor")
def upload_parliament_document():
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له برفع الوثيقة."}), 403
    title = request.form.get("title", "")
    document_type = request.form.get("type", "other")
    document_date = request.form.get("documentDate", "")
    uploaded_file = request.files.get("document")
    if (
        not title.strip()
        or len(title) > 255
        or document_type not in PARLIAMENT_DOCUMENT_TYPES
        or uploaded_file is None
        or not uploaded_file.filename
        or not uploaded_file.filename.lower().endswith(".pdf")
    ):
        return jsonify({"message": "يرجى إدخال بيانات صالحة واختيار ملف PDF."}), 400
    parsed_document_date = None
    if document_date:
        try:
            parsed_document_date = date.fromisoformat(document_date)
        except ValueError:
            return jsonify({"message": "تاريخ الوثيقة غير صالح."}), 400

    file_bytes = uploaded_file.read(MAX_PARLIAMENT_DOCUMENT_SIZE + 1)
    if (
        not file_bytes
        or len(file_bytes) > MAX_PARLIAMENT_DOCUMENT_SIZE
        or not file_bytes.startswith(b"%PDF-")
    ):
        return jsonify({"message": "يجب اختيار ملف PDF صالح لا يتجاوز حجمه 10 ميغابايت."}), 400

    authorization = request.headers.get("Authorization", "")
    identity = _serializer().loads(
        authorization.partition(" ")[2], max_age=43200
    )
    file_key = f"{uuid.uuid4().hex}.pdf"
    file_path = os.path.join(PARLIAMENT_DOCUMENT_DIR, file_key)
    connection = None
    try:
        os.makedirs(PARLIAMENT_DOCUMENT_DIR, exist_ok=True)
        with open(file_path, "xb") as document_file:
            document_file.write(file_bytes)
        connection = _require_database()
        _ensure_parliament_documents_table(connection)
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO parliament_documents
                (file_key, title, document_type, document_date, original_name, created_by)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                file_key,
                title.strip(),
                document_type,
                parsed_document_date,
                os.path.basename(uploaded_file.filename.replace("\\", "/"))[:255],
                identity["username"],
            ),
        )
        document_id = cursor.lastrowid
        connection.commit()
        cursor.close()
        try:
            _notify_whatsapp_subscribers(
                connection,
                "documents",
                {
                    "ar": "وثيقة برلمانية جديدة",
                    "fr": "Nouveau document parlementaire",
                },
                title.strip(),
                {
                    "ar": {
                        "session_minutes": "محضر جلسة",
                        "bill": "مشروع قانون",
                        "report": "تقرير",
                        "other": "وثيقة أخرى",
                    }.get(document_type, "وثيقة"),
                    "fr": {
                        "session_minutes": "Procès-verbal de séance",
                        "bill": "Projet de loi",
                        "report": "Rapport",
                        "other": "Autre document",
                    }.get(document_type, "Document"),
                },
                "documents.html",
            )
        except Exception:
            current_app.logger.exception(
                "Document %s was saved but WhatsApp notifications failed", document_id
            )
        return jsonify({"id": document_id}), 201
    except Exception:
        if connection is not None:
            connection.rollback()
        try:
            os.remove(file_path)
        except FileNotFoundError:
            pass
        except OSError:
            current_app.logger.exception("Unable to clean up failed parliamentary document upload")
        current_app.logger.exception("Unable to upload parliamentary document")
        return jsonify({"message": "تعذر حفظ الوثيقة البرلمانية."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.get("/documents/<int:document_id>/download")
def download_parliament_document(document_id):
    connection = None
    try:
        connection = _require_database()
        _ensure_parliament_documents_table(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT file_key, title FROM parliament_documents WHERE id = %s",
            (document_id,),
        )
        document = cursor.fetchone()
        cursor.close()
        if document is None:
            return jsonify({"message": "الوثيقة غير موجودة."}), 404
        file_path = os.path.join(PARLIAMENT_DOCUMENT_DIR, document["file_key"])
        if not os.path.isfile(file_path):
            return jsonify({"message": "ملف الوثيقة غير موجود على الخادم."}), 404
        return send_from_directory(
            PARLIAMENT_DOCUMENT_DIR,
            document["file_key"],
            as_attachment=True,
            download_name=f"{document['title']}.pdf",
            mimetype="application/pdf",
        )
    except Exception:
        current_app.logger.exception("Unable to download parliamentary document")
        return jsonify({"message": "تعذر تنزيل الوثيقة البرلمانية."}), 503
    finally:
        if connection is not None:
            connection.close()


@members_api.delete("/documents/<int:document_id>")
@_authorized_roles("admin", "editor")
def delete_parliament_document(document_id):
    if not _origin_allowed():
        return jsonify({"message": "هذا المصدر غير مسموح له بحذف الوثيقة."}), 403
    connection = None
    try:
        connection = _require_database()
        _ensure_parliament_documents_table(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT file_key FROM parliament_documents WHERE id = %s FOR UPDATE",
            (document_id,),
        )
        document = cursor.fetchone()
        if document is None:
            cursor.close()
            return jsonify({"message": "الوثيقة غير موجودة."}), 404
        cursor.execute("DELETE FROM parliament_documents WHERE id = %s", (document_id,))
        connection.commit()
        cursor.close()
        try:
            os.remove(os.path.join(PARLIAMENT_DOCUMENT_DIR, document["file_key"]))
        except FileNotFoundError:
            pass
        except OSError:
            current_app.logger.exception(
                "Document metadata deleted but stored file cleanup failed"
            )
            return jsonify({"message": "حُذفت بيانات الوثيقة لكن تعذر تنظيف ملفها من الخادم."}), 503
        return jsonify({"status": "success"})
    except Exception:
        if connection is not None:
            connection.rollback()
        current_app.logger.exception("Unable to delete parliamentary document")
        return jsonify({"message": "تعذر حذف الوثيقة البرلمانية."}), 503
    finally:
        if connection is not None:
            connection.close()


