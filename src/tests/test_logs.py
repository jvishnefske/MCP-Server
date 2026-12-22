import pytest
from marshmallow import ValidationError

from mcp import db
from mcp.clients.models import Client
from mcp.logs.models import Log, LogLevel
from mcp.logs.routes import create_log
from mcp.logs.schemas import parse_log_payload
from tests.conftest import bearer


def test_parse_log_payload_normalises_level():
    data = parse_log_payload({"log_level": " info ", "log_type": "Client", "event_type": "Boot"})
    assert data["log_level"] is LogLevel.INFO
    assert data["details"] is None


@pytest.mark.parametrize("payload", [None, [], "x", {"log_level": "LOUD", "log_type": "a", "event_type": "b"},
                                     {"log_level": "INFO"}, {"log_level": 3, "log_type": "a", "event_type": "b"},
                                     {"log_level": "INFO", "log_type": "a" * 21, "event_type": "b"},
                                     {"log_level": "INFO", "log_type": "a", "event_type": "b", "extra": 1},
                                     {"log_level": "INFO", "log_type": "a", "event_type": "b", "source_user_id": "1"}])
def test_parse_log_payload_rejects(payload):
    with pytest.raises(ValidationError):
        parse_log_payload(payload)


def test_api_logs(app, client):
    door = Client(client_id=3, name="Back door")
    headers = bearer(door.issue_api_token())
    db.session.add(door)
    db.session.commit()
    response = client.post("/api/logs/", headers=headers,
                           json={"log_level": "warning", "log_type": "Client", "event_type": "Tamper",
                                 "details": "door forced", "key_id": "AB"})
    assert response.status_code == 200
    assert Log.query.one().log_level is LogLevel.WARNING
    assert client.post("/api/logs/", headers=headers, json={"log_level": "nope"}).status_code == 422
    response = client.post("/api/logs/", headers=headers, data="not json", content_type="text/plain")
    assert response.status_code == 422
    assert client.get("/api/logs/", headers=headers).status_code == 405


def test_api_logs_requires_token(app, client):
    response = client.post("/api/logs/", json={"log_level": "INFO", "log_type": "Client", "event_type": "Boot"})
    assert response.status_code == 401
    assert Log.query.count() == 0


def test_create_log_truncates(app):
    entry = create_log("INFO", "x" * 40, "y" * 40, "d" * 2000, key_id="k" * 40)
    assert len(entry.log_type) == 20
    assert len(entry.details) == 1024
    assert len(entry.key_id) == 20


def test_admin_logs_page(admin_client):
    create_log("INFO", "Admin", "Test")
    assert admin_client.get("/admin/logs").status_code == 200
