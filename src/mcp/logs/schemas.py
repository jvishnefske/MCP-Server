"""Validation of log entries door clients send over their socket (``{"message": "log", "entry": ...}``)."""
from marshmallow import Schema, ValidationError, fields, pre_load, validate

from mcp.logs.models import LogLevel

LEVEL_NAMES = [level.name for level in LogLevel]


class LogInputSchema(Schema):
    log_level = fields.String(required=True, validate=validate.OneOf(LEVEL_NAMES))
    log_type = fields.String(required=True, validate=validate.Length(min=1, max=20))
    event_type = fields.String(required=True, validate=validate.Length(min=1, max=20))
    details = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=1024))
    key_id = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=20))
    source_user_id = fields.Integer(load_default=None, allow_none=True, strict=True,
                                    validate=validate.Range(min=1, max=2**31 - 1))
    target_user_id = fields.Integer(load_default=None, allow_none=True, strict=True,
                                    validate=validate.Range(min=1, max=2**31 - 1))

    @pre_load
    def _normalise_level(self, data, **_kwargs):
        if isinstance(data, dict) and isinstance(data.get("log_level"), str):
            data = dict(data)
            data["log_level"] = data["log_level"].strip().upper()
        return data


log_input_schema = LogInputSchema()


def parse_log_payload(payload):
    """Return validated keyword arguments for ``Log``; raise ValidationError otherwise."""
    if not isinstance(payload, dict):
        raise ValidationError("log entry must be a JSON object")
    data = log_input_schema.load(payload)
    data["log_level"] = LogLevel[data["log_level"]]
    return data
