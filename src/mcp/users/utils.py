"""Profile picture handling.

Pictures arrive either as an uploaded file or as a ``data:image/...;base64,`` URL
produced by the camera dialog.  Only PNG and JPEG are accepted.  Each picture is
checked structurally in pure Python (no image library touches the bytes) and
rewritten with every metadata chunk or segment removed, then stored under
``DATA_DIR/profile_pics`` with a random name.  Remote URLs are never fetched.
"""
import base64
import os
import secrets
import struct
import zlib

from flask import current_app

MAX_PICTURE_BYTES = 8 * 1024 * 1024
MAX_DIMENSION = 4096
ALLOWED_DATA_URL_TYPES = {"image/png", "image/jpeg"}

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Chunks needed to render the image. Everything else (text, EXIF, ICC, time...) is dropped.
_PNG_KEEP = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS"}
_PNG_COLOUR_DEPTHS = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8}, 4: {8, 16}, 6: {8, 16}}

# JPEG start-of-frame markers (SOF0..SOF15 minus DHT, JPG and DAC).
_JPEG_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
# Segments needed to decode: tables, frame, restart interval, JFIF (APP0) and Adobe (APP14,
# which carries the colour transform for CMYK/YCCK). APP1..APP13, APP15 and COM are dropped.
_JPEG_KEEP = _JPEG_SOF | {0xC4, 0xCC, 0xDB, 0xDD, 0xE0, 0xEE}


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
    except ValueError as exc:  # binascii.Error is a subclass of ValueError
        raise InvalidPicture("picture data is not valid base64") from exc
    if not raw:
        raise InvalidPicture("picture is empty")
    return raw


def _check_dimensions(width, height):
    if not (1 <= width <= MAX_DIMENSION and 1 <= height <= MAX_DIMENSION):
        raise InvalidPicture(f"picture is {width}x{height}; at most {MAX_DIMENSION}x{MAX_DIMENSION} is allowed")


def _png_header(body):
    width, height, depth, colour, compression, filtering, interlace = struct.unpack(">IIBBBBB", body)
    _check_dimensions(width, height)
    if depth not in _PNG_COLOUR_DEPTHS.get(colour, ()) or compression or filtering or interlace > 1:
        raise InvalidPicture("PNG header is not valid")


def _png_chunk(raw, pos):
    """Return ``(kind, body, end)`` for the chunk at ``pos`` after checking its framing and CRC."""
    if pos + 12 > len(raw):
        raise InvalidPicture("PNG is truncated")
    (length,) = struct.unpack_from(">I", raw, pos)
    kind = raw[pos + 4:pos + 8]
    end = pos + 12 + length
    if length > 0x7FFFFFFF or end > len(raw):
        raise InvalidPicture("PNG chunk runs past the end of the file")
    if not kind.isalpha():
        raise InvalidPicture("PNG chunk type is not valid")
    body = raw[pos + 8:pos + 8 + length]
    (crc,) = struct.unpack_from(">I", raw, pos + 8 + length)
    if zlib.crc32(kind + body) != crc:
        raise InvalidPicture("PNG chunk checksum does not match")
    return kind, body, end


def _clean_png(raw):
    """Return ``raw`` with only the chunks needed to render it."""
    kind, body, pos = _png_chunk(raw, len(PNG_SIGNATURE))
    if kind != b"IHDR" or len(body) != 13:
        raise InvalidPicture("PNG must start with an IHDR chunk")
    _png_header(body)
    out = [PNG_SIGNATURE, raw[len(PNG_SIGNATURE):pos]]
    seen_idat = False
    while kind != b"IEND":
        start = pos
        kind, body, pos = _png_chunk(raw, start)
        if kind == b"IHDR":
            raise InvalidPicture("PNG has more than one IHDR chunk")
        if kind[0:1].isupper() and kind not in _PNG_KEEP:
            # An unknown critical chunk means the file cannot be rendered safely.
            raise InvalidPicture("PNG has an unsupported critical chunk")
        seen_idat = seen_idat or kind == b"IDAT"
        if kind in _PNG_KEEP:
            out.append(raw[start:pos])
    if not seen_idat:
        raise InvalidPicture("PNG has no image data")
    return b"".join(out)


def _jpeg_scan_end(raw, pos):
    """Return ``(index of the marker after entropy-coded data, that marker)``."""
    while True:
        pos = raw.find(b"\xff", pos)
        if pos < 0 or pos + 1 >= len(raw):
            raise InvalidPicture("JPEG has no end-of-image marker")
        following = raw[pos + 1]
        if following == 0xFF:
            pos += 1  # fill byte
        elif following == 0x00 or 0xD0 <= following <= 0xD7:
            pos += 2  # stuffed 0xFF or restart marker inside the scan
        else:
            return pos, following


def _jpeg_segment(raw, pos):
    """Return ``(marker, end)`` for the length-prefixed segment at ``pos``."""
    if pos + 4 > len(raw) or raw[pos] != 0xFF:
        raise InvalidPicture("JPEG segment marker is missing")
    marker = raw[pos + 1]
    if marker in (0x00, 0x01, 0xD8, 0xD9, 0xFF) or 0xD0 <= marker <= 0xD7:
        raise InvalidPicture("JPEG has a marker out of place")
    (length,) = struct.unpack_from(">H", raw, pos + 2)
    end = pos + 2 + length
    if length < 2 or end > len(raw):
        raise InvalidPicture("JPEG segment runs past the end of the file")
    if marker not in _JPEG_KEEP and marker != 0xDA and not (0xE1 <= marker <= 0xEF or marker == 0xFE):
        raise InvalidPicture("JPEG has an unsupported segment")
    return marker, end


def _check_jpeg_frame(raw, pos, end, seen_frame):
    """Check one start-of-frame segment: the only one in the file, long enough, sane dimensions."""
    if seen_frame or end - pos < 10:
        raise InvalidPicture("JPEG frame header is not valid")
    height, width = struct.unpack_from(">HH", raw, pos + 5)
    _check_dimensions(width, height)


def _clean_jpeg(raw):
    """Return ``raw`` with metadata segments removed, after walking every segment up to EOI."""
    pos = 2
    out = [b"\xff\xd8"]
    seen_frame = False
    while True:
        marker, end = _jpeg_segment(raw, pos)
        if marker in _JPEG_SOF:
            _check_jpeg_frame(raw, pos, end, seen_frame)
            seen_frame = True
        if marker == 0xDA:
            if not seen_frame:
                raise InvalidPicture("JPEG scan comes before the frame header")
            scan_end, following = _jpeg_scan_end(raw, end)
            out.append(raw[pos:scan_end])
            if following == 0xD9:
                out.append(b"\xff\xd9")
                return b"".join(out)
            end = scan_end  # progressive JPEG: more tables and scans follow
        elif marker in _JPEG_KEEP:
            out.append(raw[pos:end])
        pos = end


def picture_type(raw):
    """Return ``"png"`` or ``"jpeg"`` from the file's magic bytes, or None."""
    if raw.startswith(PNG_SIGNATURE):
        return "png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    return None


def normalise_picture(raw):
    """Return ``(bytes, extension)`` of ``raw`` checked and stripped of metadata."""
    if not isinstance(raw, (bytes, bytearray)):
        raise InvalidPicture("picture data must be bytes")
    raw = bytes(raw)
    if len(raw) > MAX_PICTURE_BYTES:
        raise InvalidPicture("picture is too large")
    kind = picture_type(raw)
    if kind == "png":
        return _clean_png(raw), ".png"
    if kind == "jpeg":
        return _clean_jpeg(raw), ".jpg"
    raise InvalidPicture("unsupported picture format; use PNG or JPEG")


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
