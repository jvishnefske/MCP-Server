"""Fuzz the JSON payload validators: door-client log entries and Wild Apricot RPC options."""
import json
import sys

import atheris

with atheris.instrument_imports():
    from marshmallow import ValidationError

    from mcp.logs.models import LogLevel
    from mcp.logs.schemas import parse_log_payload
    from mcp.wildapricot.schemas import parse_rpc_payload, pull_request_schema, push_request_schema


def _check_log(data):
    assert isinstance(data["log_level"], LogLevel)
    assert 0 < len(data["log_type"]) <= 20 and 0 < len(data["event_type"]) <= 20
    assert data["details"] is None or len(data["details"]) <= 1024
    assert data["key_id"] is None or len(data["key_id"]) <= 20
    for key in ("source_user_id", "target_user_id"):
        assert data[key] is None or (type(data[key]) is int and data[key] >= 1)


def _check_rpc(data):
    ids = data.get("user_ids")
    assert ids is None or all(type(i) is int and i >= 1 for i in ids)
    since = data.get("updated_since")
    assert since is None or (type(since) is int and 0 <= since <= 36500)


def test_one_input(data):
    if not data:
        return
    which = data[0] % 3  # first byte picks the validator, the rest is the JSON body
    try:
        payload = json.loads(data[1:])
    except (ValueError, RecursionError):
        return
    try:
        if which == 0:
            _check_log(parse_log_payload(payload))
        else:
            schema = pull_request_schema if which == 1 else push_request_schema
            _check_rpc(parse_rpc_payload(schema, payload))
    except ValidationError:
        pass


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
