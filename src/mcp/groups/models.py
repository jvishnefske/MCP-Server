import contextlib

from marshmallow import fields

from mcp import db, ma
from mcp.main.models import BaseModel

user_group = db.Table(
    'user_group',
    db.Column('group_id', db.Integer, db.ForeignKey('group.id'), primary_key=True),
    db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
    extend_existing=True
)


class Group(BaseModel):
    """
    Basic user groups.
    """
    __tablename__ = 'group'

    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(500), nullable=True)

    # Relationships
    users = db.relationship('User', secondary=user_group, lazy='subquery',
                            backref=db.backref('groups', lazy=False))

    def __repr__(self):
        return(f"Group('{self.name}')")

    def add_user(self, user):
        """
        Add a user to the group.
        """
        if user not in self.users:
            self.users.append(user)

    def rm_user(self, user):
        """
        remove a user from the group.
        """
        with contextlib.suppress(ValueError):
            self.users.remove(user)


# Schema for API JSON serialization
class GroupSchema(ma.Schema):
    id = fields.Integer()
    name = fields.String()
    description = fields.String()


group_schema = GroupSchema()
groups_schema = GroupSchema(many=True)
