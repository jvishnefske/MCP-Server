"""Validation of the admin page's JSON requests to ``/rpc/wildapricot/*``."""
from marshmallow import Schema, ValidationError, fields, validate

MAX_IDS = 1000


class PullRequestSchema(Schema):
    user_ids = fields.List(fields.Integer(strict=True, validate=validate.Range(min=1, max=2**31 - 1)),
                           load_default=None, allow_none=True, validate=validate.Length(max=MAX_IDS))
    updated_since = fields.Integer(strict=True, load_default=None, allow_none=True,
                                   validate=validate.Range(min=0, max=36500))


class PushRequestSchema(Schema):
    user_ids = fields.List(fields.Integer(strict=True, validate=validate.Range(min=1, max=2**31 - 1)),
                           load_default=None, allow_none=True, validate=validate.Length(max=MAX_IDS))


pull_request_schema = PullRequestSchema()
push_request_schema = PushRequestSchema()


def parse_rpc_payload(schema, payload):
    """Validate a JSON body (``None`` means "no options"); raise ValidationError otherwise."""
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ValidationError("request body must be a JSON object")
    return schema.load(payload)
