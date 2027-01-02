"""Fuzz the JSON payload validators: door-client log entries and Wild Apricot RPC options."""
import json
import sys

import atheris

with atheris.instrument_imports():
    from marshmallow import ValidationError

    from mcp.logs.models import LogLevel
    from mcp.logs.schemas import parse_log_payload
    from mcp.wildapricot.schemas import parse_rpc_payload, pull_request_schema, push_request_schema


def _check_optional_text(value, limit):
    if value is not None:
        assert len(value) <= limit


def _check_optional_id(value, upper=None):
    if value is not None:
        assert type(value) is int
        assert value >= (0 if upper else 1)
        if upper is not None:
            assert value <= upper


def _check_log(data):
    assert isinstance(data["log_level"], LogLevel)
    assert 0 < len(data["log_type"]) <= 20
    assert 0 < len(data["event_type"]) <= 20
    _check_optional_text(data["details"], 1024)
    _check_optional_text(data["key_id"], 20)
    for key in ("source_user_id", "target_user_id"):
        _check_optional_id(data[key])


def _check_rpc(data):
    for user_id in data.get("user_ids") or []:
        _check_optional_id(user_id)
    _check_optional_id(data.get("updated_since"), upper=36500)


def fuzz_one_input(data):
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
    except ValidationError as err:
        # A rejected payload must say why: the API returns these messages to the client (HTTP 422).
        assert err.messages, (payload, err)


def main():
    atheris.Setup(sys.argv, fuzz_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
