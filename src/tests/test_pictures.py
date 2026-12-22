import base64
import io
import os
import struct
import zlib
from pathlib import Path

import png
import pytest

from mcp.users.utils import MAX_DIMENSION, InvalidPicture, decode_data_url, normalise_picture, save_picture

FIXTURES = Path(__file__).parent / "fixtures"


def _fixture(name):
    return (FIXTURES / name).read_bytes()


def _chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def _png(width=4, height=4, extra=b""):
    raw_rows = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + extra
            + _chunk(b"IDAT", zlib.compress(raw_rows)) + _chunk(b"IEND", b""))


def _png_chunk_types(data):
    reader = png.Reader(bytes=data)
    return [kind for kind, _body in reader.chunks()]


def _jpeg_markers(data):
    """Markers of the length-prefixed segments before the first scan."""
    pos, markers = 2, []
    while data[pos + 1] != 0xDA:
        markers.append(data[pos + 1])
        pos += 2 + struct.unpack_from(">H", data, pos + 2)[0]
    return markers


def test_decode_data_url_round_trip():
    raw = _png()
    assert decode_data_url("data:image/png;base64," + base64.b64encode(raw).decode()) == raw


@pytest.mark.parametrize("value", [None, b"data:", "", "data:image/png;base64", "http://example.org/x.png",
                                   "file:///etc/passwd", "data:text/html;base64,PGI+",
                                   "data:image/png;base64,***", "data:image/png;base64,",
                                   "data:image/png,plain"])
def test_decode_data_url_rejects(value):
    with pytest.raises(InvalidPicture):
        decode_data_url(value)


@pytest.mark.parametrize("name", ["large.png", "palette.png", "with-text.png"])
def test_normalise_png_keeps_a_readable_image(name):
    data, ext = normalise_picture(_fixture(name))
    assert ext == ".png"
    width, height, rows, _info = png.Reader(bytes=data).read()
    assert len(list(rows)) == height
    assert width >= 1


def test_normalise_png_drops_text_chunks():
    original = _fixture("with-text.png")
    assert b"tEXt" in _png_chunk_types(original)
    data, _ext = normalise_picture(original)
    assert b"tEXt" not in _png_chunk_types(data)
    assert b"secret location" not in data


def test_normalise_png_keeps_transparency():
    data, _ext = normalise_picture(_fixture("palette.png"))
    assert b"tRNS" in _png_chunk_types(data)


@pytest.mark.parametrize("name", ["with-exif.jpg", "progressive.jpg", "cmyk.jpg"])
def test_normalise_jpeg_strips_metadata(name):
    data, ext = normalise_picture(_fixture(name))
    assert ext == ".jpg"
    assert data.startswith(b"\xff\xd8")
    assert data.endswith(b"\xff\xd9")
    markers = _jpeg_markers(data)
    assert not [m for m in markers if 0xE1 <= m <= 0xED or m in (0xEF, 0xFE)]
    # Running it again changes nothing: the output is already clean.
    assert normalise_picture(data) == (data, ".jpg")


def test_normalise_jpeg_removes_exif_and_comment():
    original = _fixture("with-exif.jpg")
    assert b"CameraMaker" in original
    assert b"jpeg comment" in original
    data, _ext = normalise_picture(original)
    assert b"CameraMaker" not in data
    assert b"jpeg comment" not in data


def test_normalise_cmyk_keeps_adobe_segment():
    original = _fixture("cmyk.jpg")
    data, _ext = normalise_picture(original)
    assert (0xEE in _jpeg_markers(original)) == (0xEE in _jpeg_markers(data))


def test_normalise_png_is_idempotent():
    data, _ext = normalise_picture(_png(extra=_chunk(b"tIME", b"\x07\xea\x0c\x16\x00\x00\x00")))
    assert normalise_picture(data) == (data, ".png")


@pytest.mark.parametrize("raw", [
    b"", b"not an image", b"\x89PNG\r\n\x1a\n" + b"\x00" * 40, b"GIF89a" + b"\x00" * 20,
    _png()[:-4],                                     # truncated before IEND's CRC
    _png()[:24] + b"\x09" + _png()[25:],             # IHDR CRC no longer matches
    _png(extra=_chunk(b"ABCD", b"x")),               # unknown critical chunk
    b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)) + _chunk(b"IEND", b""),
    b"\xff\xd8\xff\xd9",                             # JPEG with no scan
    b"\xff\xd8\xff\xe0\x00\x10" + b"\x00" * 14,      # JPEG cut off after APP0
    _fixture("with-exif.jpg")[:-2],                  # JPEG without end-of-image marker
])
def test_normalise_picture_rejects(raw):
    with pytest.raises(InvalidPicture):
        normalise_picture(raw)


def test_normalise_picture_rejects_huge_dimensions():
    ihdr = struct.pack(">IIBBBBB", MAX_DIMENSION + 1, 1, 8, 2, 0, 0, 0)
    raw = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", b"") + _chunk(b"IEND", b"")
    with pytest.raises(InvalidPicture, match="at most"):
        normalise_picture(raw)


def test_normalise_picture_refuses_tiff():
    # Only PNG and JPEG are accepted; anything else is refused before any parsing.
    tiff = _fixture("int32.tiff")
    with pytest.raises(InvalidPicture, match="unsupported picture format"):
        normalise_picture(tiff)


def test_normalise_picture_requires_bytes():
    with pytest.raises(InvalidPicture):
        normalise_picture("text")


def test_save_picture_from_data_url_and_file(app):
    name = save_picture("data:image/png;base64," + base64.b64encode(_png()).decode())
    assert os.path.isfile(os.path.join(app.config["DATA_DIR"], "profile_pics", name))
    name2 = save_picture(io.BytesIO(_fixture("with-exif.jpg")))
    assert name2 != name
    assert name2.endswith(".jpg")


def test_profile_pic_route(app, admin_client):
    name = save_picture(io.BytesIO(_png()))
    assert admin_client.get(f"/profile_pics/{name}").status_code == 200
    # Unknown or traversal names fall back to the default picture rather than leaking files.
    assert admin_client.get("/profile_pics/..%2F..%2Fetc%2Fpasswd").status_code in (200, 404)
    assert admin_client.get("/profile_pics/missing.png").status_code == 200
