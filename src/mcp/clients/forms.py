from flask_wtf import FlaskForm
from wtforms import IntegerField, SelectMultipleField, StringField, SubmitField
from wtforms.validators import DataRequired, Length, NumberRange, ValidationError

from mcp.clients.models import Client
from mcp.clients.protocol import MAX_CLIENT_ID
from mcp.groups.models import Group
from mcp.main.forms import select_multi_checkbox


class EditClient(FlaskForm):
    name = StringField("Client Name", validators=[DataRequired(), Length(min=2, max=32)])
    description = StringField("Description", validators=[DataRequired(), Length(max=500)])
    client_id = IntegerField("Client ID", validators=[DataRequired(), NumberRange(min=0, max=MAX_CLIENT_ID)])

    groups = SelectMultipleField("Groups", choices=[], widget=select_multi_checkbox)

    submit = SubmitField("Submit")

    client = None

    def validate_client_id(self, client_id):
        existing = Client.query.filter_by(client_id=client_id.data).first()
        if existing is not None and existing is not self.client:
            raise ValidationError("That client ID is taken. Please choose a different one.")

    def fill_form(self, client):
        self.groups.default = [group.name for group in client.groups]
        self.process()

        self.name.data = client.name
        self.description.data = client.description
        self.client_id.data = client.client_id

        self.client = client

    def fill_client(self, client):
        client.name = self.name.data
        client.description = self.description.data
        client.client_id = self.client_id.data
        client.groups = [group for group in (Group.query.filter_by(name=name).first() for name in self.groups.data)
                         if group is not None]
