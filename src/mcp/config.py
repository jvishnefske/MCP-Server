"""Runtime configuration.

Every setting comes from the environment (``MCP_*`` variables, normally supplied by
``EnvironmentFile=/etc/makeict/MCP-Server.env`` in the Podman quadlet).  For existing
installs an INI file in the legacy ``config.ini`` layout can be pointed to with
``MCP_CONFIG_FILE``; environment variables win over the file.  Nothing secret lives in
the repository.
"""
import configparser
import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent

_settings = configparser.ConfigParser(interpolation=None)
_config_file = os.environ.get("MCP_CONFIG_FILE")
if _config_file:
    _settings.read(_config_file)


def setting(env_name, section=None, option=None, default=None):
    """Return ``env_name`` from the environment, else ``[section] option`` from the INI file."""
    value = os.environ.get(env_name)
    if value is not None:
        return value
    if section and option and _settings.has_option(section, option):
        return _settings.get(section, option)
    return default


def split_list(value):
    """Split a comma separated setting into a list of non-empty, stripped items."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def as_bool(value):
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


class Config:
    TESTING = False
    SECRET_KEY = setting("MCP_SECRET_KEY", "general", "secret_key")
    SQLALCHEMY_DATABASE_URI = setting("MCP_DATABASE_URL", "Database", "URL",
                                      os.environ.get("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    MAIL_SERVER = setting("MCP_MAIL_SERVER", "email", "mail_server")
    MAIL_PORT = int(setting("MCP_MAIL_PORT", "email", "mail_server_port", "587"))
    MAIL_USERNAME = setting("MCP_MAIL_USERNAME", "email", "username")
    MAIL_PASSWORD = setting("MCP_MAIL_PASSWORD", "email", "password")
    MAIL_USE_TLS = as_bool(setting("MCP_MAIL_USE_TLS", default="true"))
    MAIL_DEFAULT_SENDER = setting("MCP_MAIL_SENDER", "email", "sender_email")
    ADMINS = split_list(setting("MCP_ADMINS", "email", "admins"))

    APP_NAME = setting("MCP_APP_NAME", "general", "app_name", "MCP")

    # Session cookies are only sent over HTTPS unless explicitly disabled for local work.
    SESSION_COOKIE_SECURE = as_bool(setting("MCP_SECURE_COOKIES", default="true"))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    PASSWORD_RESET_MAX_AGE = 1800

    REDIS_URL = setting("MCP_REDIS_URL", default="redis://localhost:6379/0")

    WA_API_KEY = setting("MCP_WA_API_KEY", "wildapricot", "api_key")
    WA_CLIENT_ID = setting("MCP_WA_CLIENT_ID", "wildapricot", "client_id")
    WA_CLIENT_SECRET = setting("MCP_WA_CLIENT_SECRET", "wildapricot", "client_secret")
    WA_SUBDOMAIN = setting("MCP_WA_SUBDOMAIN", "wildapricot", "subdomain", "makeict")

    # Writable state (profile pictures).  Mounted as a volume in the container.
    DATA_DIR = setting("MCP_DATA_DIR", default="/var/lib/mcp")
    BADGE_TEMPLATE_DIR = setting("MCP_BADGE_TEMPLATE_DIR",
                                 default=str(PACKAGE_DIR / "badges" / "static" / "badge_templates"))
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024
