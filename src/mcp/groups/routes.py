from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from mcp import db
from mcp.auth import roles_required
from mcp.groups.forms import EditGroup
from mcp.groups.models import Group, group_schema, groups_schema
from mcp.logs.routes import create_log

groups = Blueprint("groups", __name__, template_folder="templates")

GROUPS_ENDPOINT = "groups.adm_groups"
GROUP_TEMPLATE = "group_admin_page.html"
CREATE_GROUP = "Create Group"


@groups.get("/admin/groups")
@roles_required("admin")
def adm_groups():
    page = request.args.get("page", 1, type=int)
    group_page = Group.query.order_by(Group.name.asc()).paginate(page=page, per_page=10, error_out=False)
    next_url = url_for(GROUPS_ENDPOINT, page=group_page.next_num) if group_page.has_next else None
    prev_url = url_for(GROUPS_ENDPOINT, page=group_page.prev_num) if group_page.has_prev else None
    return render_template("groups_admin_page.html", title="Groups",
                           groups=group_page.items, page=page, next_url=next_url,
                           prev_url=prev_url)


def _render_group(group, form):
    return render_template(GROUP_TEMPLATE, title="Edit Group", group=group, form=form)


@groups.get("/admin/group/<int:group_id>")
@roles_required("admin")
def adm_group(group_id):
    group = db.get_or_404(Group, group_id)
    form = EditGroup(obj=group)
    form.group = group
    return _render_group(group, form)


@groups.post("/admin/group/<int:group_id>")
@roles_required("admin")
def adm_group_update(group_id):
    group = db.get_or_404(Group, group_id)
    form = EditGroup()
    form.group = group
    if not form.validate_on_submit():
        return _render_group(group, form)
    group.name = form.name.data
    group.description = form.description.data
    db.session.commit()
    flash("Group has been updated!", "success")
    return redirect(url_for("groups.adm_group", group_id=group.id))


def create_group(name, description=None):
    group = Group(name=name, description=description)
    db.session.add(group)
    db.session.commit()
    create_log("INFO", "Admin", CREATE_GROUP, f"Created group '{group.name}'")
    return group


def delete_group(group):
    name = group.name
    db.session.delete(group)
    db.session.commit()
    create_log("INFO", "Admin", "Delete Group", f"Deleted group '{name}'")


def get_groups():
    return Group.query.all()


@groups.get("/admin/group/new")
@roles_required("admin")
def adm_new_group():
    return render_template(GROUP_TEMPLATE, title=CREATE_GROUP, group=None, form=EditGroup())


@groups.post("/admin/group/new")
@roles_required("admin")
def adm_new_group_create():
    form = EditGroup()
    if not form.validate_on_submit():
        return render_template(GROUP_TEMPLATE, title=CREATE_GROUP, group=None, form=form)
    group = create_group(form.name.data, form.description.data)
    flash("Group has been created!", "success")
    return redirect(url_for("groups.adm_group", group_id=group.id))


@groups.post("/admin/group/delete/<int:group_id>")
@roles_required("admin")
def adm_rm_group(group_id):
    delete_group(db.get_or_404(Group, group_id))
    flash("Group has been deleted!", "success")
    return redirect(url_for(GROUPS_ENDPOINT))


@groups.get("/api/groups")
@roles_required("admin")
def api_groups():
    return jsonify(groups_schema.dump(Group.query.all()))


@groups.get("/api/groups/<int:group_id>")
@roles_required("admin")
def api_group(group_id):
    return jsonify(group_schema.dump(db.get_or_404(Group, group_id)))
