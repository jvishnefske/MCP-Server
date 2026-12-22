"""Door-client API, served as its own WSGI application.

Door clients are not browsers: they hold no session cookie and send no CSRF token. Every request
authenticates with the client's own API token (``Authorization: Bearer <token>``), which a browser
never attaches on its own, so a cross-site page cannot make a request in a client's name.

The device application has no secret key, hence no session: nothing ambient (cookie, login) can
authorise a request there. The browser-facing application keeps global CSRF protection for every
one of its views; :class:`DeviceDispatcher` sends the door-client paths to this application instead.
"""
from flask import Flask

from mcp import db

DEVICE_PATH_PREFIXES = ("/api/clients/", "/clients/socket")
DEVICE_PATHS = frozenset({"/api/logs", "/api/logs/"})


def is_device_path(path):
    """True for the URL paths the door clients use."""
    return path in DEVICE_PATHS or path.startswith(DEVICE_PATH_PREFIXES)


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
    db.init_app(device)

    from mcp.device.routes import device_api
    device.register_blueprint(device_api)
    return device
