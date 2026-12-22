import base64
import io
import os

import pytest
from PIL import Image

from mcp.users.utils import InvalidPicture, decode_data_url, normalise_picture, save_picture


def _png(size=(1200, 900), mode="RGB"):
    buffer = io.BytesIO()
    Image.new(mode, size, "red").save(buffer, format="PNG")
    return buffer.getvalue()


def test_decode_data_url_round_trip():
    raw = _png((4, 4))
    assert decode_data_url("data:image/png;base64," + base64.b64encode(raw).decode()) == raw


@pytest.mark.parametrize("value", [None, b"data:", "", "data:image/png;base64", "http://example.org/x.png",
                                   "file:///etc/passwd", "data:text/html;base64,PGI+",
                                   "data:image/png;base64,***", "data:image/png;base64,",
                                   "data:image/png,plain"])
def test_decode_data_url_rejects(value):
    with pytest.raises(InvalidPicture):
        decode_data_url(value)


def test_normalise_picture_thumbnails():
    data, ext = normalise_picture(_png())
    assert ext == ".png"
    with Image.open(io.BytesIO(data)) as image:
        assert max(image.size) <= 600


def test_normalise_picture_converts_jpeg_mode():
    buffer = io.BytesIO()
    Image.new("CMYK", (10, 10)).save(buffer, format="JPEG")
    _data, ext = normalise_picture(buffer.getvalue())
    assert ext == ".jpg"


@pytest.mark.parametrize("raw", [b"", b"not an image", b"\x89PNG\r\n\x1a\n" + b"\x00" * 40, b"GIF89a" + b"\x00" * 20])
def test_normalise_picture_rejects(raw):
    with pytest.raises(InvalidPicture):
        normalise_picture(raw)


def test_save_picture_from_data_url_and_file(app):
    name = save_picture("data:image/png;base64," + base64.b64encode(_png((8, 8))).decode())
    assert os.path.isfile(os.path.join(app.config["DATA_DIR"], "profile_pics", name))
    name2 = save_picture(io.BytesIO(_png((8, 8))))
    assert name2 != name


def test_profile_pic_route(app, admin_client):
    name = save_picture(io.BytesIO(_png((8, 8))))
    assert admin_client.get(f"/profile_pics/{name}").status_code == 200
    # Unknown or traversal names fall back to the default picture rather than leaking files.
    assert admin_client.get("/profile_pics/..%2F..%2Fetc%2Fpasswd").status_code in (200, 404)
    assert admin_client.get("/profile_pics/missing.png").status_code == 200


def test_normalise_picture_refuses_tiff_before_decoding():
    # Formats other than PNG/JPEG (e.g. 32-bit TIFF, see CVE-2026-137940) are refused up front.
    buffer = io.BytesIO()
    Image.new("I", (2, 2), -(2**31)).save(buffer, format="TIFF")
    with pytest.raises(InvalidPicture, match="unsupported picture format"):
        normalise_picture(buffer.getvalue())
