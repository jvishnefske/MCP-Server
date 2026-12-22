# Fuzzing

[atheris](https://github.com/google/atheris) targets for the code that parses untrusted input:

| Target | Code under test | Oracle |
| --- | --- | --- |
| `fuzz_client_protocol.py` | `mcp.clients.protocol` (door-client websocket frames) | only `ack` / `invalid` / `authorized` answers; the badge lookup only ever sees a validated client id and badge id; text and bytes give the same answer |
| `fuzz_api_payloads.py` | `mcp.logs.schemas`, `mcp.wildapricot.schemas` (JSON bodies) | only `ValidationError` escapes; accepted data fits the database columns |
| `fuzz_pictures.py` | `mcp.users.utils` (camera data URLs, uploaded pictures, PNG/JPEG structural check and metadata strip) | only `InvalidPicture` escapes; anything accepted is a clean PNG/JPEG that normalises to itself |
| `fuzz_redirect.py` | `mcp.auth.redirects.is_safe_redirect` | an accepted `next=` URL resolves, the way a browser reads it, to the same host |

Seed inputs live in `corpus/<target>/`.

## Running locally

```sh
pipenv install --dev && pipenv run pip install atheris==3.1.0
PYTHONPATH=src pipenv run python fuzz/fuzz_client_protocol.py fuzz/corpus/client_protocol -max_total_time=60
```

## CI

`.github/workflows/fuzz.yml` runs every target for 60 s on pull requests and pushes to
`master`, for 10 minutes daily, and on demand (`workflow_dispatch`, seconds per target).
The corpus is cached between runs; crash inputs are uploaded as artifacts. Every crash
is a bug: fix the code and add the input as a regression test under `src/tests/`.
