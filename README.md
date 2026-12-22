# MCP-Server

A re-write of the Master Control Program server at https://github.com/MakeICT/electronic-door:
door-access administration (users, groups, door clients, logs) with a JSON/websocket API for
the door clients and a Wild Apricot membership sync that runs as background jobs.

## Layout

- `src/mcp/`: Flask application (`create_app`), blueprints per area, `auth/` for sign-in
  (Flask-Login; replaces the yanked Flask-User package; bcrypt hashes are unchanged).
- `src/mcp/clients/protocol.py`: door-client protocol parsing (HTTP verify + `/clients/socket`).
- `migrations/`: Alembic migrations (MySQL/MariaDB).
- `src/tests/`: pytest suite. `fuzz/`: atheris fuzz targets.
- `deploy/`: Podman quadlets and the gitless pull script (see `deploy/README.md`).

## Configuration

Settings come from environment variables (`deploy/MCP-Server.env.example` lists them).
`MCP_SECRET_KEY` and `MCP_DATABASE_URL` are required. An existing `config.ini` can be used by
pointing `MCP_CONFIG_FILE` at it; environment variables take precedence. Nothing secret is
kept in the repository.

## Development

```sh
git submodule update --init
pipenv install --dev
pipenv run ruff check .
pipenv run bandit -c pyproject.toml -r src/mcp migrations
pipenv run pytest
# run locally against a MariaDB/MySQL database:
export MCP_SECRET_KEY=... MCP_DATABASE_URL=mysql+pymysql://... MCP_SECURE_COOKIES=false MCP_DATA_DIR=/tmp/mcp
cd src && pipenv run flask --app run setup default && pipenv run flask --app run run
```

Background jobs need Redis (`MCP_REDIS_URL`) and a worker: `rq worker mcp-tasks`.

## CI/CD

- `ci.yml`: ruff, bandit, pytest (with a MariaDB service for a migration + start smoke test),
  pip-audit, container build, deploy bundle checks.
- `fuzz.yml`: fuzz targets, 60 s per target on PRs, 10 min daily.
- `publish.yml`: on pushes to `master` (the default branch), builds and signs `ghcr.io/jvishnefske/mcp-server` and publishes
  `deploy/` as the signed OCI artifact `ghcr.io/jvishnefske/mcp-server-deploy`.
- SonarCloud automatic analysis reads `.sonarcloud.properties`.
