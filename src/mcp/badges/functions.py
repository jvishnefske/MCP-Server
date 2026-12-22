import base64
import os
from io import BytesIO

from bs4 import BeautifulSoup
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

    first_name = soup.find("tspan", {"id": "tspan3833"})
    last_name = soup.find("tspan", {"id": "tspan3841"})
    photo = soup.find("image", {"id": "image290"})
    qr_code = soup.find("image", {"id": "qr"})

    if first_name is not None and first_name.contents:
        first_name.contents[0].replace_with(user.first_name or "")
    if last_name is not None and last_name.contents:
        last_name.contents[0].replace_with(user.last_name or "")
    if photo is not None:
        photo.attrs["xlink:href"] = encode_image(_picture_bytes(user))

    if qr_code is not None:
        qr = QRCode(version=1, box_size=10, border=0)
        name = make_file_friendly_name([user.first_name, user.last_name])
        qr.add_data(f"https://makeict.org/wiki/User:{name}")
        qr.make(fit=True)
        buffer = BytesIO()
        qr.make_image(fill_color="black", back_color="white").save(buffer)
        qr_code.attrs["xlink:href"] = encode_image(buffer.getvalue())

    return soup
