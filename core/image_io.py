"""Enregistrement des pages traduites en PNG, JPEG ou WebP."""

from pathlib import Path

SUFFIXES = {"png": ".png", "jpg": ".jpg", "webp": ".webp"}

# Plus grand côté accepté par chaque format (en pixels)
MAX_SIDE = {"jpg": 65500, "webp": 16383}

DEFAULT_IMAGE_QUALITY = 90


def output_suffix(image_format, width, height):
    """Extension réellement utilisable pour une page de cette taille.

    Un webtoon dépasse vite la limite de WebP : on passe alors en JPEG
    (puis en PNG si la page est encore plus haute).
    """
    side = max(width or 0, height or 0)

    if image_format == "webp" and side > MAX_SIDE["webp"]:
        image_format = "jpg"

    if image_format == "jpg" and side > MAX_SIDE["jpg"]:
        image_format = "png"

    return SUFFIXES.get(image_format, ".png")


def save_image(image, path, quality=DEFAULT_IMAGE_QUALITY, png_level=3):
    """Enregistre une image Pillow ; le format vient de l'extension."""
    suffix = Path(path).suffix.lower()

    if suffix in (".jpg", ".jpeg"):
        image.convert("RGB").save(
            path, "JPEG", quality=int(quality), optimize=True
        )
    elif suffix == ".webp":
        image.save(path, "WEBP", quality=int(quality), method=4)
    else:
        image.save(path, "PNG", compress_level=png_level)
