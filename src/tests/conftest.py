import secrets

import pytest

from mcp import create_app, db
from mcp.config import Config
from mcp.users.models import Role, User

# Generated per test run so no credential-looking literal lives in the repository.
TEST_PASSWORD = secrets.token_urlsafe(16)


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = secrets.token_hex(32)
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SERVER_NAME = "localhost:5000"
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_SECURE = False
    MAIL_SUPPRESS_SEND = True
    MAIL_DEFAULT_SENDER = "mcp@example.org"
    WA_API_KEY = None


@pytest.fixture
def app(tmp_path):
    class Cfg(TestConfig):
        # A file, not ":memory:": the web app and the door-client app each open their own engine.
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'mcp.db'}"
        DATA_DIR = str(tmp_path)
        BADGE_TEMPLATE_DIR = str(tmp_path / "badges")

    app = create_app(Cfg)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def make_user(username="susan", email="susan@example.org", admin=False, active=True, nfc_id=None):
    user = User(username=username, email=email, first_name="Susan", last_name="Example",
                active=active, nfc_id=nfc_id)
    user.set_password(TEST_PASSWORD)
    if admin:
        role = Role.query.filter_by(name="admin").first() or Role(name="admin")
        user.roles = [role]
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def admin_client(app, client):
    make_user("admin", "admin@example.org", admin=True)
    response = client.post("/login", data={"username": "admin", "password": TEST_PASSWORD})
    assert response.status_code == 302
    return client


def bearer(token):
    """Request headers carrying a door client's API token."""
    return {"Authorization": f"Bearer {token}"}
