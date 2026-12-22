"""Door-client API, served as its own WSGI application.

Door clients are not browsers: they hold no session cookie and send no CSRF token. Every request
authenticates with the client's own API token (``Authorization: Bearer <token>``), which a browser
never attaches on its own, so a cross-site page cannot make a request in a client's name.

The device application has no session secret, hence no session: nothing ambient (cookie, login)
can authorise a request there. It keeps CSRF protection on like the browser-facing application, and
it has only GET endpoints (badge checks and the websocket handshake); door clients send events over
the authenticated websocket, so a state-changing HTTP request never reaches this application without
a CSRF token. :class:`DeviceDispatcher` sends the door-client paths here.
"""
import secrets

from flask import Flask
from flask_wtf.csrf import CSRFProtect

from mcp import db

DEVICE_PATH_PREFIXES = ("/api/clients/", "/clients/socket")


def is_device_path(path):
    """True for the URL paths the door clients use."""
    return path.startswith(DEVICE_PATH_PREFIXES)


class DeviceDispatcher:
    """WSGI middleware: door-client paths go to the device app, everything else to the web app."""

    def __init__(self, web_app, device_app):
        self.web_app = web_app
        self.device_app = device_app

    def __call__(self, environ, start_response):
        if is_device_path(environ.get("PATH_INFO", "")):
            return self.device_app(environ, start_response)
        return self.web_app(environ, start_response)


def create_device_app(config):
    """Build the door-client application from the same configuration as the web application."""
    device = Flask("mcp.device")
    device.config.update(config)
    # No session: requests are authorised by the client's API token alone.
    device.config["SECRET_KEY"] = None
    device.config["SESSION_COOKIE_NAME"] = "mcp-device-unused"
    # CSRF stays on. Its key is per process, because no CSRF token is ever issued here: any
    # POST, PUT, PATCH or DELETE that reaches this application is refused.
    device.config["WTF_CSRF_ENABLED"] = True
    device.config["WTF_CSRF_SECRET_KEY"] = secrets.token_hex(32)
    CSRFProtect(device)
    db.init_app(device)

    from mcp.device.routes import device_api
    device.register_blueprint(device_api)
    return device
