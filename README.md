# MCP-Server

A re-write of the Master Control Program server at https://github.com/MakeICT/electronic-door:
door-access administration (users, groups, door clients, logs) with a JSON/websocket API for
the door clients and a Wild Apricot membership sync that runs as background jobs.

## Layout

- `src/mcp/`: Flask application (`create_app`), blueprints per area, `auth/` for sign-in
  (Flask-Login; replaces the yanked Flask-User package; bcrypt hashes are unchanged).
- `src/mcp/clients/protocol.py`: door-client protocol parsing (HTTP verify + `/clients/socket`).
- `src/mcp/device/`: the door-client API (`/api/clients/...`, `/clients/socket`; log events arrive as socket frames),
  a separate session-less app in front of which the browser app sits; see "Door clients" below.
- `migrations/`: Alembic migrations (MySQL/MariaDB).
- `src/tests/`: pytest suite. `fuzz/`: atheris fuzz targets.
- `deploy/`: Podman quadlets and the gitless pull script (see `deploy/README.md`).

## Configuration

Settings come from environment variables (`deploy/MCP-Server.env.example` lists them).
`MCP_SECRET_KEY` and `MCP_DATABASE_URL` are required. An existing `config.ini` can be used by
pointing `MCP_CONFIG_FILE` at it; environment variables take precedence. Nothing secret is
kept in the repository.

## Door clients

Door clients authenticate every request, the websocket handshake included, with their own API
token: `Authorization: Bearer <token>`. A token only works for its own client id. The server
stores an scrypt digest of each token, never the token (tokens issued while it stored SHA-256
digests no longer match and must be issued again). Issue one with
`flask --app run clients add "<name>" <client_id>` (registers the client and prints its token),
`flask --app run clients issue-token <client_id>`, or the "Issue API token" button on the
client's admin page; issuing a new token revokes the old one. Store it in the client's NVS
settings (key `api_token`, see MCP-Client's `provisioning/`).

The door-client endpoints live in their own WSGI app with no secret key and no session, so no
cookie can authorise them; every browser-facing view keeps Flask-WTF CSRF protection, with no
exemptions.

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

- `ci.yml`: ruff, bandit, pytest, the migration tests in `tests_integration` (up, down to base and up
  again on the MariaDB service, then a migrate + start smoke test),
  pip-audit, container build, deploy bundle checks.
- `fuzz.yml`: fuzz targets, 60 s per target on PRs, 10 min daily.
- `publish.yml`: on pushes to `master` (the default branch), builds and signs `ghcr.io/jvishnefske/mcp-server` and publishes
  `deploy/` as the signed OCI artifact `ghcr.io/jvishnefske/mcp-server-deploy`.
- `sonar.yml`: the unit and migration tests with coverage, then the SonarCloud scan (settings in
  `sonar-project.properties`; needs the `SONAR_TOKEN` secret).
