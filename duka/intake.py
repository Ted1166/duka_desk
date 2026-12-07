import io

from PIL import Image, ImageOps

from .config import Settings

MAX_PIXELS = 40_000_000
MAX_SIDE = 2000
ALLOWED = {"JPEG", "PNG", "WEBP"}


def prepare_image(raw: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(raw))
        if image.format not in ALLOWED:
            raise ValueError("unsupported image type, use JPEG, PNG or WEBP")
        if image.width * image.height > MAX_PIXELS:
            raise ValueError("image is too large")
        image.load()
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("this file is not a readable image") from error
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    return image


def read_list(sie, settings: Settings, raw: bytes) -> str:
    image = prepare_image(raw)
    text = sie.read_image(settings.ocr_model, image).strip()
    if not text:
        raise ValueError("no text could be read from this photo")
    return text
