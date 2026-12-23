import contextlib
import hashlib
import secrets

from mcp import db
from mcp.main.models import BaseModel

API_TOKEN_BYTES = 32


def api_token_digest(token):
    """Digest under which a client API token is stored and looked up.

    Tokens are 256-bit random values, so a plain SHA-256 is enough: there is nothing to brute-force.
    """
    return hashlib.sha256(token.encode("ascii")).hexdigest()


group_client = db.Table(
    'group_client',
    db.Column('client_id', db.Integer, db.ForeignKey('client.id'), primary_key=True),
    db.Column('group_id', db.Integer, db.ForeignKey('group.id'), primary_key=True),
    extend_existing=True
)


class Client(BaseModel):
    """
    Clients are client endpoints. Access is determined by group membership.
    """
    __tablename__ = 'client'

    client_id = db.Column(db.Integer, unique=True)
    name = db.Column(db.String(32), unique=True, nullable=False)
    description = db.Column(db.String(500), nullable=True)
    # SHA-256 of the client's API token. The token itself is shown once when issued and never stored.
    api_token_digest = db.Column(db.String(64), unique=True, nullable=True)

    # Relationships
    groups = db.relationship('Group', secondary=group_client, lazy='subquery',
                             backref=db.backref('clients', lazy=True))

    def __repr__(self):
        return(f"Client('{self.name}')")

    def issue_api_token(self):
        """Give the client a new random API token (replacing any old one) and return it."""
        token = secrets.token_urlsafe(API_TOKEN_BYTES)
        self.api_token_digest = api_token_digest(token)
        return token

    def add_group(self, group):
        """
        Add a group that has permissions for the client.
        """
        if group not in self.groups:
            self.groups.append(group)

    def rm_group(self, group):
        """
        Remove a group that no longer has permissions for the client.
        """
        with contextlib.suppress(ValueError):
            self.groups.remove(group)
