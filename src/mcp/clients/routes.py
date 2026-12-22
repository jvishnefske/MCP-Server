from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from simple_websocket import ConnectionClosed

from mcp import db, sock
from mcp.auth import roles_required
from mcp.clients.forms import EditClient
from mcp.clients.functions import verify_nfc
from mcp.clients.models import Client
from mcp.clients.protocol import ProtocolError, handle_message, parse_client_id, parse_nfc_id
from mcp.groups.models import Group
from mcp.logs.routes import create_log

clients = Blueprint("clients", __name__, template_folder="templates")

SOCKET_IDLE_SECONDS = 60


@clients.get("/admin/clients")
@roles_required("admin")
def adm_clients():
    page = request.args.get("page", 1, type=int)
    client_page = Client.query.order_by(Client.name.asc()).paginate(page=page, per_page=10, error_out=False)
    next_url = url_for("clients.adm_clients", page=client_page.next_num) if client_page.has_next else None
    prev_url = url_for("clients.adm_clients", page=client_page.prev_num) if client_page.has_prev else None
    return render_template("clients_admin_page.html", title="Clients",
                           clients=client_page.items, page=page, next_url=next_url,
                           prev_url=prev_url)


def _load_client(client_id):
    if client_id == "new":
        return Client()
    if not client_id.isascii() or not client_id.isdigit():
        abort(404)
    return db.get_or_404(Client, int(client_id))


def _client_form(client):
    form = EditClient()
    form.groups.choices = [(g.name, g.name) for g in Group.query.all()]
    form.client = client
    return form


@clients.get("/admin/client/<client_id>")
@roles_required("admin")
def adm_client(client_id):
    client = _load_client(client_id)
    form = _client_form(client)
    form.fill_form(client)
    return render_template("client_admin_page.html", title="Edit Client", client=client, form=form)


@clients.post("/admin/client/<client_id>")
@roles_required("admin")
def adm_client_update(client_id):
    client = _load_client(client_id)
    form = _client_form(client)
    if not form.validate_on_submit():
        flash("Form validation error!", "error")
        return render_template("client_admin_page.html", title="Edit Client", client=client, form=form)
    form.fill_client(client)
    db.session.add(client)
    db.session.commit()
    flash("Client has been updated!", "success")
    return redirect(url_for("clients.adm_client", client_id=client.id))


@clients.post("/admin/client/delete/<int:client_id>")
@roles_required("admin")
def adm_rm_client(client_id):
    db.session.delete(db.get_or_404(Client, client_id))
    db.session.commit()
    return redirect(url_for("clients.adm_clients"))


# API routes used by the door clients


@clients.get("/api/clients/<client_id>/verify/<nfc_id>")
def api_verify_nfc(client_id, nfc_id):
    try:
        authorized = verify_nfc(parse_client_id(client_id), parse_nfc_id(nfc_id))
    except ProtocolError:
        return jsonify({"authorized": "false", "error": "invalid request"}), 400
    return jsonify({"authorized": "true" if authorized else "false"})


@clients.get("/api/clients/<client_id>/deauthorize")
def api_client_deauthorize(client_id):
    try:
        number = parse_client_id(client_id)
    except ProtocolError:
        return jsonify({"error": "invalid client id"}), 400
    client = Client.query.filter_by(client_id=number).first()
    if client is None:
        return jsonify({"error": "unknown client"}), 404
    create_log("INFO", "Client", "De-authorize", f"De-authorized {client.name}")
    return jsonify({})


@sock.route("/clients/socket", bp=clients)
def client_socket(ws):
    current_app.logger.info("Client socket opened")
    try:
        while True:
            raw = ws.receive(timeout=SOCKET_IDLE_SECONDS)
            if raw is None:
                current_app.logger.info("Closing client socket due to inactivity")
                ws.close()
                break
            ws.send(jsonify_text(handle_message(raw, verify_nfc)))
    except ConnectionClosed:
        pass
    current_app.logger.info("Client socket closed")


def jsonify_text(payload):
    return current_app.json.dumps(payload)
