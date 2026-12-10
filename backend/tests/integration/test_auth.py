"""Integration tests for password auth, cookie sessions, password changes, and admin user management."""
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import SESSION_COOKIE_NAME, hash_session_token
from app.models.db_models import SessionModel
from main import app
from tests.conftest import TEST_ADMIN_PASSWORD, TEST_ADMIN_USERNAME


def test_auth_config_and_unauthenticated_me(anon_client):
    cfg = anon_client.get("/api/v1/auth/config")
    assert cfg.status_code == 200
    assert cfg.json() == {"allow_registration": True, "allow_user_uploads": True}

    me = anon_client.get("/api/v1/auth/me")
    assert me.status_code == 401
    assert me.json()["detail"]["code"] == "UNAUTHENTICATED"


def test_register_duplicate_and_registration_disabled(anon_client, monkeypatch):
    res = anon_client.post(
        "/api/v1/auth/register",
        json={
            "username": "Alice.Smith@uni.edu",
            "password": "alice-password-123",
            "display_name": "Alice Smith",
            "remember_session": True,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["username"] == "alice.smith@uni.edu"
    assert data["role"] == "user"
    assert data["initials"] == "AS"
    assert SESSION_COOKIE_NAME in anon_client.cookies
    assert "Max-Age=" in res.headers.get("set-cookie", "")

    me = anon_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user_id"] == data["user_id"]

    # Duplicate username -> 409
    dup = anon_client.post(
        "/api/v1/auth/register",
        json={"username": "ALICE.SMITH@UNI.EDU", "password": "another-password-123"},
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "USERNAME_TAKEN"

    # Disabled registration -> 403
    monkeypatch.setenv("ALLOW_REGISTRATION", "0")
    cfg = anon_client.get("/api/v1/auth/config")
    assert cfg.json()["allow_registration"] is False
    closed = anon_client.post(
        "/api/v1/auth/register",
        json={"username": "newbie_reg_off", "password": "password-123"},
    )
    assert closed.status_code == 403
    assert closed.json()["detail"]["code"] == "REGISTRATION_DISABLED"


def test_login_logout_and_rate_limit(anon_client, make_user_client):
    make_user_client("bob_rate", "bob-password-123")

    # Wrong password -> 401; after 10 failures -> 429
    for _ in range(10):
        bad = anon_client.post(
            "/api/v1/auth/login",
            json={"identifier": "bob_rate", "password": "wrong-password"},
        )
        assert bad.status_code == 401
        assert bad.json()["detail"]["code"] == "INVALID_CREDENTIALS"

    locked = anon_client.post(
        "/api/v1/auth/login",
        json={"identifier": "bob_rate", "password": "bob-password-123"},
    )
    assert locked.status_code == 429
    assert locked.json()["detail"]["code"] == "TOO_MANY_ATTEMPTS"

    # Non-remembered login succeeds and omits Max-Age
    fresh = TestClient(app)
    ok = fresh.post(
        "/api/v1/auth/login",
        json={"identifier": TEST_ADMIN_USERNAME, "password": TEST_ADMIN_PASSWORD, "remember_session": False},
    )
    assert ok.status_code == 200
    assert ok.json()["role"] == "admin"
    assert "Max-Age=" not in ok.headers.get("set-cookie", "")

    out = fresh.post("/api/v1/auth/logout")
    assert out.status_code == 204
    assert fresh.get("/api/v1/auth/me").status_code == 401


def test_expired_session_is_rejected(anon_client):
    res = anon_client.post(
        "/api/v1/auth/login",
        json={"identifier": TEST_ADMIN_USERNAME, "password": TEST_ADMIN_PASSWORD},
    )
    assert res.status_code == 200
    raw_token = anon_client.cookies.get(SESSION_COOKIE_NAME)
    assert raw_token

    db = SessionLocal()
    try:
        sess = db.query(SessionModel).filter(SessionModel.id == hash_session_token(raw_token)).one()
        sess.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
    finally:
        db.close()

    assert anon_client.get("/api/v1/auth/me").status_code == 401


def test_change_password_revokes_other_sessions(make_user_client):
    c1 = make_user_client("pw_owner", "old-pass-123")
    c2 = TestClient(app)
    assert (
        c2.post("/api/v1/auth/login", json={"identifier": "pw_owner", "password": "old-pass-123"}).status_code
        == 200
    )

    bad = c1.post(
        "/api/v1/auth/change-password",
        json={"current_password": "wrong", "new_password": "new-pass-456"},
    )
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "INVALID_CURRENT_PASSWORD"

    ok = c1.post(
        "/api/v1/auth/change-password",
        json={"current_password": "old-pass-123", "new_password": "new-pass-456"},
    )
    assert ok.status_code == 204

    # Current session remains active; other session is revoked immediately.
    assert c1.get("/api/v1/auth/me").status_code == 200
    assert c2.get("/api/v1/auth/me").status_code == 401


def test_admin_user_management_and_self_protection(client, make_user_client):
    regular = make_user_client("regular_u", "regular-pass-123")
    assert regular.get("/api/v1/users").status_code == 403

    created = client.post(
        "/api/v1/users",
        json={
            "username": "ta_helper",
            "password": "helper-pass-123",
            "display_name": "TA Helper",
            "role": "user",
        },
    )
    assert created.status_code == 201, created.text
    ta_id = created.json()["user_id"]

    # TA logs in, then admin disables TA -> TA session immediately fails
    ta_client = TestClient(app)
    assert (
        ta_client.post("/api/v1/auth/login", json={"identifier": "ta_helper", "password": "helper-pass-123"}).status_code
        == 200
    )
    assert client.patch(f"/api/v1/users/{ta_id}", json={"is_active": False}).status_code == 200
    assert ta_client.get("/api/v1/auth/me").status_code == 401
    assert (
        ta_client.post("/api/v1/auth/login", json={"identifier": "ta_helper", "password": "helper-pass-123"}).status_code
        == 403
    )

    # Admin self-lockout checks
    me_id = client.get("/api/v1/auth/me").json()["user_id"]
    assert client.patch(f"/api/v1/users/{me_id}", json={"is_active": False}).status_code == 400
    assert client.patch(f"/api/v1/users/{me_id}", json={"role": "user"}).status_code == 400
    assert client.delete(f"/api/v1/users/{me_id}").status_code == 400

    # Delete TA account
    assert client.delete(f"/api/v1/users/{ta_id}").status_code == 204
    listed_ids = [u["user_id"] for u in client.get("/api/v1/users").json()["items"]]
    assert ta_id not in listed_ids


def test_self_delete_account(client, make_user_client):
    # Last active admin cannot remove themselves
    last_admin_res = client.request(
        "DELETE",
        "/api/v1/auth/me",
        json={"password": "test-admin-pass-123"},
    )
    assert last_admin_res.status_code == 400
    assert last_admin_res.json()["detail"]["code"] == "CANNOT_DELETE_LAST_ADMIN"

    # Regular user registers/logs in
    user_client = make_user_client("self_delete_user", "delete-me-123")
    user_id = user_client.get("/api/v1/auth/me").json()["user_id"]

    # Wrong password is rejected and account stays intact
    wrong = user_client.request("DELETE", "/api/v1/auth/me", json={"password": "wrong-password"})
    assert wrong.status_code == 400
    assert wrong.json()["detail"]["code"] == "INVALID_CURRENT_PASSWORD"
    assert user_client.get("/api/v1/auth/me").status_code == 200

    # Correct password permanently deletes the user and clears session
    ok = user_client.request("DELETE", "/api/v1/auth/me", json={"password": "delete-me-123"})
    assert ok.status_code == 204
    assert user_client.get("/api/v1/auth/me").status_code == 401
    assert (
        user_client.post(
            "/api/v1/auth/login",
            json={"identifier": "self_delete_user", "password": "delete-me-123"},
        ).status_code
        == 401
    )

    # Admin user list no longer contains the deleted user
    listed_ids = [u["user_id"] for u in client.get("/api/v1/users").json()["items"]]
    assert user_id not in listed_ids
