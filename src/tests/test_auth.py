import secrets

import pytest

from mcp import db, mail
from mcp.auth.redirects import is_safe_redirect, safe_redirect_path
from mcp.auth.routes import load_reset_token, make_reset_token
from mcp.users.models import User
from tests.conftest import TEST_PASSWORD, make_user


def fresh_password():
    return secrets.token_urlsafe(12)


@pytest.mark.parametrize("target", ["/admin", "/admin/users?page=2", "/a/b#frag"])
def test_safe_redirects(target):
    assert is_safe_redirect(target)


@pytest.mark.parametrize("target", [None, "", "https://evil.example/", "//evil.example", "/\\evil.example",
                                    "\\\\evil", "javascript:alert(1)", "/ok\r\nSet-Cookie: x", "admin",
                                    "/" + "a" * 3000, 42])
def test_unsafe_redirects(target):
    assert not is_safe_redirect(target)
    assert safe_redirect_path(target) is None


@pytest.mark.parametrize("target, expected", [("/admin", "/admin"), ("/admin/users?page=2", "/admin/users?page=2"),
                                              ("/a/b#frag", "/a/b#frag"), ("/a?q=1#top", "/a?q=1#top"),
                                              ("/", "/"), ("/a?", "/a")])
def test_safe_redirect_path_rebuilds_local_path(target, expected):
    assert safe_redirect_path(target) == expected


def test_login_with_username_and_email(app, client):
    make_user()
    assert client.post("/login", data={"username": "susan", "password": TEST_PASSWORD}).status_code == 302
    client.get("/logout")
    response = client.post("/login", data={"username": "SUSAN@example.org", "password": TEST_PASSWORD})
    assert response.status_code == 302


def test_login_rejects_bad_password(app, client):
    make_user()
    response = client.post("/login", data={"username": "susan", "password": fresh_password()})
    assert response.status_code == 200
    assert b"Incorrect username/email" in response.data


def test_login_rejects_inactive_user(app, client):
    make_user(active=False)
    response = client.post("/login", data={"username": "susan", "password": TEST_PASSWORD})
    assert response.status_code == 200


def test_login_ignores_offsite_next(app, client):
    make_user(admin=True)
    response = client.post("/login?next=https://evil.example/",
                           data={"username": "susan", "password": TEST_PASSWORD})
    assert response.headers["Location"] in ("/", "/home")


def test_login_follows_local_next(app, client):
    make_user(admin=True)
    response = client.post("/login?next=/admin/users", data={"username": "susan", "password": TEST_PASSWORD})
    assert response.headers["Location"] == "/admin/users"


def test_overlong_password_is_refused_not_crashing(app, client):
    make_user()
    response = client.post("/login", data={"username": "susan", "password": "x" * 100})
    assert response.status_code == 200


def test_non_admin_gets_403(app, client):
    make_user()
    client.post("/login", data={"username": "susan", "password": TEST_PASSWORD})
    assert client.get("/admin").status_code == 403


def test_admin_dashboard_for_admin(admin_client):
    assert admin_client.get("/admin").status_code == 200


def test_register_is_disabled(app, client):
    assert client.get("/register").status_code == 302


def test_reset_token_round_trip_and_single_use(app):
    user = make_user()
    token = make_reset_token(user)
    assert load_reset_token(token) == user
    user.set_password(fresh_password())
    assert load_reset_token(token) is None
    assert load_reset_token("garbage") is None


def test_forgot_and_reset_password_flow(app, client):
    user = make_user()
    with mail.record_messages() as outbox:
        response = client.post("/user/forgot-password", data={"email": "susan@example.org"})
        assert response.status_code == 302
        assert len(outbox) == 1
    token = make_reset_token(user)
    new = fresh_password()
    response = client.post(f"/user/reset-password/{token}", data={"new_password": new, "retype_password": new})
    assert response.status_code == 302
    assert user.check_password(new)


def test_forgot_password_unknown_address_sends_nothing(app, client):
    with mail.record_messages() as outbox:
        response = client.post("/user/forgot-password", data={"email": "nobody@example.org"})
    assert response.status_code == 302
    assert outbox == []


def test_reset_password_invalid_token(app, client):
    assert client.get("/user/reset-password/not-a-token").status_code == 302


def test_change_password(app, client):
    user = make_user()
    client.post("/login", data={"username": "susan", "password": TEST_PASSWORD})
    new = fresh_password()
    response = client.post("/user/change-password", data={
        "old_password": fresh_password(), "new_password": new, "retype_password": new})
    assert response.status_code == 200
    response = client.post("/user/change-password", data={
        "old_password": TEST_PASSWORD, "new_password": new, "retype_password": new})
    assert response.status_code == 302
    assert user.check_password(new)


def test_login_page_renders(app, client):
    assert b"Sign in" in client.get("/login").data


def test_logged_in_user_skips_login_page(app, client):
    make_user()
    client.post("/login", data={"username": "susan", "password": TEST_PASSWORD})
    assert client.get("/login").status_code == 302


def test_check_password_handles_empty_and_malformed_hash(app):
    # Accounts created by the Wild Apricot sync never had a password set.
    user = User(username="synced", email="synced@example.org")
    db.session.add(user)
    db.session.commit()
    db.session.refresh(user)
    assert not user.check_password("x")
    user.password = secrets.token_hex(8)  # stored value that is not a bcrypt hash
    assert not user.check_password("x")
