import base64
import os
from io import BytesIO

from bs4 import BeautifulSoup, Tag
from flask import current_app
from qrcode import QRCode
from werkzeug.utils import secure_filename

from mcp import db
from mcp.users.models import User
from mcp.users.utils import picture_type, profile_pics_dir


class BadgeTemplateMissing(FileNotFoundError):
    """The requested SVG badge template is not installed."""


def make_file_friendly_name(names):
    """Join name parts with underscores, replacing spaces inside each part."""
    return "_".join(name.replace(" ", "_") for name in names if name)


def encode_image(image):
    mime = "image/jpeg" if picture_type(image) == "jpeg" else "image/png"
    return f"data:{mime};base64," + base64.b64encode(image).decode("ascii")


def list_badge_templates():
    directory = current_app.config["BADGE_TEMPLATE_DIR"]
    if not os.path.isdir(directory):
        return []
    return sorted(name for name in os.listdir(directory) if name.endswith(".svg"))


def _picture_bytes(user):
    path = os.path.join(profile_pics_dir(), secure_filename(user.image_file or ""))
    if not os.path.isfile(path):
        path = os.path.join(current_app.static_folder, "profile_pics", "default.jpg")
    with open(path, "rb") as picture_file:
        return picture_file.read()


def _find_tag(soup, name, element_id):
    """Return the element ``<name id=element_id>`` of the template, or None when it has none."""
    found = soup.find(name, {"id": element_id})
    return found if isinstance(found, Tag) else None


def _replace_text(element, text):
    """Replace the first text node of ``element`` (if the template has it) with ``text``."""
    if not isinstance(element, Tag) or not element.contents:
        return
    element.contents[0].replace_with(text or "")


def generate_badge(user_id, template):
    user = db.session.get(User, user_id)
    if user is None:
        return None
    template_name = secure_filename(template)
    template_path = os.path.join(current_app.config["BADGE_TEMPLATE_DIR"], template_name)
    if not template_name or not os.path.isfile(template_path):
        raise BadgeTemplateMissing(template_name)

    with open(template_path) as template_file:
        soup = BeautifulSoup(template_file, features="lxml")

    first_name = _find_tag(soup, "tspan", "tspan3833")
    last_name = _find_tag(soup, "tspan", "tspan3841")
    photo = _find_tag(soup, "image", "image290")
    qr_code = _find_tag(soup, "image", "qr")

    _replace_text(first_name, user.first_name)
    _replace_text(last_name, user.last_name)
    if isinstance(photo, Tag):
        photo.attrs["xlink:href"] = encode_image(_picture_bytes(user))

    if isinstance(qr_code, Tag):
        qr = QRCode(version=1, box_size=10, border=0)
        name = make_file_friendly_name([user.first_name, user.last_name])
        qr.add_data(f"https://makeict.org/wiki/User:{name}")
        qr.make(fit=True)
        buffer = BytesIO()
        qr.make_image(fill_color="black", back_color="white").save(buffer)
        qr_code.attrs["xlink:href"] = encode_image(buffer.getvalue())

    return soup
