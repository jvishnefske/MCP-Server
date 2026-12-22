from datetime import timedelta

from flask import Blueprint, jsonify, render_template, request
from marshmallow import ValidationError

from mcp import db
from mcp.auth import current_user, roles_required
from mcp.main.models import utcnow
from mcp.users.models import User
from mcp.wildapricot.models import WildapricotUser, wildapricot_user_schema
from mcp.wildapricot.schemas import parse_rpc_payload, pull_request_schema, push_request_schema

wildapricot = Blueprint("wildapricot", __name__, template_folder="templates")

PULL_TASK = "mcp.wildapricot.functions.pull_users_task"
PUSH_TASK = "mcp.wildapricot.functions.push_users_task"


@wildapricot.get("/admin/wildapricot")
@roles_required("admin")
def adm_wildapricot():
    # users who have local changes that haven't been synced to WA
    unsynced = User.query.join(WildapricotUser, WildapricotUser.mcp_user_id == User.id) \
        .filter(User.updated_date > WildapricotUser.last_sync_time).all()
    return render_template("wildapricot_admin_page.html", title="Wildapricot", unsynced_users=unsynced)


def _launch(task_name, description, timeout, **kwargs):
    if current_user.get_task_in_progress(task_name):
        return jsonify({"status": "failure", "error": "a task of this kind is already running"}), 409
    if current_user.launch_task(task_name, description, timeout, **kwargs) is None:
        return jsonify({"status": "failure", "error": "task queue unavailable"}), 503
    db.session.commit()
    return jsonify({"status": "success"})


@wildapricot.post("/rpc/wildapricot/pull")
@roles_required("admin")
def rpc_wildapricot_pull():
    try:
        options = parse_rpc_payload(pull_request_schema, request.get_json(silent=True))
    except ValidationError as err:
        return jsonify({"status": "failure", "error": err.messages}), 422
    updated_since = None
    if options.get("updated_since") is not None:
        updated_since = utcnow() - timedelta(days=options["updated_since"])
    return _launch(PULL_TASK, "Pulling user info from WA: ", 600,
                   user_ids=options.get("user_ids"), updated_since=updated_since)


@wildapricot.post("/rpc/wildapricot/push")
@roles_required("admin")
def rpc_wildapricot_push():
    try:
        options = parse_rpc_payload(push_request_schema, request.get_json(silent=True))
    except ValidationError as err:
        return jsonify({"status": "failure", "error": err.messages}), 422
    return _launch(PUSH_TASK, "Pushing user info to WA: ", 180, user_ids=options.get("user_ids"))


@wildapricot.get("/api/wildapricot/users/<int:user_id>")
@roles_required("admin")
def api_wildapricot_user(user_id):
    wa_user = WildapricotUser.query.filter_by(mcp_user_id=user_id).first_or_404()
    return jsonify(wildapricot_user_schema.dump(wa_user))
