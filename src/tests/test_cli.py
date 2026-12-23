from mcp import cli
from mcp.users.models import User


def test_setup_default_creates_admin(app, monkeypatch):
    cli.register(app)
    monkeypatch.setattr("mcp.cli.upgrade", lambda: None)
    runner = app.test_cli_runner()
    result = runner.invoke(args=["setup", "default", "--username", "root", "--email", "root@example.org"],
                           input="pw-123456\npw-123456\n")
    assert result.exit_code == 0, result.output
    admin = User.query.filter_by(username="root").one()
    assert "admin" in admin.get_role_names()
    result = runner.invoke(args=["setup", "default", "--username", "root", "--email", "root@example.org"],
                           input="pw-123456\npw-123456\n")
    assert "already exists" in result.output


def test_setup_reset_requires_confirmation(app, monkeypatch):
    cli.register(app)
    monkeypatch.setattr("mcp.cli.upgrade", lambda: None)
    result = app.test_cli_runner().invoke(args=["setup", "reset"], input="n\n")
    assert result.exit_code != 0
