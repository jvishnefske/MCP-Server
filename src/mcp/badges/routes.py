from flask import Blueprint, abort, jsonify, render_template

from mcp.auth import roles_required
from mcp.badges.functions import BadgeTemplateMissing, generate_badge, list_badge_templates

badges = Blueprint("badges", __name__, template_folder="templates")

DEFAULT_TEMPLATE = "member2.svg"


@badges.get("/admin/badges")
@roles_required("admin")
def adm_badges():
    return render_template("badges_admin_page.html", title="Badges", templates=list_badge_templates())


@badges.get("/api/user/<int:user_id>/badge")
@roles_required("admin")
def api_badges(user_id):
    try:
        badge = generate_badge(user_id, DEFAULT_TEMPLATE)
    except BadgeTemplateMissing:
        return jsonify({"error": "badge template is not installed"}), 404
    if badge is None:
        abort(404)
    return jsonify({"svg": str(badge)})
