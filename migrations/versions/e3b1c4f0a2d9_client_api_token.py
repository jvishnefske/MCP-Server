"""client API tokens

Revision ID: e3b1c4f0a2d9
Revises: db7140d7542c
Create Date: 2026-12-22 12:00:00

"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = 'e3b1c4f0a2d9'
down_revision = 'db7140d7542c'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('client', sa.Column('api_token_digest', sa.String(length=64), nullable=True))
    op.create_unique_constraint('uq_client_api_token_digest', 'client', ['api_token_digest'])


def downgrade():
    op.drop_constraint('uq_client_api_token_digest', 'client', type_='unique')
    op.drop_column('client', 'api_token_digest')
