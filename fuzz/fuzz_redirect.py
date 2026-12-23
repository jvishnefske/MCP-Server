"""Fuzz the sign-in page's open-redirect guard (mcp.auth.redirects)."""
import sys
from urllib.parse import urljoin, urlsplit

import atheris

with atheris.instrument_imports():
    from mcp.auth.redirects import is_safe_redirect

BASE = "https://mcp.example.org/login"


def fuzz_one_input(data):
    try:
        target = data.decode("utf-8")
    except UnicodeDecodeError:
        return
    if not is_safe_redirect(target):
        return
    # Browsers drop tabs/newlines and treat backslashes as slashes before resolving.
    browser_view = target.replace("\\", "/")
    for ch in "\t\n\r":
        browser_view = browser_view.replace(ch, "")
    resolved = urlsplit(urljoin(BASE, browser_view))
    assert resolved.scheme == "https", (target, resolved)
    assert resolved.netloc == "mcp.example.org", (target, resolved)


def main():
    atheris.Setup(sys.argv, fuzz_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
