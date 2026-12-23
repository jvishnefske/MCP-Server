from datetime import datetime
from unittest import mock

import pytest
from marshmallow import ValidationError

from mcp import db
from mcp.groups.models import Group
from mcp.users.models import User
from mcp.wildapricot import functions
from mcp.wildapricot.models import WildapricotGroup, WildapricotUser
from mcp.wildapricot.schemas import parse_rpc_payload, pull_request_schema, push_request_schema
from tests.conftest import make_user


def test_build_contact_filter():
    assert functions.build_contact_filter() == ""
    assert functions.build_contact_filter("2024-01-01T00:00:00") == \
        "'Profile%20last%20updated'%20ge%202024-01-01T00:00:00"
    assert functions.build_contact_filter(None, [1, 2]) == "('Id'%20eq%201%20%20OR%20'Id'%20eq%202%20)"
    both = functions.build_contact_filter("D", [3])
    assert both.count("%20AND%20") == 1


def test_is_active_member():
    base = {"MembershipLevel": {"Name": "Maker"}, "Status": "Active"}
    assert functions.is_active_member(base)
    assert not functions.is_active_member({**base, "Suspended member": True})
    assert not functions.is_active_member({**base, "Status": "Lapsed"})
    assert not functions.is_active_member({**base, "MembershipLevel": {"Name": "Non-Member"}})
    assert not functions.is_active_member({"Status": "Active"})


def test_default_username_is_bounded():
    assert functions.default_username({"FirstName": "A" * 40, "LastName": "B" * 40, "Id": 1}) == ("A" * 40 + "B" * 10)


@pytest.mark.parametrize("payload", [[], "x", {"user_ids": ["1"]}, {"user_ids": [0]}, {"updated_since": -1},
                                     {"updated_since": "3"}, {"other": 1}, {"user_ids": list(range(1, 1100))}])
def test_rpc_payload_rejects(payload):
    with pytest.raises(ValidationError):
        parse_rpc_payload(pull_request_schema, payload)


def test_rpc_payload_accepts():
    assert parse_rpc_payload(pull_request_schema, None) == {"user_ids": None, "updated_since": None}
    assert parse_rpc_payload(push_request_schema, {"user_ids": [4]}) == {"user_ids": [4]}


class FakeApi:
    def __init__(self, contacts, groups):
        self.contacts = contacts
        self.groups = groups
        self.updated = []

    def GetMemberGroups(self):
        return self.groups

    def GetFilteredContacts(self, query_filter):
        self.query_filter = query_filter
        return self.contacts

    def GetContactById(self, contact_id):
        return {"Id": contact_id, "FieldValues": [{"FieldName": "KeyID", "Value": None},
                                                  {"FieldName": "Groups", "SystemCode": "Groups", "Value": []}]}

    def UpdateContact(self, contact_id, data):
        self.updated.append((contact_id, data))

    def WADateToDateTime(self, value):
        return datetime.fromisoformat(value[:19])

    def DateTimeToWADate(self, value):
        return value.strftime("%Y-%m-%dT%H:%M:%S")


def _contact(contact_id=100, email="m@example.org", groups=()):
    return {"Id": contact_id, "FirstName": "Mo", "LastName": "Maker", "Email": email, "Status": "Active",
            "MembershipLevel": {"Name": "Maker"},
            "FieldValues": [{"FieldName": "DOB", "Value": "1990-01-02T00:00:00"},
                            {"FieldName": "KeyID", "Value": "CAFE01"},
                            {"FieldName": "Background Check Date", "Value": ""},
                            {"FieldName": "Group participation", "Value": [{"Id": g, "Label": "x"} for g in groups]}]}


def test_pull_groups_and_users(app):
    api = FakeApi([_contact(groups=[55]), _contact(101, email="")], [{"Id": 55, "Name": "Laser", "Description": "d"}])
    with mock.patch.object(functions, "wa_api", return_value=api):
        functions.pull_groups()
        assert functions.pull_users() is True
        user = User.query.filter_by(email="m@example.org").one()
        assert user.active
        assert user.nfc_id == "CAFE01"
        assert [g.name for g in user.groups] == ["Laser"]
        # A second pull without the group removes the membership again.
        api.contacts = [_contact()]
        functions.pull_users()
        assert user.groups == []
        assert functions.pull_users(user_ids=[9999]) is False


def test_push_users(app):
    user = make_user()
    group = Group(name="Laser")
    db.session.add(group)
    db.session.commit()
    db.session.add_all([WildapricotUser(id=7, wildapricot_user_id=7, mcp_user_id=user.id),
                        WildapricotGroup(id=55, wildapricot_group_id=55, mcp_group_id=group.id)])
    user.nfc_id = "AB12"
    group.add_user(user)
    db.session.commit()
    api = FakeApi([], [])
    with mock.patch.object(functions, "wa_api", return_value=api):
        assert functions.push_users([user.id, 424242]) is True
    (contact_id, data), = api.updated
    assert contact_id == 7
    values = {f["FieldName"]: f["Value"] for f in data["FieldValues"]}
    assert values["KeyID"] == "AB12"
    assert values["Groups"] == [{"Id": 55}]


def test_wa_api_requires_key(app):
    with pytest.raises(RuntimeError):
        functions.wa_api()


def test_rpc_routes(app, admin_client):
    with mock.patch("mcp.users.models.User.launch_task", return_value=object()) as launch:
        assert admin_client.post("/rpc/wildapricot/pull", json={"updated_since": 2}).status_code == 200
        assert launch.call_args.kwargs["updated_since"] is not None
        assert admin_client.post("/rpc/wildapricot/push", json={"user_ids": [1]}).status_code == 200
    assert admin_client.post("/rpc/wildapricot/pull", json={"updated_since": "x"}).status_code == 422
    assert admin_client.post("/rpc/wildapricot/push", json=[1]).status_code == 422
    with mock.patch("mcp.users.models.User.launch_task", return_value=None):
        assert admin_client.post("/rpc/wildapricot/push", json={}).status_code == 503


def test_rpc_requires_admin(app, client):
    assert client.post("/rpc/wildapricot/pull", json={}).status_code == 302


def test_admin_wildapricot_page(app, admin_client):
    assert admin_client.get("/admin/wildapricot").status_code == 200
