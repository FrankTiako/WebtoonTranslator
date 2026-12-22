"""Liste des images et des chapitres d'un dossier (sans Qt)."""

import re
from pathlib import Path

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def natural_sort_key(path):
    """« chapitre 2 » avant « chapitre 10 »."""
    return [
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", Path(path).name)
    ]


def list_images(folder):
    return sorted(
        (
            file for file in Path(folder).iterdir()
            if file.is_file() and file.suffix.lower() in IMAGE_EXTENSIONS
        ),
        key=natural_sort_key
    )


def list_chapters(folder):
    """Une liste d'images par sous-dossier non vide."""
    folders = sorted(
        (
            f for f in Path(folder).iterdir()
            # _edition : données de correction, pas un chapitre
            if f.is_dir() and f.name not in ("_edition", "_work")
        ),
        key=natural_sort_key
    )
    return [images for images in map(list_images, folders) if images]
