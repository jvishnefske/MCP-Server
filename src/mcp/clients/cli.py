"""``flask clients ...`` commands for provisioning door clients."""
import click

from mcp import db
from mcp.cli import CLICommandInvoker
from mcp.clients.models import Client
from mcp.clients.protocol import MAX_CLIENT_ID
from mcp.logs.routes import create_log

from .routes import clients

clients.cli.short_help = "Commands for door clients"


@clients.cli.command("issue-token", cls=CLICommandInvoker)
@click.argument("client_id", type=int)
def cli_issue_token(client_id):
    """Issue a new API token for the door client CLIENT_ID and print it (replaces the old one)."""
    client = Client.query.filter_by(client_id=client_id).first()
    if client is None:
        raise click.UsageError(f"No door client has client ID {client_id}.")
    token = client.issue_api_token()
    db.session.commit()
    create_log("INFO", "Admin", "Client Token", f"Issued a new API token for {client.name}")
    click.echo(token)


@clients.cli.command("add", cls=CLICommandInvoker)
@click.argument("name")
@click.argument("client_id", type=click.IntRange(0, MAX_CLIENT_ID))
@click.option("--description", default="", help="Free text shown on the admin page.")
def cli_add(name, client_id, description):
    """Register door client CLIENT_ID called NAME and print its new API token."""
    if Client.query.filter((Client.client_id == client_id) | (Client.name == name)).first() is not None:
        raise click.UsageError("A door client with that name or client ID already exists.")
    client = Client(client_id=client_id, name=name, description=description or None)
    token = client.issue_api_token()
    db.session.add(client)
    db.session.commit()
    create_log("INFO", "Admin", "Client Token", f"Registered door client {client.name}")
    click.echo(token)
