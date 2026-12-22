from flask import Blueprint, jsonify, render_template, request, url_for
from marshmallow import ValidationError
from sqlalchemy.exc import IntegrityError

from mcp import db
from mcp.auth import roles_required
from mcp.logs.models import Log, LogLevel
from mcp.logs.schemas import parse_log_payload

logs = Blueprint("logs", __name__, template_folder="templates")


@logs.get("/admin/logs")
@roles_required("admin")
def adm_logs():
    page = request.args.get("page", 1, type=int)
    log_page = Log.query.order_by(Log.created_date.desc()).paginate(page=page, per_page=25, error_out=False)
    next_url = url_for("logs.adm_logs", page=log_page.next_num) if log_page.has_next else None
    prev_url = url_for("logs.adm_logs", page=log_page.prev_num) if log_page.has_prev else None
    return render_template("logs_admin_page.html", title="Logs",
                           logs=log_page.items, page=page, next_url=next_url,
                           prev_url=prev_url)


@logs.post("/api/logs/")
def api_logs():
    try:
        data = parse_log_payload(request.get_json(silent=True))
    except ValidationError as err:
        return jsonify({"Error": err.messages}), 422
    db.session.add(Log(**data))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"Error": "unknown user id"}), 422
    return jsonify({"Status": "Success"})


def create_log(level, log_type, event_type, details=None, source_user=None, target_user=None, key_id=None):
    """Record a server-side event; truncates free text to the column sizes."""
    entry = Log(log_level=LogLevel[level], log_type=log_type[:20], event_type=event_type[:20],
                details=details[:1024] if details else None,
                source_user_id=source_user.id if source_user is not None else None,
                target_user_id=target_user.id if target_user is not None else None,
                key_id=key_id[:20] if key_id else None)
    db.session.add(entry)
    db.session.commit()
    return entry
