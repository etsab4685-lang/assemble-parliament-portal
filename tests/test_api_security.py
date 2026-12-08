import base64
import io

import cv2
import numpy as np
import pytest
from werkzeug.security import generate_password_hash

import face_auth_service
import parliament_auth
import parliament_documents
import parliament_members


class LoginCursor:
    def __init__(self, account):
        self.account = account
        self.executed = []

    def execute(self, query, params):
        self.executed.append((query, params))

    def fetchone(self):
        return self.account

    def close(self):
        pass


class SessionCursor:
    def __init__(self, rows):
        self.rows = iter(rows)
        self.rowcount = 1
        self.executed = []

    def execute(self, query, params):
        self.executed.append((query, params))

    def fetchone(self):
        return next(self.rows, None)

    def close(self):
        pass


class RetentionCursor:
    rowcount = 3

    def __init__(self):
        self.executed = []
        self.closed = False

    def execute(self, query, params):
        self.executed.append((query, params))

    def close(self):
        self.closed = True


class FaceDataCursor:
    def __init__(self, profile=None, pending_vote=False):
        self.profile = profile or {"full_name": "Member Name"}
        self.pending_vote = pending_vote
        self.rowcount = 1
        self.executed = []
        self.closed = False

    def execute(self, query, params):
        self.executed.append((query, params))

    def fetchone(self):
        if any("SELECT profile" in query for query, _ in self.executed):
            return {"profile": self.profile}
        if any("SELECT name FROM parliament_members" in query for query, _ in self.executed):
            return {"name": "Member Name"}
        return None

    def fetchall(self):
        if any("SELECT request_id, profile" in query for query, _ in self.executed):
            pending = {"full_name": "Member Name"}
            if self.pending_vote:
                pending["pending_vote"] = {"vote_id": 5}
            return [{"request_id": "req_" + "a" * 32, "profile": pending}]
        return []

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor
        self.committed = False
        self.closed = False
        self.rolled_back = False

    def cursor(self, **kwargs):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class UploadCursor:
    with_rows = False
    lastrowid = 23

    def execute(self, query, params):
        self.query = query
        self.params = params

    def close(self):
        pass


class FullSeatFaceCursor:
    def __init__(self):
        self.executed = []
        self.query = ""

    def execute(self, query, params=None):
        self.query = query
        self.executed.append((query, params))

    def fetchall(self):
        if "SELECT id FROM parliament_members WHERE name" in self.query:
            return []
        if "SELECT district FROM parliament_members" in self.query:
            return [("واداي",)] * parliament_members.MEMBER_SEAT_LIMITS["واداي"]
        return []

    def close(self):
        pass


def _token(identity):
    return parliament_members._serializer().dumps({
        **identity,
        "sid": identity.get("sid", "test-session"),
    })


def test_cors_allows_configured_origin_only(client):
    allowed = client.options(
        "/auth/login",
        headers={
            "Origin": "https://app.example.test",
            "Access-Control-Request-Method": "POST",
        },
    )
    rejected = client.options(
        "/auth/login",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert allowed.headers["Access-Control-Allow-Origin"] == "https://app.example.test"
    assert "Access-Control-Allow-Origin" not in rejected.headers
    assert client.post(
        "/auth/login",
        json={"username": "admin", "password": "irrelevant"},
        headers={"Origin": "https://untrusted.example"},
    ).status_code == 403


def test_cors_rejects_wildcard_configuration(monkeypatch):
    monkeypatch.setenv("PARLIAMENT_ALLOWED_ORIGINS", "*")

    with pytest.raises(RuntimeError, match="must not contain"):
        parliament_members._allowed_origins()


def test_health_endpoint_reports_database_status(client, monkeypatch):
    connection = FakeConnection(LoginCursor(None))
    monkeypatch.setattr(face_auth_service, "get_connection", lambda: connection)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json == {"status": "ok", "database": "ok"}
    assert connection.closed


def test_login_returns_signed_token_for_valid_credentials(client, monkeypatch):
    account = {
        "username": "member",
        "role": "member",
        "member_id": 42,
        "password_hash": generate_password_hash("correct-password"),
    }
    connection = FakeConnection(LoginCursor(account))
    monkeypatch.setattr(parliament_auth, "_require_database", lambda: connection)
    monkeypatch.setattr(parliament_auth, "_ensure_voting_tables", lambda _: None)
    monkeypatch.setattr(parliament_auth, "_login_throttle_state", lambda *args: False)
    monkeypatch.setattr(parliament_auth, "_clear_login_failures", lambda *args: None)
    monkeypatch.setattr(
        parliament_auth,
        "_create_auth_session",
        lambda _, identity: _token(identity),
    )

    response = client.post(
        "/auth/login",
        json={"username": "member", "password": "correct-password"},
    )

    assert response.status_code == 200
    assert response.json["role"] == "member"
    assert parliament_members._serializer().loads(response.json["token"])["username"] == "member"
    assert connection.closed


def test_login_rejects_bad_password(client, monkeypatch):
    connection = FakeConnection(LoginCursor({
        "username": "member",
        "role": "member",
        "password_hash": generate_password_hash("correct-password"),
    }))
    monkeypatch.setattr(parliament_auth, "_require_database", lambda: connection)
    monkeypatch.setattr(parliament_auth, "_ensure_voting_tables", lambda _: None)
    monkeypatch.setattr(parliament_auth, "_login_throttle_state", lambda *args: False)
    monkeypatch.setattr(parliament_auth, "_record_login_failure", lambda *args: None)

    response = client.post(
        "/auth/login",
        json={"username": "member", "password": "wrong-password"},
    )

    assert response.status_code == 401


def test_login_rejects_non_object_payload(client):
    response = client.post("/auth/login", json=["admin", "password"])

    assert response.status_code == 400


def test_login_rate_limit_rejects_before_account_query(client, monkeypatch):
    connection = FakeConnection(LoginCursor(None))
    monkeypatch.setattr(parliament_auth, "_require_database", lambda: connection)
    monkeypatch.setattr(parliament_auth, "_ensure_voting_tables", lambda _: None)
    monkeypatch.setattr(parliament_auth, "_login_throttle_state", lambda *args: True)

    response = client.post(
        "/auth/login",
        json={"username": "member", "password": "irrelevant"},
    )

    assert response.status_code == 429
    assert connection.committed
    assert connection.fake_cursor.executed == []


def test_admin_password_login_requires_email_challenge(client, monkeypatch):
    account = {
        "username": "admin",
        "role": "admin",
        "password_hash": generate_password_hash("correct-password"),
    }
    connection = FakeConnection(LoginCursor(account))
    monkeypatch.setattr(parliament_auth, "_require_database", lambda: connection)
    monkeypatch.setattr(parliament_auth, "_ensure_voting_tables", lambda _: None)
    monkeypatch.setattr(parliament_auth, "_login_throttle_state", lambda *args: False)
    monkeypatch.setattr(parliament_auth, "_record_login_failure", lambda *args: None)
    monkeypatch.setattr(
        parliament_auth,
        "_create_staff_challenge",
        lambda *args: "test-challenge",
    )

    response = client.post(
        "/auth/login",
        json={"username": "admin", "password": "correct-password"},
    )

    assert response.status_code == 200
    assert response.json["requiresTwoFactor"] is True
    assert response.json["challengeId"] == "test-challenge"
    assert "token" not in response.json


def test_email_two_factor_consumes_challenge_and_creates_session(client, monkeypatch):
    challenge_id = "00000000-0000-0000-0000-000000000001"
    code = "123456"
    challenge = {
        "username": "admin",
        "role": "admin",
        "code_hash": parliament_auth._challenge_hash(challenge_id, code),
        "attempts": 0,
        "is_valid": 1,
    }
    cursor = SessionCursor([challenge])
    connection = FakeConnection(cursor)
    monkeypatch.setattr(parliament_auth, "_require_database", lambda: connection)
    monkeypatch.setattr(parliament_auth, "_ensure_voting_tables", lambda _: None)
    monkeypatch.setattr(parliament_auth, "_clear_login_failures", lambda *args: None)
    monkeypatch.setattr(
        parliament_auth,
        "_create_auth_session",
        lambda _, identity: _token({**identity, "sid": "test-session"}),
    )

    response = client.post(
        "/auth/verify-two-factor",
        json={"challengeId": challenge_id, "code": code},
    )

    assert response.status_code == 200
    assert response.json["role"] == "admin"
    assert parliament_members._serializer().loads(response.json["token"])["sid"] == "test-session"
    assert any("consumed_at = NOW()" in query for query, _ in cursor.executed)
    assert connection.committed


def test_email_two_factor_rejects_bad_code_and_increments_attempts(client, monkeypatch):
    challenge_id = "00000000-0000-0000-0000-000000000001"
    challenge = {
        "username": "admin",
        "role": "admin",
        "code_hash": parliament_auth._challenge_hash(challenge_id, "123456"),
        "attempts": 0,
        "is_valid": 1,
    }
    cursor = SessionCursor([challenge])
    connection = FakeConnection(cursor)
    monkeypatch.setattr(parliament_auth, "_require_database", lambda: connection)
    monkeypatch.setattr(parliament_auth, "_ensure_voting_tables", lambda _: None)

    response = client.post(
        "/auth/verify-two-factor",
        json={"challengeId": challenge_id, "code": "000000"},
    )

    assert response.status_code == 401
    assert any("attempts = attempts + 1" in query for query, _ in cursor.executed)
    assert connection.committed


def test_logout_all_revokes_sessions_for_current_account(client, monkeypatch):
    token = _token({
        "username": "member",
        "role": "member",
        "member_id": 42,
        "auth_method": "password",
    })
    cursor = SessionCursor([])
    connection = FakeConnection(cursor)
    monkeypatch.setattr(parliament_members, "_require_database", lambda: connection)
    monkeypatch.setattr(parliament_auth, "_require_database", lambda: connection)

    response = client.post(
        "/auth/logout-all",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert any("UPDATE parliament_auth_sessions" in query for query, _ in cursor.executed)
    assert connection.committed


def test_session_validation_checks_server_session_and_active_account(monkeypatch):
    identity = {
        "username": "admin",
        "role": "admin",
        "sid": "active-session",
        "auth_method": "password",
    }
    cursor = SessionCursor([
        {
            "username": "admin",
            "role": "admin",
            "member_id": None,
            "auth_method": "password",
        },
        {"active": 1},
    ])
    connection = FakeConnection(cursor)
    monkeypatch.setattr(parliament_members, "_require_database", lambda: connection)
    monkeypatch.setenv("PARLIAMENT_SESSION_IDLE_MINUTES", "120")
    token = _token(identity)

    from flask import g

    with face_auth_service.app.test_request_context("/auth/verify"):
        result, status = parliament_members._session_identity(token)
        assert result["username"] == "admin"
        assert status is None
        assert g.parliament_identity == identity

    assert connection.committed
    assert any("last_activity_at = NOW()" in query for query, _ in cursor.executed)


def test_member_face_session_requires_active_face_descriptor(monkeypatch):
    identity = {
        "username": "Member Name",
        "role": "member",
        "member_id": 42,
        "sid": "face-session",
        "auth_method": "face",
    }
    cursor = SessionCursor([
        {
            "username": "Member Name",
            "role": "member",
            "member_id": 42,
            "auth_method": "face",
        },
        None,
    ])
    connection = FakeConnection(cursor)
    monkeypatch.setattr(parliament_members, "_require_database", lambda: connection)
    token = _token(identity)

    with face_auth_service.app.test_request_context("/auth/verify"):
        result, status = parliament_members._session_identity(token)

    assert result is None
    assert status == 401
    assert any("parliament_user_accounts" in query for query, _ in cursor.executed)


def test_retry_of_same_vote_returns_original_recorded_result(monkeypatch):
    from datetime import datetime, timezone

    cast_at = datetime(2026, 11, 14, 12, 0, tzinfo=timezone.utc)
    cursor = SessionCursor([{"choice": "yes", "cast_at": cast_at}])
    with face_auth_service.app.test_request_context("/votes/9/cast"):
        response, status = face_auth_service._existing_ballot_response(
            cursor,
            9,
            42,
            "yes",
        )

    assert status == 200
    assert response.get_json()["alreadyRecorded"] is True
    assert response.get_json()["castAt"] == cast_at.isoformat()


def test_retry_of_vote_with_different_choice_conflicts():
    cursor = SessionCursor([{"choice": "no", "cast_at": "2026-11-14T12:00:00"}])
    with face_auth_service.app.test_request_context("/votes/9/cast"):
        response = face_auth_service._existing_ballot_response(
            cursor,
            9,
            42,
            "yes",
        )

    assert response is None


@pytest.mark.parametrize(
    ("path", "method", "role", "expected_status"),
    [
        ("/votes/manage", "get", None, 401),
        ("/votes/manage", "get", "employee", 403),
        ("/votes/1/cast", "post", "employee", 403),
    ],
)
def test_vote_and_management_routes_enforce_roles(
    client, path, method, role, expected_status
):
    headers = {}
    if role:
        headers["Authorization"] = f"Bearer {_token({'username': 'person', 'role': role})}"

    response = getattr(client, method)(
        path,
        json={"choice": "yes", "image": "data:image/jpeg;base64,AA=="},
        headers=headers,
    )

    assert response.status_code == expected_status


def test_vote_rejects_invalid_choice_before_database_access(client, monkeypatch):
    monkeypatch.setattr(
        face_auth_service,
        "_request_identity",
        lambda: {"username": "member", "role": "member", "member_id": 7},
    )

    response = client.post("/votes/1/cast", json={"choice": "maybe", "image": "data:image/jpeg;base64,AA=="})

    assert response.status_code == 400


@pytest.mark.parametrize(
    "path",
    ["/get_admin_logs", "/download_admin_logs", "/add_primitive"],
)
@pytest.mark.parametrize(
    ("role", "expected_status"),
    [(None, 401), ("editor", 403)],
)
def test_face_administration_routes_require_admin_role(
    client, path, role, expected_status
):
    headers = {}
    if role:
        headers["Authorization"] = f"Bearer {_token({'username': 'person', 'role': role})}"

    response = client.get(path, headers=headers) if path != "/add_primitive" else client.post(
        path, headers=headers, json={}
    )

    assert response.status_code == expected_status


@pytest.mark.parametrize(
    ("method", "path", "role"),
    [
        ("post", "/sessions", "employee"),
        ("delete", "/sessions/1", "employee"),
        ("post", "/polls", "employee"),
        ("delete", "/polls/1", "employee"),
        ("post", "/bills", "employee"),
        ("delete", "/bills/1", "employee"),
        ("put", "/citizen-proposals/1", "employee"),
        ("post", "/votes", "employee"),
        ("delete", "/votes/1", "employee"),
        ("get", "/messages/manage", "editor"),
        ("post", "/members", "employee"),
        ("post", "/members/import", "employee"),
        ("delete", "/members/1", "employee"),
        ("post", "/documents", "employee"),
        ("delete", "/documents/1", "employee"),
        ("get", "/get_pending_requests", "editor"),
        ("get", "/member-seat-capacities", "employee"),
        ("post", "/reject_all_requests", "editor"),
    ],
)
def test_sensitive_management_routes_reject_insufficient_roles(client, method, path, role):
    headers = {
        "Authorization": f"Bearer {_token({'username': 'person', 'role': role})}"
    }

    response = getattr(client, method)(path, headers=headers)

    assert response.status_code == 403


def test_primitive_face_upload_requires_consent_and_is_encrypted(
    client, monkeypatch, tmp_path
):
    token = _token({"username": "admin", "role": "admin"})
    monkeypatch.setattr(face_auth_service, "PRIMITIVE_DIR", str(tmp_path))
    monkeypatch.setattr(
        face_auth_service.face_recognition,
        "face_encodings",
        lambda _: [np.zeros(1)],
    )
    success, encoded_image = cv2.imencode(
        ".jpg", np.zeros((32, 32, 3), dtype=np.uint8)
    )
    assert success
    image = "data:image/jpeg;base64," + base64.b64encode(encoded_image).decode()

    rejected = client.post(
        "/add_primitive",
        headers={"Authorization": f"Bearer {token}"},
        json={"image": image},
    )
    accepted = client.post(
        "/add_primitive",
        headers={"Authorization": f"Bearer {token}"},
        json={"image": image, "consent": True},
    )

    files = list(tmp_path.glob("*.enc"))
    assert rejected.status_code == 400
    assert accepted.status_code == 200
    assert len(files) == 1
    assert face_auth_service.cipher_suite.decrypt(files[0].read_bytes()) == encoded_image.tobytes()


def test_enrollment_cancellation_deletes_pending_image_and_profile(
    client, monkeypatch
):
    cursor = FaceDataCursor(profile={"full_name": "Member Name"})
    connection = FakeConnection(cursor)
    monkeypatch.setattr(face_auth_service, "_require_database", lambda: connection)
    monkeypatch.setattr(face_auth_service, "_ensure_voting_tables", lambda _: None)
    monkeypatch.setattr(face_auth_service, "log_admin_action", lambda *args: None)

    response = client.delete(f"/face-enrollment-requests/req_{'a' * 32}")

    assert response.status_code == 200
    assert connection.committed
    assert any("DELETE FROM parliament_face_enrollment_requests" in query for query, _ in cursor.executed)


def test_face_enrollment_rejects_a_full_state_before_creating_member(monkeypatch):
    cursor = FullSeatFaceCursor()
    connection = FakeConnection(cursor)
    monkeypatch.setattr(face_auth_service, "_require_database", lambda: connection)
    monkeypatch.setattr(face_auth_service, "_ensure_voting_tables", lambda _: None)

    with pytest.raises(parliament_members.MemberSeatLimitError):
        face_auth_service.save_user_face_to_db(
            "New member",
            [0.1],
            b"face image",
            profile={"district": "واداي"},
            allow_create_member=True,
        )

    assert connection.rolled_back
    assert not any(
        "INSERT INTO parliament_members" in query
        for query, _ in cursor.executed
    )


def test_enrollment_cancellation_does_not_cancel_pending_vote(client, monkeypatch):
    cursor = FaceDataCursor(
        profile={"full_name": "Member Name", "pending_vote": {"vote_id": 5}}
    )
    connection = FakeConnection(cursor)
    monkeypatch.setattr(face_auth_service, "_require_database", lambda: connection)
    monkeypatch.setattr(face_auth_service, "_ensure_voting_tables", lambda _: None)

    response = client.delete(f"/face-enrollment-requests/req_{'a' * 32}")

    assert response.status_code == 409
    assert not connection.committed


def test_member_can_delete_own_face_data_and_pending_vote_image(client, monkeypatch):
    cursor = FaceDataCursor(pending_vote=True)
    connection = FakeConnection(cursor)
    monkeypatch.setattr(face_auth_service, "_require_database", lambda: connection)
    monkeypatch.setattr(face_auth_service, "_ensure_voting_tables", lambda _: None)
    monkeypatch.setattr(face_auth_service, "log_admin_action", lambda *args: None)
    token = _token({"username": "member", "role": "member", "member_id": 42})

    response = client.delete(
        "/account/face-data",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json["deleted"]["faceDescriptors"] == 1
    assert response.json["deleted"]["faceImages"] == 1
    assert response.json["deleted"]["pendingEnrollments"] == 1
    assert any(
        "DELETE FROM parliament_face_enrollment_requests" in query
        for query, _ in cursor.executed
    )
    assert connection.committed


def test_only_member_accounts_can_delete_face_data(client):
    token = _token({"username": "editor", "role": "editor"})

    response = client.delete(
        "/account/face-data",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


def test_retention_cleanup_removes_requests_older_than_30_days(monkeypatch):
    cursor = RetentionCursor()
    connection = FakeConnection(cursor)
    monkeypatch.setattr(face_auth_service, "_require_database", lambda: connection)
    monkeypatch.setattr(face_auth_service, "_ensure_voting_tables", lambda _: None)

    face_auth_service._purge_expired_face_requests()

    query, params = cursor.executed[0]
    assert "DATE_SUB(NOW(), INTERVAL %s DAY)" in query
    assert params == (30,)
    assert connection.committed
    assert connection.closed


def test_document_upload_rejects_invalid_pdf(client, monkeypatch):
    token = _token({"username": "editor", "role": "editor"})
    monkeypatch.setattr(
        parliament_documents,
        "_require_database",
        lambda: pytest.fail("invalid upload must not access the database"),
    )

    response = client.post(
        "/documents",
        headers={"Authorization": f"Bearer {token}"},
        data={
            "title": "Session minutes",
            "type": "session_minutes",
            "document": (io.BytesIO(b"not a PDF"), "minutes.pdf"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400


def test_document_upload_saves_valid_pdf(client, monkeypatch, tmp_path):
    token = _token({"username": "editor", "role": "editor"})
    connection = FakeConnection(UploadCursor())
    monkeypatch.setattr(parliament_documents, "PARLIAMENT_DOCUMENT_DIR", str(tmp_path))
    monkeypatch.setattr(parliament_documents, "_require_database", lambda: connection)
    monkeypatch.setattr(parliament_documents, "_ensure_parliament_documents_table", lambda _: None)
    monkeypatch.setattr(parliament_documents, "_notify_whatsapp_subscribers", lambda *args: None)

    response = client.post(
        "/documents",
        headers={"Authorization": f"Bearer {token}"},
        data={
            "title": "Session minutes",
            "type": "session_minutes",
            "document": (io.BytesIO(b"%PDF-1.4\nvalid test document"), "minutes.pdf"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 201
    assert response.json == {"id": 23}
    assert len(list(tmp_path.glob("*.pdf"))) == 1
    assert connection.committed
    assert connection.closed
