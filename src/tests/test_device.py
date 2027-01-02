"""Door-client API: token authentication, and CSRF protection kept on every browser view."""
import base64
import hashlib
import json

import pytest
from simple_websocket import ConnectionClosed
from sqlalchemy.exc import IntegrityError

from mcp import cli, create_app, db
from mcp.clients.models import API_TOKEN_SALT, API_TOKEN_SCRYPT, Client, api_token_digest
from mcp.clients.protocol import bearer_token
from mcp.device import DeviceDispatcher, is_device_path
from mcp.device.auth import client_for_authorization
from mcp.device.routes import record_log, serve_client_socket, verify_for_client
from mcp.groups.models import Group
from mcp.logs.models import Log
from tests.conftest import TEST_PASSWORD, TestConfig, bearer, make_user

VALID_TOKEN = "A" * 43


def _client(client_id=7, name="Front door"):
    door = Client(client_id=client_id, name=name)
    token = door.issue_api_token()
    db.session.add(door)
    db.session.commit()
    return door, token


@pytest.mark.parametrize("path", ["/api/clients/7/verify/AB", "/api/clients/7/deauthorize", "/clients/socket"])
def test_device_paths(path):
    assert is_device_path(path)


@pytest.mark.parametrize("path", ["/", "/login", "/admin/clients", "/api/users", "/api/logs/", "/api/client/7",
                                  "/clients", "/api/groups"])
def test_browser_paths(path):
    assert not is_device_path(path)


def test_dispatcher_routes_by_path():
    def web(_environ, _start_response):
        return [b"web"]

    def device(_environ, _start_response):
        return [b"device"]

    dispatcher = DeviceDispatcher(web, device)
    assert dispatcher({"PATH_INFO": "/clients/socket"}, None) == [b"device"]
    assert dispatcher({"PATH_INFO": "/login"}, None) == [b"web"]
    assert dispatcher({}, None) == [b"web"]


def test_bearer_token_parsing():
    assert bearer_token(f"Bearer {VALID_TOKEN}") == VALID_TOKEN
    assert bearer_token(f"Bearer  {VALID_TOKEN} ") == VALID_TOKEN
    for bad in (None, 7, "", VALID_TOKEN, f"Basic {VALID_TOKEN}", f"bearer {VALID_TOKEN}", "Bearer short",
                "Bearer " + "A" * 129, f"Bearer {VALID_TOKEN[:-1]}!", f"Bearer {VALID_TOKEN} x"):
        assert bearer_token(bad) is None


def test_token_digest_is_a_stable_scrypt_digest():
    digest = api_token_digest(VALID_TOKEN)
    assert digest == api_token_digest(VALID_TOKEN)
    assert len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest)
    assert digest == hashlib.scrypt(VALID_TOKEN.encode("ascii"), salt=API_TOKEN_SALT, **API_TOKEN_SCRYPT).hex()
    assert digest != api_token_digest(VALID_TOKEN[:-1] + "B")


def test_issued_tokens_are_unique_and_stored_as_digest(app):
    door, token = _client()
    assert bearer_token(f"Bearer {token}") == token
    assert door.api_token_digest == api_token_digest(token)
    assert token not in door.api_token_digest
    second = door.issue_api_token()
    assert second != token
    db.session.commit()
    assert client_for_authorization(f"Bearer {token}") is None
    assert client_for_authorization(f"Bearer {second}") is door


@pytest.mark.parametrize("path", ["/api/clients/7/verify/AB12", "/api/clients/7/deauthorize", "/clients/socket"])
def test_requests_without_valid_token_are_refused(app, client, path):
    _client()
    # The websocket route only matches an upgrade request, so every request here asks for one.
    upgrade = {"Connection": "Upgrade", "Upgrade": "websocket", "Sec-WebSocket-Version": "13",
               "Sec-WebSocket-Key": base64.b64encode(b"the sample nonce").decode()} if path == "/clients/socket" else {}
    for headers in ({}, bearer(VALID_TOKEN), {"Authorization": "Basic dXNlcjpwYXNz"}):
        response = client.get(path, headers={**upgrade, **headers})
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"].startswith("Bearer")
    assert Log.query.count() == 0


def test_session_cookie_does_not_authorise_a_door_client(app, admin_client):
    _client()
    response = admin_client.get("/api/clients/7/verify/AB12")
    assert response.status_code == 401


def test_token_only_works_for_its_own_client(app, client):
    _client()
    _other, other_token = _client(8, "Back door")
    response = client.get("/api/clients/7/verify/AB12", headers=bearer(other_token))
    assert response.status_code == 403
    assert client.get("/api/clients/7/deauthorize", headers=bearer(other_token)).status_code == 403
    assert Log.query.count() == 0


def test_socket_verify_is_bound_to_its_client(app):
    door, _token = _client()
    group = Group(name="Members")
    door.groups = [group]
    member = make_user(nfc_id="AB12")
    group.add_user(member)
    db.session.commit()
    verify = verify_for_client(7)
    # Another door's id is refused without a lookup, even for a badge that opens door 7.
    assert verify(8, "AB12") is False
    assert Log.query.count() == 0
    assert verify(7, "AB12") is True
    assert Log.query.count() == 1


def test_device_app_has_no_session(app):
    assert app.device_app.config["SECRET_KEY"] is None
    assert app.config["SECRET_KEY"]


def test_socket_log_entries_are_validated_and_stored(app):
    _client()
    assert record_log({"log_level": "warning", "log_type": "Client", "event_type": "Tamper",
                       "details": "door forced", "key_id": "AB"}) is True
    stored = Log.query.one()
    assert stored.event_type == "Tamper"
    assert stored.key_id == "AB"
    for bad in (None, "text", {"log_level": "nope"}, {"log_level": "INFO", "log_type": "Client",
                                                       "event_type": "Boot", "source_user_id": "7"}):
        assert record_log(bad) is False
    assert Log.query.count() == 1


def test_csrf_protects_browser_views_and_the_device_app(tmp_path):
    class CsrfConfig(TestConfig):
        WTF_CSRF_ENABLED = True
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'csrf.db'}"
        DATA_DIR = str(tmp_path)

    csrf_app = create_app(CsrfConfig)
    with csrf_app.app_context():
        db.create_all()
        _door, token = _client()
        http = csrf_app.test_client()
        # A browser form without a CSRF token is refused ...
        assert http.post("/login", data={"username": "x", "password": TEST_PASSWORD}).status_code == 400
        assert http.post("/user/forgot-password", data={"email": "a@example.org"}).status_code == 400
        # ... and so is a state-changing request to the device app, even with a valid API token.
        # The device app has no such route of its own, so the check is shown on one added here.
        csrf_app.device_app.add_url_rule("/api/clients/7/probe", "probe", lambda: "changed",
                                         methods=["GET", "POST", "PUT", "DELETE"])
        for method in (http.post, http.put, http.delete):
            assert method("/api/clients/7/probe", headers=bearer(token)).status_code == 400
        assert http.get("/api/clients/7/probe", headers=bearer(token)).status_code == 200
        # Badge checks are GETs and keep working with the token.
        assert http.get("/api/clients/7/verify/AB12", headers=bearer(token)).status_code == 200
        assert Log.query.count() == 1
        db.session.remove()
        db.drop_all()


def test_admin_issues_token(app, admin_client):
    door, old_token = _client()
    response = admin_client.post(f"/admin/client/{door.id}/token")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    db.session.refresh(door)
    assert old_token.encode() not in response.data
    assert client_for_authorization(f"Bearer {old_token}") is None
    page = response.get_data(as_text=True)
    new_tokens = [word for word in page.replace("<", " ").replace(">", " ").split()
                  if bearer_token(f"Bearer {word}") and client_for_authorization(f"Bearer {word}") is not None]
    assert len(new_tokens) == 1
    assert admin_client.post("/admin/client/9999/token").status_code == 404
    assert admin_client.get(f"/admin/client/{door.id}").status_code == 200


def test_token_issuance_requires_admin(app, client):
    door, token = _client()
    response = client.post(f"/admin/client/{door.id}/token")
    assert response.status_code in (302, 401, 403)
    db.session.refresh(door)
    assert door.api_token_digest == api_token_digest(token)


def test_cli_issues_token(app):
    cli.register(app)
    door, old_token = _client()
    runner = app.test_cli_runner()
    result = runner.invoke(args=["clients", "issue-token", "7"])
    assert result.exit_code == 0, result.output
    token = result.output.strip()
    db.session.refresh(door)
    assert door.api_token_digest == api_token_digest(token)
    assert token != old_token
    result = runner.invoke(args=["clients", "issue-token", "99"])
    assert result.exit_code != 0


def test_cli_adds_client(app):
    cli.register(app)
    runner = app.test_cli_runner()
    result = runner.invoke(args=["clients", "add", "Laser room", "12", "--description", "Laser cutter"])
    assert result.exit_code == 0, result.output
    door = client_for_authorization(f"Bearer {result.output.strip()}")
    assert door is not None
    assert door.client_id == 12
    assert door.description == "Laser cutter"
    for args in (["clients", "add", "Laser room", "13"], ["clients", "add", "Other", "12"],
                 ["clients", "add", "Other", "-1"]):
        assert runner.invoke(args=args).exit_code != 0


class FakeSocket:
    """Stands in for a websocket: hands out frames, records replies, then goes idle or drops."""

    def __init__(self, frames, end=None):
        self.frames = list(frames)
        self.end = end
        self.sent = []
        self.closed = False

    def receive(self, timeout=None):
        assert timeout == 60
        if self.frames:
            return self.frames.pop(0)
        if self.end is not None:
            raise self.end
        return None

    def send(self, text):
        self.sent.append(json.loads(text))

    def close(self):
        self.closed = True


def _run_socket(app, door, frames, end=None):
    socket = FakeSocket(frames, end)
    with app.device_app.app_context():
        serve_client_socket(socket, door)
    return socket


def test_socket_session_logs_verifies_and_closes_when_idle(app):
    door, _token = _client()
    frames = ['{"message": "start"}',
              '{"message": "log", "entry": {"log_level": "INFO", "log_type": "Client", "event_type": "Boot"}}',
              '{"message": "verify", "client_id": 8, "nfc_id": "AB12"}',
              "not json"]
    socket = _run_socket(app, door, frames)
    assert socket.sent == [{"message": "ack"}, {"message": "ack"}, {"authorized": "false"},
                           {"error": "invalid message"}]
    assert socket.closed
    assert [log.event_type for log in Log.query.order_by(Log.id)] == ["Boot"]


def test_socket_session_ends_quietly_when_the_client_drops(app):
    door, _token = _client()
    socket = _run_socket(app, door, ['{"message": "heartbeat"}'], end=ConnectionClosed(1006, "gone"))
    assert socket.sent == [{"message": "ack"}]
    assert not socket.closed


def test_log_entry_refused_by_the_database_is_rolled_back(app, monkeypatch):
    _client()

    def refuse():
        raise IntegrityError("INSERT", {}, Exception("foreign key"))

    monkeypatch.setattr(db.session, "commit", refuse)
    assert record_log({"log_level": "INFO", "log_type": "Client", "event_type": "Boot",
                       "source_user_id": 999}) is False
    monkeypatch.undo()
    assert Log.query.count() == 0
