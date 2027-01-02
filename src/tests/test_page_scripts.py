"""Pages load their scripts as static files, so no template value is written into JavaScript source."""
import pytest

from tests.conftest import make_user

SCRIPTS = ("form_functions.js", "badges_functions.js", "wildapricot_functions.js")


def test_user_edit_page_loads_static_scripts(app, admin_client):
    user = make_user("bob", "bob@example.org")
    page = admin_client.get(f"/admin/user/{user.id}").get_data(as_text=True)
    assert '<script src="/static/js/form_functions.js" data-field-id="picture"></script>' in page
    assert '<script src="/static/js/badges_functions.js"></script>' in page
    assert "{% include" not in page
    # AngularJS was loaded and bootstrapped but never used; it is gone.
    assert "angular.min.js" not in page
    assert "ng-app" not in page


def test_layout_passes_notifications_url_as_data(app, admin_client):
    page = admin_client.get("/admin/users").get_data(as_text=True)
    assert 'data-notifications-url="/api/users/' in page
    assert "document.currentScript.dataset.notificationsUrl" in page


@pytest.mark.parametrize("name", SCRIPTS)
def test_scripts_are_served_as_plain_javascript(app, admin_client, name):
    response = admin_client.get(f"/static/js/{name}")
    try:
        assert response.status_code == 200
        body = response.get_data(as_text=True)
        assert "{{" not in body and "{%" not in body
    finally:
        response.close()
