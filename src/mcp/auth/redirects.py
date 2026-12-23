"""Open-redirect protection for the ``next`` parameter of the sign-in page."""
from urllib.parse import urlsplit

MAX_REDIRECT_LENGTH = 2048


def is_safe_redirect(target):
    """Return True when ``target`` is a same-site, path-only URL such as ``/admin?page=2``.

    Absolute URLs, scheme-relative URLs (``//host``), backslash tricks (``/\\host``),
    control characters and anything that is not a plain string are rejected.
    """
    if not isinstance(target, str) or not target or len(target) > MAX_REDIRECT_LENGTH:
        return False
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in target):
        return False
    if not target.startswith("/") or target.startswith("//") or "\\" in target:
        return False
    try:
        parts = urlsplit(target)
    except ValueError:
        return False
    return not parts.scheme and not parts.netloc
