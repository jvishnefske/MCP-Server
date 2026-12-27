"""The Alembic migrations against MariaDB, the production database.

Needs a throw-away database: MCP_TEST_DATABASE_URL=mysql+pymysql://user:pass@host:3306/db
(CI's sonar.yml starts one). Every table in it is dropped.
"""

import os
import tempfile

import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from flask_migrate import downgrade, upgrade

from mcp import create_app, db
from tests.conftest import TestConfig

HEAD = "e3b1c4f0a2d9"


@pytest.fixture
def app():
    url = os.environ.get("MCP_TEST_DATABASE_URL")
    if not url:
        pytest.fail("set MCP_TEST_DATABASE_URL to a throw-away MariaDB database")

    class Cfg(TestConfig):
        SQLALCHEMY_DATABASE_URI = url
        DATA_DIR = tempfile.mkdtemp(prefix="mcp-migrations-")

    app = create_app(Cfg)
    with app.app_context():
        meta = sa.MetaData()
        meta.reflect(bind=db.engine)
        meta.drop_all(bind=db.engine)
        yield app
        db.session.remove()


def tables():
    return set(sa.inspect(db.engine).get_table_names())


def revision():
    with db.engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def schema_drift():
    with db.engine.connect() as connection:
        return compare_metadata(MigrationContext.configure(connection), db.metadata)


def test_upgrade_matches_the_models(app):
    upgrade()
    assert revision() == HEAD
    assert {"user", "client", "group", "log", "notification", "task", "alembic_version"} <= tables()
    columns = {column["name"] for column in sa.inspect(db.engine).get_columns("client")}
    assert "api_token_digest" in columns
    unique = {c["name"] for c in sa.inspect(db.engine).get_unique_constraints("client")}
    assert "uq_client_api_token_digest" in unique
    assert schema_drift() == []


def test_downgrade_to_base_and_back(app):
    upgrade()
    downgrade(revision="db7140d7542c")
    columns = {column["name"] for column in sa.inspect(db.engine).get_columns("client")}
    assert "api_token_digest" not in columns

    downgrade(revision="base")
    assert revision() is None
    assert tables() == {"alembic_version"}

    upgrade()
    assert revision() == HEAD
    assert schema_drift() == []
