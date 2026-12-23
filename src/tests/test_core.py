"""Core route and model tests (formerly ``src/tests.py``)."""
from flask import url_for

from mcp.users.models import User


def test_home_page(app, client):
    response = client.get(url_for("main.home"))
    assert response.status_code == 302
    assert response.headers["Location"].endswith(url_for("user.login", _external=False))


def test_about_page(app, client):
    response = client.get(url_for("main.about"))
    assert 200 <= response.status_code < 300


def test_admin_page(app, client):
    response = client.get(url_for("main.admin_dashboard"), follow_redirects=True)
    assert 200 <= response.status_code < 300
    assert "You must be signed in" in response.data.decode()


def test_password_hashing(app):
    u = User(username="susan")
    u.set_password("cat")
    assert not u.check_password("dog")
    assert u.check_password("cat")
