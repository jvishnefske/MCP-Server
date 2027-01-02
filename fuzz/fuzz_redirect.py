"""Fuzz the sign-in page's open-redirect guard and the path it redirects to (mcp.auth.redirects)."""
import sys
from urllib.parse import urljoin, urlsplit

import atheris

with atheris.instrument_imports():
    from mcp.auth.redirects import is_safe_redirect, safe_redirect_path

BASE = "https://mcp.example.org/login"


def fuzz_one_input(data):
    try:
        target = data.decode("utf-8")
    except UnicodeDecodeError:
        return
    path = safe_redirect_path(target)
    if not is_safe_redirect(target):
        assert path is None, (target, path)
        return
    for candidate in (target, path):
        # Browsers drop tabs/newlines and treat backslashes as slashes before resolving.
        browser_view = candidate.replace("\\", "/")
        for ch in "\t\n\r":
            browser_view = browser_view.replace(ch, "")
        resolved = urlsplit(urljoin(BASE, browser_view))
        assert resolved.scheme == "https", (target, candidate, resolved)
        assert resolved.netloc == "mcp.example.org", (target, candidate, resolved)


def main():
    atheris.Setup(sys.argv, fuzz_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
