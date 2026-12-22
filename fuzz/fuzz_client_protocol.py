"""Fuzz the door-client protocol parsers (mcp.clients.protocol): websocket frames and API tokens."""
import sys

import atheris

with atheris.instrument_imports():
    from mcp.clients.protocol import (
        ACK,
        INVALID,
        MAX_CLIENT_ID,
        MAX_NFC_ID_LENGTH,
        TOKEN_PATTERN,
        bearer_token,
        handle_message,
    )


def _verify(client_id, nfc_id):
    # Security invariant: only validated values ever reach the database lookup.
    assert type(client_id) is int
    assert 0 <= client_id <= MAX_CLIENT_ID
    assert isinstance(nfc_id, str)
    assert 0 < len(nfc_id) <= MAX_NFC_ID_LENGTH
    assert nfc_id.isascii()
    assert not any(ch.isspace() for ch in nfc_id)
    return len(nfc_id) % 2 == 0


def _record(entry):
    # The recorder sees only what a JSON object's "entry" held; it decides by content alone.
    return isinstance(entry, dict) and len(entry) % 2 == 0


def fuzz_one_input(data):
    # Frames arrive as text or binary; exercise both paths with the raw input.
    response = handle_message(data, _verify, _record)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    if text is not None:
        assert handle_message(text, _verify, _record) == response
        _check_bearer(text)
    # Without a recorder, a log frame is invalid and anything else is answered the same way.
    without_log = handle_message(data, _verify)
    assert without_log == response or (without_log == INVALID and response in (ACK, INVALID)), response
    assert response in (ACK, INVALID, {"authorized": "true"}, {"authorized": "false"}), response


def _check_bearer(text):
    # Whatever the header holds, a token is only returned when it is one the server could have issued.
    token = bearer_token(text)
    if token is not None:
        assert TOKEN_PATTERN.fullmatch(token)
        assert text.startswith("Bearer ")


def main():
    atheris.Setup(sys.argv, fuzz_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
