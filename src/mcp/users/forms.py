from datetime import datetime

from flask import current_app
from flask_login import current_user
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import BooleanField, DateField, HiddenField, SelectMultipleField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, Length, Optional, ValidationError

from mcp.groups.models import Group
from mcp.main.forms import select_multi_checkbox
from mcp.main.models import utcnow
from mcp.users.models import User
from mcp.users.utils import save_picture

TRACKED_FIELDS = ("username", "email", "first_name", "last_name", "birthdate", "nfc_id", "active",
                  "image_file", "background_check_date")


class UpdateAccountForm(FlaskForm):
    user = current_user
    username = StringField('Username',
                           validators=[DataRequired(), Length(min=2, max=50)])
    email = StringField('Email',
                        validators=[DataRequired(), Email(), Length(max=120)])
    first_name = StringField('First Name',
                             validators=[DataRequired(), Length(max=30)])
    last_name = StringField('Last Name',
                            validators=[DataRequired(), Length(max=30)])
    birthdate = DateField('Birthdate',
                          validators=[Optional()])
    active = BooleanField('Active')
    picture = FileField('Profile Picture',
                        validators=[FileAllowed(['jpg', 'png'])])
    camera_data = HiddenField('Camera Data')
    background_check_date = DateField('Background Check', validators=[Optional()])
    nfc_id = StringField('NFC ID', validators=[Optional(), Length(max=20)])

    groups = SelectMultipleField('Groups', choices=[], widget=select_multi_checkbox)

    submit = SubmitField('Update')

    def validate_username(self, username):
        if username.data != self.user.username:
            user = User.query.filter_by(username=username.data).first()
            if user:
                raise ValidationError('That username is taken.'
                                      'Please choose a different one.')

    def validate_email(self, email):
        if email.data != self.user.email:
            user = User.query.filter_by(email=email.data).first()
            if user:
                raise ValidationError('That email is taken. '
                                      'Please choose a different one.')

    def validate_birthdate(self, birthdate):
        if birthdate.data and birthdate.data > utcnow().date():
            raise ValidationError('Unless you are a time traveler, '
                                  'your birthdate is incorrect.')

    def populate(self, user):
        self.groups.default = [group.name for group in user.groups]
        self.process()

        self.username.data = user.username
        self.email.data = user.email
        self.first_name.data = user.first_name
        self.last_name.data = user.last_name
        self.birthdate.data = user.birthdate
        self.nfc_id.data = user.nfc_id
        self.active.data = user.active
        self.picture.data = user.image_file
        self.background_check_date.data = user.background_check_date

    def fill_user(self, user):
        before = {name: getattr(user, name) for name in TRACKED_FIELDS}
        if self.picture.data:
            user.image_file = save_picture(self.picture.data)
        elif self.camera_data.data:
            user.image_file = save_picture(self.camera_data.data)
        user.username = self.username.data
        user.email = self.email.data
        user.first_name = self.first_name.data
        user.last_name = self.last_name.data
        user.birthdate = self.birthdate.data
        user.nfc_id = self.nfc_id.data if self.nfc_id.data else None
        user.active = self.active.data
        user.set_groups([group for group in (Group.query.filter_by(name=name).first() for name in self.groups.data)
                         if group is not None])
        # The column stores a datetime, the form edits a date.
        if self.background_check_date.data:
            user.background_check_date = datetime.combine(self.background_check_date.data, datetime.min.time())

        if any(getattr(user, name) != value for name, value in before.items()):
            user.set_updated_date()
            current_app.logger.debug("Change detected for user %s", user.id)
        else:
            current_app.logger.debug("No changes to user %s", user.id)


class UserSearchForm(FlaskForm):
    query = StringField('Search', validators=[Length(max=200)])
