from flask import current_app

from mcp.clients.models import Client
from mcp.logs.routes import create_log
from mcp.users.models import User


def verify_nfc(client_id, nfc_id):
    """Return True when the badge ``nfc_id`` may open door client ``client_id``."""
    user = User.query.filter_by(nfc_id=nfc_id).first()
    client = Client.query.filter_by(client_id=client_id).first()

    if not client:
        create_log("ERROR", "Client", "Reject", f"Invalid client ID: {client_id}", user, None, nfc_id)
        return False

    authorized = bool(user and user.active and any(group in client.groups for group in user.groups))

    if authorized:
        create_log("INFO", "Client", "Authorize", f"Authorized '{user.username}' at {client.name}", user, None, nfc_id)
    elif user:
        create_log("INFO", "Client", "Reject", f"Unauthorized '{user.username}' at {client.name}", user, None, nfc_id)
        current_app.logger.info("Unauthorized '%s' at %s", user.username, client.name)
    else:
        create_log("INFO", "Client", "Reject", f"Unknown badge '{nfc_id}' at {client.name}", None, None, nfc_id)

    return authorized
