import contextlib
import hashlib
import secrets

from mcp import db
from mcp.main.models import BaseModel

API_TOKEN_BYTES = 32

# scrypt settings for the stored token digest. The digest must be the same every time a token is
# presented, so that a client can be looked up by it, hence one fixed salt for all tokens; the
# tokens themselves are 256-bit random values. N=2**14, r=8 costs about 16 MiB and a few tens of
# milliseconds per request.
API_TOKEN_SALT = b"mcp-client-api-token-v2"
API_TOKEN_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1, "dklen": 32}


def api_token_digest(token):
    """Digest under which a client API token is stored and looked up (64 hex characters).

    A memory-hard key derivation function (scrypt), not a plain hash, so that a leaked table of
    digests cannot be tested against guesses at speed.
    """
    return hashlib.scrypt(token.encode("ascii"), salt=API_TOKEN_SALT, **API_TOKEN_SCRYPT).hex()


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
    # scrypt digest of the client's API token. The token itself is shown once when issued and never stored.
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
