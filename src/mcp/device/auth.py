"""API token authentication for door clients."""
from mcp.clients.models import Client, api_token_digest
from mcp.clients.protocol import bearer_token


def client_for_authorization(authorization):
    """Return the door client whose API token the ``Authorization`` header carries, or None."""
    token = bearer_token(authorization)
    if token is None:
        return None
    # Looked up by digest: the comparison happens on the hash, so its timing tells nothing about the token.
    return Client.query.filter_by(api_token_digest=api_token_digest(token)).first()
