"""Profile picture handling.

Pictures arrive either as an uploaded file or as a ``data:image/...;base64,`` URL
produced by the camera dialog.  They are decoded in memory, re-encoded with Pillow
(which drops anything that is not pixels) and written under ``DATA_DIR/profile_pics``
with a random name.  Remote URLs are never fetched.
"""
import base64
import binascii
import os
import secrets
from io import BytesIO

from flask import current_app
from PIL import Image, UnidentifiedImageError

MAX_PICTURE_BYTES = 8 * 1024 * 1024
OUTPUT_SIZE = (600, 600)
ALLOWED_DATA_URL_TYPES = {"image/png", "image/jpeg"}
_FORMAT_EXTENSIONS = {"PNG": ".png", "JPEG": ".jpg"}


class InvalidPicture(ValueError):
    """The submitted picture could not be decoded."""


def decode_data_url(data_url):
    """Decode a ``data:image/png;base64,...`` URL into bytes, or raise InvalidPicture."""
    if not isinstance(data_url, str):
        raise InvalidPicture("picture data must be a string")
    if len(data_url) > (MAX_PICTURE_BYTES * 4) // 3 + 64:
        raise InvalidPicture("picture is too large")
    header, sep, payload = data_url.partition(",")
    if not sep or not header.startswith("data:") or not header.endswith(";base64"):
        raise InvalidPicture("not a base64 data URL")
    mime = header[len("data:"):-len(";base64")].strip().lower()
    if mime not in ALLOWED_DATA_URL_TYPES:
        raise InvalidPicture(f"unsupported picture type {mime!r}")
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise InvalidPicture("picture data is not valid base64") from exc
    if not raw:
        raise InvalidPicture("picture is empty")
    return raw


def normalise_picture(raw):
    """Return ``(bytes, extension)`` of a thumbnail re-encoded from ``raw`` image bytes."""
    if len(raw) > MAX_PICTURE_BYTES:
        raise InvalidPicture("picture is too large")
    try:
        with Image.open(BytesIO(raw)) as image:
            image_format = image.format
            if image_format not in _FORMAT_EXTENSIONS:
                raise InvalidPicture(f"unsupported picture format {image_format!r}")
            image.thumbnail(OUTPUT_SIZE)
            if image_format == "JPEG" and image.mode not in ("RGB", "L"):
                image = image.convert("RGB")
            out = BytesIO()
            image.save(out, format=image_format)
    except InvalidPicture:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError) as exc:
        # Pillow reports corrupt files with these types (SyntaxError for malformed PNG chunks).
        raise InvalidPicture("picture could not be decoded") from exc
    return out.getvalue(), _FORMAT_EXTENSIONS[image_format]


def profile_pics_dir():
    path = os.path.join(current_app.config["DATA_DIR"], "profile_pics")
    os.makedirs(path, exist_ok=True)
    return path


def save_picture(form_picture):
    """Store an uploaded file or camera data URL and return the new file name."""
    is_data_url = isinstance(form_picture, str)
    raw = decode_data_url(form_picture) if is_data_url else form_picture.read(MAX_PICTURE_BYTES + 1)
    data, extension = normalise_picture(raw)
    picture_fn = secrets.token_hex(8) + extension
    with open(os.path.join(profile_pics_dir(), picture_fn), "wb") as handle:
        handle.write(data)
    return picture_fn
