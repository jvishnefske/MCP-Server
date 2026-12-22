"""Makerspace Control Program: door access server."""
import importlib
import logging
import os
import sys
from logging.handlers import SMTPHandler

import rq
from flask import Flask
from flask.logging import default_handler
from flask_bcrypt import Bcrypt
from flask_mail import Mail
from flask_marshmallow import Marshmallow
from flask_migrate import Migrate
from flask_sock import Sock
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from redis import Redis

from mcp.config import Config

db = SQLAlchemy()
ma = Marshmallow()
migrate = Migrate()
bcrypt = Bcrypt()
mail = Mail()
sock = Sock()
csrf = CSRFProtect()

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                              "migrations")


def _configure_logging(app):
    if app.testing:
        return
    app.logger.removeHandler(default_handler)
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]"))
    stream.setLevel(logging.INFO)
    app.logger.addHandler(stream)
    app.logger.setLevel(logging.INFO)

    if app.config.get("MAIL_SERVER") and app.config.get("ADMINS"):
        credentials = None
        if app.config.get("MAIL_USERNAME") or app.config.get("MAIL_PASSWORD"):
            credentials = (app.config["MAIL_USERNAME"], app.config["MAIL_PASSWORD"])
        secure = () if app.config.get("MAIL_USE_TLS") else None
        mail_handler = SMTPHandler(
            mailhost=(app.config["MAIL_SERVER"], app.config["MAIL_PORT"]),
            fromaddr=app.config["MAIL_DEFAULT_SENDER"],
            toaddrs=app.config["ADMINS"], subject="MCP Failure",
            credentials=credentials, secure=secure)
        mail_handler.setLevel(logging.ERROR)
        app.logger.addHandler(mail_handler)


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("MCP_SECRET_KEY must be set (environment or MCP_CONFIG_FILE)")
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("MCP_DATABASE_URL must be set (environment or MCP_CONFIG_FILE)")

    db.init_app(app)
    ma.init_app(app)
    migrate.init_app(app, db, directory=MIGRATIONS_DIR)
    bcrypt.init_app(app)
    mail.init_app(app)
    sock.init_app(app)
    csrf.init_app(app)

    from mcp.auth import init_auth
    init_auth(app)

    app.redis = Redis.from_url(app.config["REDIS_URL"])
    app.task_queue = rq.Queue("mcp-tasks", connection=app.redis)

    from mcp.auth.routes import auth
    from mcp.badges.routes import badges
    from mcp.clients.routes import clients
    from mcp.errors.handlers import errors
    from mcp.groups.routes import groups
    from mcp.logs.routes import logs
    from mcp.main.routes import main
    from mcp.users.routes import users
    from mcp.wildapricot.routes import wildapricot

    importlib.import_module("mcp.wildapricot.cli")  # attaches the "flask wildapricot" commands
    importlib.import_module("mcp.clients.cli")  # attaches the "flask clients" commands
    for blueprint in (auth, users, main, errors, groups, clients, logs, wildapricot, badges):
        app.register_blueprint(blueprint)

    # Door clients are served by a separate, session-less app that authenticates each request with
    # the client's API token; every view of this browser-facing app stays under CSRF protection.
    from mcp.device import DeviceDispatcher, create_device_app
    device_app = create_device_app(app.config)
    app.wsgi_app = DeviceDispatcher(app.wsgi_app, device_app)
    app.device_app = device_app

    _configure_logging(app)
    _configure_logging(device_app)
    app.logger.info("Makerspace Control Program startup")
    return app
