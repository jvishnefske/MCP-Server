import os
from datetime import timedelta

from flask import (
    Blueprint,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from sqlalchemy import and_, or_
from werkzeug.utils import secure_filename

from mcp import db
from mcp.auth import current_user, login_required, roles_required
from mcp.groups.models import Group
from mcp.main.models import utcnow
from mcp.users.forms import UpdateAccountForm, UserSearchForm
from mcp.users.models import Notification, User, user_schema, users_schema
from mcp.users.utils import InvalidPicture, profile_pics_dir

users = Blueprint("users", __name__, template_folder="templates")

MAX_SEARCH_TERMS = 10


@users.before_app_request
def before_request():
    if current_user.is_authenticated:
        now = utcnow()
        if not current_user.last_seen or now - current_user.last_seen > timedelta(minutes=1):
            current_user.last_seen = now
            db.session.commit()


@users.get("/account")
@login_required
def account():
    return redirect(url_for("users.adm_user", user_id=current_user.id))


@users.get("/profile_pics/<filename>")
@login_required
def profile_pic(filename):
    safe_name = secure_filename(filename)
    directory = profile_pics_dir()
    if safe_name and os.path.isfile(os.path.join(directory, safe_name)):
        return send_from_directory(directory, safe_name)
    return send_from_directory(os.path.join(current_app.static_folder, "profile_pics"), "default.jpg")


def build_user_filter(query_text):
    """Every whitespace separated term must match email, first/last name or NFC id."""
    search_fields = [User.email, User.first_name, User.last_name, User.nfc_id]
    conditions = [or_(*[field.contains(term, autoescape=True) for field in search_fields])
                  for term in query_text.split()[:MAX_SEARCH_TERMS]]
    return and_(*conditions)


def _render_users(page, qfilter):
    query = User.query.order_by(User.last_name.asc())
    if qfilter:
        user_page = query.filter(build_user_filter(qfilter)).paginate(page=page, per_page=100, error_out=False)
    else:
        user_page = query.paginate(page=page, per_page=20, error_out=False)
    next_url = url_for("users.adm_users", page=user_page.next_num, filter=qfilter) if user_page.has_next else None
    prev_url = url_for("users.adm_users", page=user_page.prev_num, filter=qfilter) if user_page.has_prev else None

    return render_template("users_admin_page.html", title="Users",
                           users=user_page.items, page=page, next_url=next_url,
                           prev_url=prev_url, form=UserSearchForm())


@users.get("/admin/users")
@roles_required("admin")
def adm_users():
    return _render_users(request.args.get("page", 1, type=int), request.args.get("filter"))


@users.post("/admin/users")
@roles_required("admin")
def adm_users_search():
    return _render_users(1, request.form.get("query") or request.args.get("filter"))


def _user_form(user, all_groups):
    form = UpdateAccountForm()
    form.groups.choices = [(g.name, g.name) for g in all_groups]
    form.user = user
    return form


def _render_user(user, all_groups, form):
    return render_template("user_admin_page.html", title="Edit User", user=user, all_groups=all_groups, form=form)


@users.get("/admin/user/<int:user_id>")
@roles_required("admin")
def adm_user(user_id):
    all_groups = Group.query.all()
    user = db.get_or_404(User, user_id)
    form = _user_form(user, all_groups)
    form.populate(user)
    return _render_user(user, all_groups, form)


@users.post("/admin/user/<int:user_id>")
@roles_required("admin")
def adm_user_update(user_id):
    all_groups = Group.query.all()
    user = db.get_or_404(User, user_id)
    form = _user_form(user, all_groups)
    if form.validate_on_submit():
        try:
            form.fill_user(user)
        except InvalidPicture as exc:
            db.session.rollback()
            flash(f"Picture not saved: {exc}", "error")
        else:
            db.session.commit()
            flash("User account has been updated!", "success")
            return redirect(url_for("users.adm_user", user_id=user.id))
    return _render_user(user, all_groups, form)


@users.get("/api/users")
@roles_required("admin")
def api_users():
    return jsonify(users_schema.dump(User.query.all()))


@users.get("/api/users/<int:user_id>")
@roles_required("admin")
def api_user(user_id):
    return jsonify(user_schema.dump(db.get_or_404(User, user_id)))


@users.get("/api/users/<int:user_id>/notifications")
@login_required
def notifications(user_id):
    since = request.args.get("since", 0.0, type=float)
    query = current_user.notifications.filter(Notification.timestamp > since).order_by(Notification.timestamp.asc())
    return jsonify([{"name": n.name, "data": n.get_data(), "timestamp": n.timestamp} for n in query])
