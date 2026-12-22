import sys

import click
from flask import current_app
from flask.cli import with_appcontext
from flask_migrate import upgrade
from sqlalchemy.exc import IntegrityError

from mcp import db
from mcp.main.models import utcnow
from mcp.users.models import Role, User


@with_appcontext
def invoke_with_catch(self, ctx, original_invoke):
    name = getattr(ctx, "command", ctx).name
    try:
        current_app.logger.info("Running command '%s' with params %s", name, ctx.params)
        result = original_invoke(self, ctx)
        current_app.logger.debug("Completed command '%s'", name)
        return result
    except Exception as exc:
        current_app.logger.error("Command '%s' failed with exception:", name, exc_info=sys.exc_info())
        raise click.ClickException(f"Failed to invoke {name} command") from exc


class CLICommandInvoker(click.Command):
    def invoke(self, ctx):
        return invoke_with_catch(self, ctx, click.Command.invoke)


class CLIGroupInvoker(click.Group):
    def invoke(self, ctx):
        return invoke_with_catch(self, ctx, click.Group.invoke)


def register(app):
    @app.cli.group()
    def setup():
        """Commands for setting up the server."""

    @setup.command()
    @click.confirmation_option(prompt="This drops every table. Continue?")
    def reset():
        """Drop all tables and recreate them from the migrations."""
        db.drop_all()
        upgrade()
        db.create_all()

    @setup.command()
    @click.option("--username", default="admin", show_default=True)
    @click.option("--email", default="default@admin.org", show_default=True)
    @click.password_option(envvar="MCP_ADMIN_PASSWORD",
                           help="Initial admin password (prompted for, or read from MCP_ADMIN_PASSWORD).")
    def default(username, email, password):
        """Apply migrations and create the initial admin account."""
        upgrade()
        db.create_all()
        admin_role = Role.query.filter_by(name="admin").first() or Role(name="admin")
        admin = User(first_name="Default", last_name="Admin", email=email, username=username,
                     email_confirmed_at=utcnow(), roles=[admin_role])
        admin.set_password(password)
        db.session.add(admin)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            click.echo("Default admin already exists!")

    @setup.command()
    def migrate():
        """Apply database migrations (run on every deploy)."""
        upgrade()
