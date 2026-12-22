from mcp import db
from mcp.badges.functions import make_file_friendly_name
from mcp.groups.models import Group
from mcp.users.models import User
from tests.conftest import make_user


def test_users_admin_search(app, admin_client):
    make_user("bob", "bob@example.org", nfc_id="0099")
    assert admin_client.get("/admin/users").status_code == 200
    response = admin_client.post("/admin/users", data={"query": "bob 0099"})
    assert response.status_code == 200
    assert b"bob@example.org" in response.data
    # LIKE wildcards in the search box are matched literally.
    response = admin_client.get("/admin/users?filter=%25")
    assert b"bob@example.org" not in response.data


def test_user_edit(app, admin_client):
    user = make_user("bob", "bob@example.org")
    db.session.add(Group(name="Members"))
    db.session.commit()
    assert admin_client.get(f"/admin/user/{user.id}").status_code == 200
    response = admin_client.post(f"/admin/user/{user.id}", data={
        "username": "bobby", "email": "bob@example.org", "first_name": "Bob", "last_name": "B",
        "groups": ["Members"], "nfc_id": "1234", "active": "y"})
    assert response.status_code == 302
    assert db.session.get(User, user.id).username == "bobby"
    response = admin_client.post(f"/admin/user/{user.id}", data={
        "username": "bobby", "email": "bob@example.org", "first_name": "Bob", "last_name": "B",
        "camera_data": "http://example.org/x.png"})
    assert b"Picture not saved" in response.data
    assert admin_client.get("/admin/user/9999").status_code == 404
    assert admin_client.get("/account").status_code == 302


def test_user_api(app, admin_client):
    user = make_user("bob", "bob@example.org")
    assert admin_client.get("/api/users").get_json()[0]["username"] in {"admin", "bob"}
    assert admin_client.get(f"/api/users/{user.id}").get_json()["email"] == "bob@example.org"
    assert admin_client.put(f"/api/users/{user.id}").status_code == 405
    assert admin_client.get(f"/api/users/{user.id}/notifications?since=0").get_json() == []


def test_groups_crud(app, admin_client):
    assert admin_client.get("/admin/group/new").status_code == 200
    assert admin_client.post("/admin/group/new", data={"name": "Wood", "description": "Shop"}).status_code == 302
    group = Group.query.filter_by(name="Wood").one()
    assert admin_client.get("/admin/groups").status_code == 200
    assert admin_client.get(f"/admin/group/{group.id}").status_code == 200
    response = admin_client.post(f"/admin/group/{group.id}", data={"name": "Woodshop", "description": "S"})
    assert response.status_code == 302
    assert admin_client.post("/admin/group/new", data={"name": "Woodshop", "description": "x"}).status_code == 200
    assert admin_client.get("/api/groups").get_json()[0]["name"] == "Woodshop"
    assert admin_client.get(f"/api/groups/{group.id}").status_code == 200
    assert admin_client.post(f"/admin/group/delete/{group.id}").status_code == 302
    assert db.session.get(Group, group.id) is None
    assert admin_client.get(f"/admin/group/{group.id}").status_code == 404


def test_badges(app, admin_client):
    assert make_file_friendly_name(["Mary Ann", "", "Smith"]) == "Mary_Ann_Smith"
    assert admin_client.get("/admin/badges").status_code == 200
    assert admin_client.get("/api/user/1/badge").status_code == 404


def test_badge_generation(app, admin_client, tmp_path):
    import os
    os.makedirs(app.config["BADGE_TEMPLATE_DIR"], exist_ok=True)
    with open(os.path.join(app.config["BADGE_TEMPLATE_DIR"], "member2.svg"), "w") as handle:
        handle.write('<svg><text><tspan id="tspan3833">F</tspan><tspan id="tspan3841">L</tspan></text>'
                     '<image id="image290"/><image id="qr"/></svg>')
    user = make_user("bob", "bob@example.org")
    user.first_name = "<b>Bob</b>"
    db.session.commit()
    svg = admin_client.get(f"/api/user/{user.id}/badge").get_json()["svg"]
    assert "&lt;b&gt;Bob&lt;/b&gt;" in svg
    assert "data:image/png;base64," in svg
    assert admin_client.get("/api/user/9999/badge").status_code == 404


def test_errors(app, client):
    assert client.get("/no-such-page").status_code == 404
