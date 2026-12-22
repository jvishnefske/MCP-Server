from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField
from wtforms.validators import DataRequired, Length, ValidationError

from mcp.groups.models import Group


class EditGroup(FlaskForm):
    name = StringField("Group Name", validators=[DataRequired(), Length(min=2, max=100)])
    description = StringField("Description", validators=[DataRequired(), Length(max=500)])

    submit = SubmitField("Submit")

    group = None

    def validate_name(self, name):
        existing = Group.query.filter_by(name=name.data).first()
        if existing is not None and existing is not self.group:
            raise ValidationError("That group name is taken. Please choose a different one.")
