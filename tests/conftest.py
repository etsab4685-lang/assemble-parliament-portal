import os


os.environ["APP_SECRET_KEY"] = "test-only-secret-key-not-for-production"
os.environ["PARLIAMENT_ALLOWED_ORIGINS"] = "https://app.example.test"


import pytest


@pytest.fixture
def client(monkeypatch):
    from face_auth_service import app
    import parliament_members

    def test_session_identity(token):
        try:
            return parliament_members._serializer().loads(token, max_age=43200), None
        except Exception:
            return None, 401

    monkeypatch.setattr(parliament_members, "_session_identity", test_session_identity)
    app.config["TESTING"] = True
    return app.test_client()
