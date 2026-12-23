from flask import current_app
from marshmallow import fields

from mcp import db, ma
from mcp.main.models import BaseModel


class WildapricotUser(BaseModel):
    """
    User information pulled from Wildapricot
    """
    __tablename__ = 'wildapricot_user'

    wildapricot_user_id = db.Column(db.Integer, nullable=True)
    mcp_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    last_sync_time = db.Column(db.DateTime, nullable=True)

    def url(self):
        sub = current_app.config["WA_SUBDOMAIN"]
        return f"https://{sub}.wildapricot.org/admin/contacts/details/?contactId={self.wildapricot_user_id}"

class WildapricotGroup(BaseModel):
    """
    Group information pulled from Wildapricot
    """
    __tablename__ = 'wildapricot_group'

    wildapricot_group_id = db.Column(db.Integer, nullable=True)
    mcp_group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=True)

# Schema for API JSON serialization
class WildapricotUserSchema(ma.Schema):
    wildapricot_user_id = fields.Integer()
    mcp_user_id = fields.Integer()


class WildapricotGroupSchema(ma.Schema):
    wildapricot_group_id = fields.Integer()
    mcp_group_id = fields.Integer()


wildapricot_user_schema = WildapricotUserSchema()
wildapricot_users_schema = WildapricotUserSchema(many=True)

wildapricot_group_schema = WildapricotGroupSchema()
wildapricot_groups_schema = WildapricotGroupSchema(many=True)
