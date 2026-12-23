from flask import Blueprint, abort, flash, make_response, redirect, render_template, request, url_for

from mcp import db
from mcp.auth import roles_required
from mcp.clients.forms import EditClient
from mcp.clients.models import Client
from mcp.groups.models import Group
from mcp.logs.routes import create_log

clients = Blueprint("clients", __name__, template_folder="templates")

CLIENTS_ENDPOINT = "clients.adm_clients"


@clients.get("/admin/clients")
@roles_required("admin")
def adm_clients():
    page = request.args.get("page", 1, type=int)
    client_page = Client.query.order_by(Client.name.asc()).paginate(page=page, per_page=10, error_out=False)
    next_url = url_for(CLIENTS_ENDPOINT, page=client_page.next_num) if client_page.has_next else None
    prev_url = url_for(CLIENTS_ENDPOINT, page=client_page.prev_num) if client_page.has_prev else None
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
    return redirect(url_for(CLIENTS_ENDPOINT))


@clients.post("/admin/client/<int:client_id>/token")
@roles_required("admin")
def adm_client_token(client_id):
    """Issue a new API token for a door client and show it once; only its digest is stored."""
    client = db.get_or_404(Client, client_id)
    token = client.issue_api_token()
    db.session.commit()
    create_log("INFO", "Admin", "Client Token", f"Issued a new API token for {client.name}")
    response = make_response(render_template("client_token.html", title="Client API token",
                                             client=client, token=token))
    response.headers["Cache-Control"] = "no-store"
    return response
