from flask import Blueprint, redirect, render_template, url_for

from mcp.auth import current_user, roles_required

main = Blueprint("main", __name__, template_folder="templates")


@main.get("/")
@main.get("/home")
def home():
    if current_user.is_authenticated and "admin" in current_user.get_role_names():
        return redirect(url_for("main.admin_dashboard"))
    return redirect(url_for("user.login"))


@main.get("/about")
def about():
    return render_template("about.html", title="About")


@main.get("/admin")
@roles_required("admin")
def admin_dashboard():
    return render_template("admin_dashboard.html", title="Admin Dashboard")
