import io

import pytest
from PIL import Image

from duka.intake import MAX_SIDE, prepare_image, read_list
from duka.sie import clean_ocr


def png_bytes(size=(120, 80), mode="RGB", fmt="PNG"):
    buffer = io.BytesIO()
    Image.new(mode, size, "white").save(buffer, format=fmt)
    return buffer.getvalue()


def test_prepare_image_accepts_common_formats_and_converts_to_rgb():
    for fmt in ("PNG", "JPEG", "WEBP"):
        image = prepare_image(png_bytes(fmt=fmt))
        assert image.mode == "RGB" and image.size == (120, 80)
    assert prepare_image(png_bytes(mode="RGBA")).mode == "RGB"


def test_prepare_image_shrinks_large_photos():
    image = prepare_image(png_bytes(size=(4000, 3000)))
    assert max(image.size) == MAX_SIDE


@pytest.mark.parametrize("raw", [b"", b"not an image", b"GIF89a" + b"0" * 20])
def test_prepare_image_rejects_non_images(raw):
    with pytest.raises(ValueError):
        prepare_image(raw)


def test_prepare_image_rejects_unsupported_formats():
    buffer = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buffer, format="BMP")
    with pytest.raises(ValueError, match="unsupported"):
        prepare_image(buffer.getvalue())


def test_read_list_returns_ocr_text_through_sie(sie, settings):
    text = read_list(sie, settings, png_bytes())
    assert text == "Unga jogoo 2kg - 3\nOmo 1kg - 2"
    assert sie.calls == [("read_image", 1)]


def test_read_list_rejects_empty_ocr(sie, settings):
    sie.read_image = lambda model, image: "   "
    with pytest.raises(ValueError, match="no text"):
        read_list(sie, settings, png_bytes())


def test_clean_ocr_removes_markdown_noise_and_keeps_line_breaks():
    raw = "```\nUnga Jogo 2kg - 5  \r\n\nSukar Mumyas 2kg - 3  \n```\nFresh Fry 3L - 1"
    assert clean_ocr(raw) == "Unga Jogo 2kg - 5\nSukar Mumyas 2kg - 3\nFresh Fry 3L - 1"
