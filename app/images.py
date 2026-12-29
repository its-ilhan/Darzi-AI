"""Reading uploaded photos safely and saving them in a consistent format."""
import io
import warnings
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_SIDE = 2048       # phone photos are shrunk to this before anything else (faster uploads to the model)
THUMB_SIDE = 480
JPEG_QUALITY = 97     # near-lossless with full colour detail, so the model sees what you uploaded
THUMB_QUALITY = 85


class ImageError(ValueError):
    """The upload isn't a usable image. The message is shown to the user."""


def load_image(data: bytes, what: str = "photo") -> Image.Image:
    """Open uploaded bytes as an upright RGB image (EXIF rotation fixed, transparency -> white)."""
    if not data:
        raise ImageError(f"The {what} is empty.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data))
            img.draft("RGB", (MAX_SIDE, MAX_SIDE))      # opens big phone photos smaller, to save memory
            img.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageError(f"The {what} isn't a supported image (use JPG, PNG or WEBP).")
    except Exception:
        raise ImageError(f"The {what} couldn't be read. It may be damaged.")
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        img = img.convert("RGBA")
        background = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(background, img)
    img = img.convert("RGB")
    if min(img.size) < 64:
        raise ImageError(f"The {what} is too small ({img.width}x{img.height}). Use at least 256 pixels per side.")
    return img


def fit(img: Image.Image, max_side: int) -> Image.Image:
    if max(img.size) <= max_side:
        return img
    scale = max_side / max(img.size)
    return img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)


def save_jpeg(img: Image.Image, path: Path, max_side: int = MAX_SIDE, quality: int = JPEG_QUALITY) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fit(img, max_side).save(path, format="JPEG", quality=quality, subsampling=0 if quality >= 90 else 2)
    return path


def save_thumb(img: Image.Image, path: Path) -> Path:
    return save_jpeg(img, path, max_side=THUMB_SIDE, quality=THUMB_QUALITY)


def check_image_bytes(data: bytes) -> Image.Image:
    """Make sure bytes we got back from the model server really are an image."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        return img.convert("RGB")
    except Exception:
        raise ImageError("The model server sent back something that isn't an image.")
