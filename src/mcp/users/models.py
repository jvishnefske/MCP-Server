import json
import sys
from time import time

import redis
from flask import current_app
from flask_login import UserMixin
from marshmallow import fields
from sqlalchemy.dialects.mysql import DOUBLE

from mcp import bcrypt, db, ma
from mcp.groups.models import GroupSchema
from mcp.main.models import BaseModel, Task, utcnow


class User(BaseModel, UserMixin):
    """
    Basic user for login and information tracking.
    """
    __tablename__ = 'user'

    username = db.Column(db.String(50), unique=True,
                         nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    email_confirmed_at = db.Column(db.DateTime())
    first_name = db.Column(db.String(30), server_default='')
    last_name = db.Column(db.String(30), server_default='')
    birthdate = db.Column(db.Date, nullable=True, default=None)
    image_file = db.Column(db.String(20), nullable=False,
                           default='default.jpg')
    password = db.Column(db.String(60), nullable=False, server_default='')
    nfc_id = db.Column(db.String(20), nullable=True, default=None, unique=True)
    join_date = db.Column(db.DateTime, nullable=True, default=utcnow)
    background_check_date = db.Column(db.DateTime, nullable=True)
    last_seen = db.Column(db.DateTime)

    active = db.Column('is_active', db.Boolean(), nullable=False,
                       server_default='1')
    updated_date = db.Column(db.DateTime, default=utcnow)

    # Relationships
    roles = db.relationship('Role', secondary='user_roles')
    notifications = db.relationship('Notification', backref='user',
                                    lazy='dynamic')
    tasks = db.relationship('Task', backref='user', lazy='dynamic')

    @property
    def is_active(self):
        return bool(self.active)

    def set_updated_date(self):
        self.updated_date = utcnow()

    def set_password(self, password):
        self.password = bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password):
        if not self.password:
            return False
        try:
            return bcrypt.check_password_hash(self.password, password)
        except ValueError:
            # Malformed stored hash or a password longer than bcrypt accepts.
            return False

    def get_role_names(self):
        return [role.name for role in self.roles]

    def add_notification(self, name, data):
        self.notifications.filter_by(name=name).delete()
        n = Notification(name=name, payload_json=json.dumps(data), user=self)
        db.session.add(n)
        return n

    def launch_task(self, name, description, timeout, *args, **kwargs):
        try:
            rq_job = current_app.task_queue.enqueue(name, *args, job_timeout=timeout, **kwargs)
            task = Task(id=rq_job.get_id(), name=name, description=description,
                        user=self)
            db.session.add(task)
            return task

        except redis.exceptions.ConnectionError:
            current_app.logger.error("Could not connect to Redis Server", exc_info=sys.exc_info())
            return None


    def get_tasks_in_progress(self):
        return Task.query.filter_by(user=self, complete=False).all()

    def get_task_in_progress(self, name):
        return Task.query.filter_by(name=name, user=self,
                                    complete=False).first()

    # Group functions
    def add_group(self, group):
        """
        Add the user to a group.
        """
        if group not in self.groups:
            self.groups.append(group)
            self.set_updated_date()

    def rm_group(self, group):
        """
        remove the user from a group.
        """
        if group in self.groups:
            self.groups.remove(group)
            self.set_updated_date()

    def set_groups(self, groups):
        """
        set the user's groups.
        """
        if self.groups != groups:
            self.groups = groups
            self.set_updated_date()

    def __repr__(self):
        return(f"User('{self.username}', '{self.email}', "
               f"'{self.image_file}', '{self.join_date}')")


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    timestamp = db.Column(DOUBLE, index=True, default=time)
    payload_json = db.Column(db.Text)

    def get_data(self):
        return json.loads(str(self.payload_json))


class Role(db.Model):
    """
    Roles for granting granular access to users.
    """
    __tablename__ = 'roles'
    id = db.Column(db.Integer(), primary_key=True)
    name = db.Column(db.String(50), unique=True)


users_roles = db.Table(
    'user_roles',
    db.Column('user_id', db.Integer(), db.ForeignKey('user.id', ondelete='CASCADE')),
    db.Column('role_id', db.Integer(), db.ForeignKey('roles.id', ondelete='CASCADE')),
)


# Schema for API JSON serialization
class RoleSchema(ma.Schema):
    id = fields.Integer()
    name = fields.String()


role_schema = RoleSchema()
roles_schema = RoleSchema(many=True)


class UserSchema(ma.Schema):
    id = fields.Integer()
    username = fields.String()
    email = fields.String()
    email_confirmed_at = fields.DateTime()
    first_name = fields.String()
    last_name = fields.String()
    birthdate = fields.Date()
    image_file = fields.String()
    nfc_id = fields.String()
    join_date = fields.DateTime()
    last_seen = fields.DateTime()
    active = fields.Boolean()
    groups = fields.List(fields.Nested(GroupSchema))
    roles = fields.List(fields.Nested(RoleSchema))

    _links = ma.Hyperlinks({
        "self": ma.URLFor("users.api_user", values={"user_id": "<id>"}),
        "collection": ma.URLFor("users.api_users"),
    })


user_schema = UserSchema()
users_schema = UserSchema(many=True)
