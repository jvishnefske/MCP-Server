"""Fuzz the door-client websocket protocol parser (mcp.clients.protocol)."""
import sys

import atheris

with atheris.instrument_imports():
    from mcp.clients.protocol import ACK, INVALID, MAX_CLIENT_ID, MAX_NFC_ID_LENGTH, handle_message


def _verify(client_id, nfc_id):
    # Security invariant: only validated values ever reach the database lookup.
    assert isinstance(client_id, int) and not isinstance(client_id, bool) and 0 <= client_id <= MAX_CLIENT_ID
    assert isinstance(nfc_id, str) and 0 < len(nfc_id) <= MAX_NFC_ID_LENGTH and nfc_id.isascii()
    assert not any(ch.isspace() for ch in nfc_id)
    return len(nfc_id) % 2 == 0


def test_one_input(data):
    # Frames arrive as text or binary; exercise both paths with the raw input.
    response = handle_message(data, _verify)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    if text is not None:
        assert handle_message(text, _verify) == response
    assert response in (ACK, INVALID, {"authorized": "true"}, {"authorized": "false"}), response


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
