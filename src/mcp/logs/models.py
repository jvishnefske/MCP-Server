import enum

from marshmallow import fields

from mcp import db, ma
from mcp.main.models import BaseModel


class LogLevel(enum.Enum):
    DEBUG = 10
    INFO = 20
    WARNING = 30
    ERROR = 40
    CRITICAL = 50

class Log(BaseModel):
    """
    Basic log template.
    """
    log_level = db.Column(db.Enum(LogLevel), nullable=False)
    log_type = db.Column(db.String(20), nullable=False)
    event_type = db.Column(db.String(20), nullable=False)
    source_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    target_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    details = db.Column(db.String(1024), nullable=True)
    key_id = db.Column(db.String(20), nullable=True)

    def __repr__(self):
        return(f"Log('{self.log_type}')")


# Schema for API JSON serialization
class LogSchema(ma.Schema):
    id = fields.Integer()
    log_level = fields.Enum(LogLevel)
    log_type = fields.String()
    event_type = fields.String()
    source_user_id = fields.Integer()
    target_user_id = fields.Integer()
    key_id = fields.String()
    details = fields.String()


log_schema = LogSchema()
logs_schema = LogSchema(many=True)
