"""Pure parsing/validation for the door-client protocol (HTTP verify + websocket messages).

Kept free of Flask and the database so it can be unit tested and fuzzed directly.
"""
import json
import re

MAX_MESSAGE_BYTES = 4096
MAX_NFC_ID_LENGTH = 20          # matches User.nfc_id / Log.key_id column sizes
MAX_CLIENT_ID = 2**31 - 1       # Client.client_id is a signed 32-bit integer column

# Client API tokens use the secrets.token_urlsafe() alphabet; issued ones are 43 characters.
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{32,128}")
BEARER_PREFIX = "Bearer "

ACK = {"message": "ack"}
INVALID = {"error": "invalid message"}


class ProtocolError(ValueError):
    """A client sent something the protocol does not allow."""


def parse_client_id(value):
    """Accept an int or a decimal string; return an int in the column's range."""
    if isinstance(value, bool):
        raise ProtocolError("client_id must be an integer")
    if isinstance(value, str):
        text = value.strip()
        if not text.isascii() or not text.isdigit() or len(text) > 10:
            raise ProtocolError("client_id must be a decimal integer")
        value = int(text)
    if not isinstance(value, int) or not 0 <= value <= MAX_CLIENT_ID:
        raise ProtocolError("client_id out of range")
    return value


def parse_nfc_id(value):
    """Badge ids are short printable ASCII strings without whitespace."""
    if not isinstance(value, str) or not 0 < len(value) <= MAX_NFC_ID_LENGTH:
        raise ProtocolError("nfc_id must be 1-20 characters")
    if not value.isascii() or not value.isprintable() or any(ch.isspace() for ch in value):
        raise ProtocolError("nfc_id must be printable ASCII")
    return value


def bearer_token(authorization):
    """Return the token of an ``Authorization: Bearer <token>`` header value, or None."""
    if not isinstance(authorization, str) or not authorization.startswith(BEARER_PREFIX):
        return None
    token = authorization[len(BEARER_PREFIX):].strip()
    return token if TOKEN_PATTERN.fullmatch(token) else None


def parse_message(raw):
    """Decode one websocket frame into a dict, or raise ProtocolError."""
    if isinstance(raw, bytes):
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProtocolError("message is not UTF-8") from exc
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_MESSAGE_BYTES:
        raise ProtocolError("message too large or not text")
    try:
        message = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ProtocolError("message is not JSON") from exc
    if not isinstance(message, dict) or not isinstance(message.get("message"), str):
        raise ProtocolError("message must be an object with a 'message' string")
    return message


def handle_message(raw, verify, record_log=None):
    """Return the response dict for one websocket frame.

    ``verify(client_id, nfc_id) -> bool`` performs the authorisation lookup.
    ``record_log(entry) -> bool`` stores a ``{"message": "log", "entry": {...}}`` event; without
    it, log messages are invalid.
    """
    try:
        message = parse_message(raw)
        kind = message["message"]
        if kind in ("start", "heartbeat"):
            return dict(ACK)
        if kind == "verify":
            client_id = parse_client_id(message.get("client_id"))
            nfc_id = parse_nfc_id(message.get("nfc_id"))
            return {"authorized": "true" if verify(client_id, nfc_id) else "false"}
        if kind == "log" and record_log is not None:
            return dict(ACK) if record_log(message.get("entry")) else dict(INVALID)
    except ProtocolError:
        return dict(INVALID)
    return dict(INVALID)
