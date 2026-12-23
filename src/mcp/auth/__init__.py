"""Authentication and authorisation (replaces the unmaintained, yanked Flask-User).

Provides Flask-Login wiring plus the ``login_required`` / ``roles_required``
decorators the blueprints use.  Password hashes stay bcrypt (``$2b$``), so hashes
written by Flask-User keep working.
"""
from functools import wraps

from flask import abort
from flask_login import LoginManager, current_user, login_required

__all__ = ["current_user", "init_auth", "login_manager", "login_required", "roles_required"]

login_manager = LoginManager()
login_manager.login_view = "user.login"
login_manager.login_message = "You must be signed in to access this page."
login_manager.login_message_category = "error"
login_manager.session_protection = "strong"


@login_manager.user_loader
def _load_user(user_id):
    from mcp import db
    from mcp.users.models import User
    if not str(user_id).isdigit():
        return None
    return db.session.get(User, int(user_id))


def roles_required(*role_names):
    """Require a signed-in user that holds every role in ``role_names``."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if not set(role_names).issubset(current_user.get_role_names()):
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def init_auth(app):
    login_manager.init_app(app)

    @app.context_processor
    def _inject_app_name():
        return {"app_name": app.config.get("APP_NAME", "MCP")}
