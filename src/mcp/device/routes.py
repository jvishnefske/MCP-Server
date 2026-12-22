"""Endpoints used by the door clients (see :mod:`mcp.device`)."""
from flask import Blueprint, current_app, g, jsonify, request
from marshmallow import ValidationError
from simple_websocket import ConnectionClosed
from sqlalchemy.exc import IntegrityError

from mcp import db, sock
from mcp.clients.functions import verify_nfc
from mcp.clients.protocol import ProtocolError, handle_message, parse_client_id, parse_nfc_id
from mcp.device.auth import client_for_authorization
from mcp.logs.models import Log
from mcp.logs.routes import create_log
from mcp.logs.schemas import parse_log_payload

device_api = Blueprint("device", __name__)

SOCKET_IDLE_SECONDS = 60


@device_api.before_request
def authenticate_client():
    """Every door-client request, the websocket handshake included, carries the client's API token."""
    client = client_for_authorization(request.headers.get("Authorization"))
    if client is None:
        response = jsonify({"error": "missing or invalid API token"})
        response.status_code = 401
        response.headers["WWW-Authenticate"] = 'Bearer realm="mcp-door-clients"'
        return response
    g.client = client
    return None


def _same_client(raw_client_id):
    """Parse the client id of the URL; it must be the authenticated client's own id."""
    return parse_client_id(raw_client_id) == g.client.client_id


def _forbidden():
    return jsonify({"error": "token does not belong to this client"}), 403


@device_api.get("/api/clients/<client_id>/verify/<nfc_id>")
def api_verify_nfc(client_id, nfc_id):
    try:
        if not _same_client(client_id):
            return _forbidden()
        authorized = verify_nfc(g.client.client_id, parse_nfc_id(nfc_id))
    except ProtocolError:
        return jsonify({"authorized": "false", "error": "invalid request"}), 400
    return jsonify({"authorized": "true" if authorized else "false"})


@device_api.get("/api/clients/<client_id>/deauthorize")
def api_client_deauthorize(client_id):
    try:
        if not _same_client(client_id):
            return _forbidden()
    except ProtocolError:
        return jsonify({"error": "invalid client id"}), 400
    create_log("INFO", "Client", "De-authorize", f"De-authorized {g.client.name}")
    return jsonify({})


def record_log(entry):
    """Store one log event a door client sent over its socket; False when it is invalid."""
    try:
        data = parse_log_payload(entry)
    except ValidationError:
        return False
    db.session.add(Log(**data))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return False
    return True


def verify_for_client(client_id):
    """Badge check bound to one client: a socket may only ask about its own door."""
    def verify(requested_id, nfc_id):
        return requested_id == client_id and verify_nfc(requested_id, nfc_id)
    return verify


def serve_client_socket(ws, client):
    """Answer one authenticated door client's frames until it goes idle or disconnects."""
    current_app.logger.info("Client socket opened for %s", client.name)
    verify = verify_for_client(client.client_id)
    try:
        while True:
            raw = ws.receive(timeout=SOCKET_IDLE_SECONDS)
            if raw is None:
                current_app.logger.info("Closing client socket due to inactivity")
                ws.close()
                break
            ws.send(current_app.json.dumps(handle_message(raw, verify, record_log)))
    except ConnectionClosed:
        current_app.logger.info("Client socket closed by %s", client.name)
    current_app.logger.info("Client socket closed")


@sock.route("/clients/socket", bp=device_api)
def client_socket(ws):
    serve_client_socket(ws, g.client)
