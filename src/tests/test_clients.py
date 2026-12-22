import json

import pytest

from mcp import db
from mcp.clients.models import Client
from mcp.clients.protocol import INVALID, ProtocolError, handle_message, parse_client_id, parse_nfc_id
from mcp.groups.models import Group
from mcp.logs.models import Log
from tests.conftest import bearer, make_user


def test_parse_client_id():
    assert parse_client_id(5) == 5
    assert parse_client_id(" 17 ") == 17
    for bad in (True, -1, 2**31, "1e3", "", "١٢", None, 1.5, "99999999999"):
        with pytest.raises(ProtocolError):
            parse_client_id(bad)


def test_parse_nfc_id():
    assert parse_nfc_id("04A1B2C3D4") == "04A1B2C3D4"
    for bad in ("", "x" * 21, "has space", "tab\t", "ünïcode", None, 7):
        with pytest.raises(ProtocolError):
            parse_nfc_id(bad)


@pytest.mark.parametrize("raw", ["", "not json", "[]", "{}", '{"message": 1}', "[" * 5000,
                                 b"\xff\xfe", '{"message": "verify", "client_id": "x", "nfc_id": "1"}',
                                 '{"message": "verify", "client_id": 1}', '{"message": "dance"}',
                                 "x" * 5000])
def test_handle_message_rejects_garbage(raw):
    assert handle_message(raw, lambda *_: True) == INVALID


def test_handle_message_ack_and_verify():
    assert handle_message('{"message": "start"}', lambda *_: False) == {"message": "ack"}
    assert handle_message('{"message": "heartbeat"}', lambda *_: False) == {"message": "ack"}
    calls = []

    def verify(client_id, nfc_id):
        calls.append((client_id, nfc_id))
        return True

    msg = json.dumps({"message": "verify", "client_id": "3", "nfc_id": "ABC123"})
    assert handle_message(msg, verify) == {"authorized": "true"}
    assert calls == [(3, "ABC123")]


def test_handle_message_log():
    entries = []

    def record(entry):
        entries.append(entry)
        return entry.get("ok") is True

    assert handle_message('{"message": "log", "entry": {"ok": true}}', None, record) == {"message": "ack"}
    assert handle_message('{"message": "log", "entry": {"ok": false}}', None, record) == INVALID
    assert entries == [{"ok": True}, {"ok": False}]
    # Without a recorder (the HTTP side), log messages are not part of the protocol.
    assert handle_message('{"message": "log", "entry": {"ok": true}}', None) == INVALID


def _door(app):
    group = Group(name="Members")
    client = Client(client_id=7, name="Front door", groups=[group])
    token = client.issue_api_token()
    db.session.add_all([group, client])
    db.session.commit()
    return group, client, token


def test_verify_endpoint(app, client):
    group, _door_client, token = _door(app)
    member = make_user(nfc_id="0011AA")
    group.add_user(member)
    db.session.commit()
    headers = bearer(token)
    assert client.get("/api/clients/7/verify/0011AA", headers=headers).get_json() == {"authorized": "true"}
    assert client.get("/api/clients/7/verify/FFFF", headers=headers).get_json() == {"authorized": "false"}
    assert client.get("/api/clients/x/verify/0011AA", headers=headers).status_code == 400
    member.active = False
    db.session.commit()
    assert client.get("/api/clients/7/verify/0011AA", headers=headers).get_json() == {"authorized": "false"}
    assert Log.query.count() == 3


def test_verify_rejects_user_outside_groups(app, client):
    _group, _door_client, token = _door(app)
    make_user(nfc_id="BEEF")
    assert client.get("/api/clients/7/verify/BEEF", headers=bearer(token)).get_json() == {"authorized": "false"}


def test_deauthorize(app, client):
    _group, _door_client, token = _door(app)
    assert client.get("/api/clients/7/deauthorize", headers=bearer(token)).status_code == 200
    assert client.get("/api/clients/9/deauthorize", headers=bearer(token)).status_code == 403
    assert client.get("/api/clients/abc/deauthorize", headers=bearer(token)).status_code == 400
    assert Log.query.filter_by(event_type="De-authorize").count() == 1


def test_client_admin_crud(app, admin_client):
    Group.query.delete()
    db.session.add(Group(name="Members"))
    db.session.commit()
    assert admin_client.get("/admin/client/new").status_code == 200
    response = admin_client.post("/admin/client/new", data={
        "name": "Shop door", "description": "Wood shop", "client_id": "12", "groups": ["Members"]})
    assert response.status_code == 302
    door = Client.query.filter_by(client_id=12).one()
    assert [g.name for g in door.groups] == ["Members"]
    assert admin_client.get(f"/admin/client/{door.id}").status_code == 200
    assert admin_client.get("/admin/clients").status_code == 200
    assert admin_client.get("/admin/client/nope").status_code == 404
    response = admin_client.post("/admin/client/new", data={"name": "Dup", "description": "d", "client_id": "12"})
    assert response.status_code == 200
    assert admin_client.post(f"/admin/client/delete/{door.id}").status_code == 302
    assert db.session.get(Client, door.id) is None
