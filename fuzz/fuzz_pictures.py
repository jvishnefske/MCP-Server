"""Fuzz camera data-URL decoding and picture normalisation (mcp.users.utils)."""
import io
import sys

import atheris

with atheris.instrument_imports():
    from PIL import Image

    from mcp.users.utils import InvalidPicture, decode_data_url, normalise_picture

PREFIXES = ["data:image/png;base64,", "data:image/jpeg;base64,", "data:image/gif;base64,", ""]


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
    # Whatever came in, what is stored is a small, valid PNG or JPEG.
    assert extension in (".png", ".jpg")
    with Image.open(io.BytesIO(out)) as image:
        assert image.format in ("PNG", "JPEG")
        assert max(image.size) <= 600


def main():
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
