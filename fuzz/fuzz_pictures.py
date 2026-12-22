"""Fuzz camera data-URL decoding and picture normalisation (mcp.users.utils)."""
import sys

import atheris

with atheris.instrument_imports():
    from mcp.users.utils import InvalidPicture, decode_data_url, normalise_picture

PREFIXES = ["data:image/png;base64,", "data:image/jpeg;base64,", "data:image/gif;base64,", ""]
JPEG_METADATA = {0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA, 0xEB, 0xEC, 0xED, 0xEF, 0xFE}


def check_output(out, extension, raw):
    assert extension in (".png", ".jpg")
    assert len(out) <= len(raw)
    if extension == ".png":
        assert out.startswith(b"\x89PNG\r\n\x1a\n")
        assert out.endswith(b"IEND\xaeB`\x82")
    else:
        assert out.startswith(b"\xff\xd8")
        assert out.endswith(b"\xff\xd9")
    # Clean output is a fixed point: nothing left to strip, and still accepted.
    assert normalise_picture(out) == (out, extension)


def test_one_input(data):
    if len(data) < 2:
        return
    if data[0] & 1:
        # Camera path: a data-URL prefix chosen by the second byte, then fuzzed text.
        text = PREFIXES[data[1] % len(PREFIXES)] + data[2:].decode("latin-1")
        try:
            raw = decode_data_url(text)
        except InvalidPicture:
            return
        assert raw
    else:
        raw = data[1:]
    try:
        out, extension = normalise_picture(raw)
    except InvalidPicture:
        return
    check_output(out, extension, raw)


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
