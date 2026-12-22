# Deploying MCP-Server (gitless GitOps)

Hosts never `git clone` this repository. Everything that runs on a host is an OCI
artifact published by `.github/workflows/publish.yml` from the default branch (`master`), and signed keylessly
with cosign by that workflow's GitHub OIDC identity:

| Artifact | What it is |
| --- | --- |
| `ghcr.io/jvishnefske/mcp-server:main` (+ `:sha-<commit>`) | the application image (web, worker and migrations) |
| `ghcr.io/jvishnefske/mcp-server-deploy:main` (+ `:sha-<commit>`) | this `deploy/` directory |

Registry paths are lower case (OCI requires it); the signing identity keeps the GitHub
repository's spelling:

```
issuer:   https://token.actions.githubusercontent.com
identity: https://github.com/jvishnefske/MCP-Server/.github/workflows/publish.yml@refs/heads/master
```

## Flow

1. A change merges to `master`. `publish.yml` runs CI, builds and pushes the image,
   signs it by digest, then pushes `deploy/` with `oras push` and signs that by digest.
2. On each host `MCP-Server-pull.timer` runs `pull.sh` every 15 minutes. It
   - resolves both `:main` tags to digests,
   - `cosign verify`s both digests against the identity above (anything else is refused),
   - `oras pull`s the verified bundle digest,
   - writes the quadlets to `/etc/containers/systemd/` with `Image=` pinned to the verified
     image digest, installs the pull service/timer and itself,
   - `systemctl daemon-reload` and restarts the units only when something changed.
3. `MCP-Server-migrate.service` runs `flask setup migrate` before the web service and the
   worker start, so a new release migrates the database first.

Rolling back = re-tagging an older `sha-<commit>` image and bundle as `main` (or setting
`TAG=sha-<commit>` in the pull service); hosts converge on the next timer run.

## Units in this bundle

- `MCP-Server.container`: gunicorn (gthread) on `127.0.0.1:8000`; put a TLS reverse proxy
  in front of it. Door clients use `/api/clients/...`, `/api/logs/` and the `/clients/socket`
  websocket, each request with the client's API token (`flask clients add` / `issue-token`).
- `MCP-Server-worker.container`: `rq worker mcp-tasks` for Wild Apricot sync jobs.
- `MCP-Server-migrate.container`: one-shot database migrations.
- `MCP-Server-redis.container`: Redis for the job queue.
- `makeict.network`: shared container network.
- `MCP-Server-pull.service` / `.timer`: the gitless updater.

All containers run read-only, with `UserNS=auto`, no capabilities and
`no-new-privileges`; the app runs as uid 10001 inside the image. State lives in the
`mcp-server-data` volume (profile pictures); the database is external (MySQL/MariaDB).

## One-time host setup

```sh
# tools: podman >= 4.4 (quadlet), cosign, oras
install -d -m 0700 /etc/makeict
install -m 0600 MCP-Server.env.example /etc/makeict/MCP-Server.env   # then fill it in
install -D -m 0755 pull.sh /usr/local/libexec/makeict/MCP-Server-pull.sh
install -m 0644 MCP-Server-pull.service MCP-Server-pull.timer /etc/systemd/system/
grep -q '^containers:' /etc/subuid || usermod --add-subuids 2147483647-2147549182 --add-subgids 2147483647-2147549182 containers  # for UserNS=auto
systemctl daemon-reload
systemctl enable --now MCP-Server-pull.timer
# first admin account (password is prompted for):
podman run --rm -it --network makeict --env-file /etc/makeict/MCP-Server.env \
  ghcr.io/jvishnefske/mcp-server:main flask --app run setup default
```

Bootstrap files can be taken from a verified bundle instead of this repository:
`cosign verify ... ghcr.io/jvishnefske/mcp-server-deploy:main && oras pull ghcr.io/jvishnefske/mcp-server-deploy:main`.

## Podman signature policy and auto-update

`policy.json` and `registries.d/ghcr.io-jvishnefske.yaml` are fragments for
`/etc/containers/policy.json` and `/etc/containers/registries.d/`: merge the
`transports.docker` entry into the host policy and copy the registries.d file, with the
Sigstore public-good Fulcio root and Rekor key at the paths named in the fragment.

Caveat: Podman's `sigstoreSigned` Fulcio check currently matches only e-mail subjects,
while GitHub Actions certificates carry the workflow URI as subject. Until the host's
containers/image supports URI subjects, the policy cannot express the workflow identity,
so `pull.sh` is the enforcement point and pins verified digests (`PIN_DIGESTS=1`, the
default). On a host whose Podman does support it, set `PIN_DIGESTS=0` in the pull service:
the quadlets then keep `Image=...:main` with `AutoUpdate=registry`, and
`podman-auto-update.timer` (enable it with `systemctl enable --now podman-auto-update.timer`)
pulls new images, which the policy verifies.

## Branch and tag names

Releases are signed by `publish.yml` running on `master`, this repository's default branch;
`pull.sh` checks for that branch (`BRANCH=master`). The image and bundle tag `:main` simply
means "the current release". If the default branch is renamed to `main`, update the
`branches:` filter in `publish.yml`, `BRANCH` in `pull.sh` and the identity in `policy.json`.
