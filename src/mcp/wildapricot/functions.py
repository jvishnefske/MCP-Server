from functools import lru_cache

from flask import current_app
from sqlalchemy.exc import PendingRollbackError

from mcp import db
from mcp.groups.models import Group
from mcp.main.models import utcnow
from mcp.main.tasks import run_as_task, set_task_progress
from mcp.users.models import User
from mcp.wildapricot.models import WildapricotGroup, WildapricotUser

from .wildapricot_api import WaApiClient

INACTIVE_LEVELS = {"Non-Member", "Recurring donor ($10/mo x 12)"}
ACTIVE_STATUSES = {"Active", "PendingRenewal"}
MAX_USERNAME = 50
BACKGROUND_CHECK_FIELD = "Background Check Date"


@lru_cache(maxsize=1)
def _client(client_id, client_secret, api_key):
    client = WaApiClient(client_id, client_secret)
    client.authenticate_with_apikey(api_key)
    return client


def wa_api():
    """Authenticated Wild Apricot client, created on first use (never at import time)."""
    config = current_app.config
    if not config.get("WA_API_KEY"):
        raise RuntimeError("MCP_WA_API_KEY is not configured")
    return _client(config.get("WA_CLIENT_ID"), config.get("WA_CLIENT_SECRET"), config["WA_API_KEY"])


def build_contact_filter(updated_since=None, wa_ids=()):
    """Build the URL-encoded ``$filter`` expression for ``Contacts``.

    ``updated_since`` is an already formatted WA date string; ``wa_ids`` are integers.
    """
    parts = []
    if updated_since:
        parts.append(f"'Profile%20last%20updated'%20ge%20{updated_since}")
    ids = [int(wa_id) for wa_id in wa_ids]
    if ids:
        parts.append("(" + "%20OR%20".join(f"'Id'%20eq%20{wa_id}%20" for wa_id in ids) + ")")
    return "%20AND%20".join(parts)


def is_active_member(contact):
    """Door access needs a paying level, an active status and no suspension."""
    level = contact.get("MembershipLevel")
    if not isinstance(level, dict):
        return False
    return (level.get("Name") not in INACTIVE_LEVELS
            and contact.get("Status") in ACTIVE_STATUSES
            and not contact.get("Suspended member", False))


def default_username(contact):
    return f"{contact.get('FirstName') or ''}{contact.get('LastName') or ''}{contact['Id']}"[:MAX_USERNAME]


def flatten_fields(contact):
    return {field["FieldName"]: field.get("Value") for field in contact.get("FieldValues", [])}


def pull_groups():
    api = wa_api()
    synced = {group.wildapricot_group_id: group for group in WildapricotGroup.query.all()}

    for wa_group in api.GetMemberGroups():
        link = synced.get(wa_group["Id"])
        mcp_group = db.session.get(Group, link.mcp_group_id) if link else None
        if mcp_group is None:
            mcp_group = Group()
        mcp_group.name = wa_group["Name"]
        mcp_group.description = wa_group["Description"]
        db.session.add(mcp_group)

        if link is None:
            db.session.commit()
            db.session.add(WildapricotGroup(id=wa_group["Id"], wildapricot_group_id=wa_group["Id"],
                                            mcp_group_id=mcp_group.id))

    db.session.commit()


def _commit():
    try:
        db.session.commit()
    except PendingRollbackError:
        db.session.rollback()


def _apply_contact(api, mcp_user, contact, fields):
    mcp_user.first_name = contact["FirstName"]
    mcp_user.last_name = contact["LastName"]
    mcp_user.email = contact["Email"]
    if fields.get("DOB"):
        mcp_user.birthdate = api.WADateToDateTime(fields["DOB"])
    if fields.get("KeyID"):
        mcp_user.nfc_id = fields["KeyID"]
    if fields.get(BACKGROUND_CHECK_FIELD):
        mcp_user.background_check_date = api.WADateToDateTime(fields[BACKGROUND_CHECK_FIELD])
    mcp_user.active = is_active_member(contact)


def _sync_groups(mcp_user, fields, is_new_user):
    synced_wa_group_ids = []
    for group in fields.get("Group participation") or []:
        synced_wa_group_ids.append(group["Id"])
        link = db.session.get(WildapricotGroup, group["Id"])
        mcp_group = db.session.get(Group, link.mcp_group_id) if link else None
        if mcp_group is not None:
            mcp_group.add_user(mcp_user)

    if not is_new_user:
        # Remove the user from any WA groups that they are no longer a part of
        links = {link.mcp_group_id: link.id for link in WildapricotGroup.query.all()}
        stale = [group for group in mcp_user.groups
                 if group.id in links and links[group.id] not in synced_wa_group_ids]
        for group in stale:
            group.rm_user(mcp_user)


def pull_users(user_ids=None, updated_since=None):
    api = wa_api()
    set_task_progress(0)
    wa_ids = []
    for mcp_id in user_ids or []:
        link = WildapricotUser.query.filter_by(mcp_user_id=mcp_id).first()
        if link is not None:
            wa_ids.append(link.wildapricot_user_id)
    if user_ids and not wa_ids:  # MCP ids were provided but no corresponding WA ids were found
        set_task_progress(100, "failed")
        return False

    since = api.DateTimeToWADate(updated_since) if updated_since else None
    contacts = api.GetFilteredContacts(build_contact_filter(since, wa_ids))
    current_app.logger.info("Pulled %d contacts from Wild Apricot", len(contacts))

    for num, contact in enumerate(contacts, start=1):
        set_task_progress(int((num / len(contacts)) * 100))
        if not contact.get("Email"):
            current_app.logger.info("WA Contact #%s has no email address; skipping", contact["Id"])
            continue
        fields = flatten_fields(contact)

        wa_user = WildapricotUser.query.filter_by(wildapricot_user_id=contact["Id"]).first()
        mcp_user = db.session.get(User, wa_user.mcp_user_id) if wa_user else None
        is_new_user = mcp_user is None
        if is_new_user:
            mcp_user = User(username=default_username(contact))

        _apply_contact(api, mcp_user, contact, fields)

        if is_new_user:
            db.session.add(mcp_user)
            _commit()

        _sync_groups(mcp_user, fields, is_new_user)

        if wa_user is None:
            wa_user = WildapricotUser(id=contact["Id"], wildapricot_user_id=contact["Id"], mcp_user_id=mcp_user.id)
            db.session.add(wa_user)
        wa_user.last_sync_time = utcnow()
        _commit()
    set_task_progress(100)
    return True


def sync_groups_then_pull_users(*args, **kwargs):
    pull_groups()
    return pull_users(*args, **kwargs)


def pull_users_task(*args, **kwargs):
    run_as_task(sync_groups_then_pull_users, *args, **kwargs)


def _update_contact_fields(api, wa_contact, mcp_user, wa_group_ids):
    wa_contact["FirstName"] = mcp_user.first_name
    wa_contact["LastName"] = mcp_user.last_name
    wa_contact["Email"] = mcp_user.email
    for field in wa_contact["FieldValues"]:
        if field["FieldName"] == "DOB" and mcp_user.birthdate:
            field["Value"] = api.DateTimeToWADate(mcp_user.birthdate)
        if field["FieldName"] == "KeyID":
            field["Value"] = mcp_user.nfc_id
        if field.get("SystemCode") == "Groups":
            field["Value"] = [{"Id": group_id} for group_id in wa_group_ids]
        if field["FieldName"] == BACKGROUND_CHECK_FIELD and mcp_user.background_check_date:
            field["Value"] = api.DateTimeToWADate(mcp_user.background_check_date)


def push_users(user_ids):
    api = wa_api()
    user_ids = list(user_ids or [])
    links = {link.mcp_group_id: link.id for link in WildapricotGroup.query.all()}
    for num, user_id in enumerate(user_ids, start=1):
        set_task_progress(int(((num - 1) / len(user_ids)) * 100))
        mcp_user = db.session.get(User, user_id)
        wa_user = WildapricotUser.query.filter_by(mcp_user_id=user_id).first()
        if mcp_user is None or wa_user is None:  # not associated with a WA contact
            continue

        wa_contact = api.GetContactById(wa_user.wildapricot_user_id)
        wa_group_ids = [links[group.id] for group in mcp_user.groups if group.id in links]
        _update_contact_fields(api, wa_contact, mcp_user, wa_group_ids)

        api.UpdateContact(wa_contact["Id"], wa_contact)
        wa_user.last_sync_time = utcnow()
        db.session.commit()

    set_task_progress(100)
    return True


def sync_groups_then_push_users(*args, **kwargs):
    pull_groups()
    return push_users(*args, **kwargs)


def push_users_task(*args, **kwargs):
    run_as_task(sync_groups_then_push_users, *args, **kwargs)
