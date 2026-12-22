"""Données gardées pour corriger des bulles après coup.

Un dossier de projet contient :
    bubbles/<page>.json   fragments OCR, bulles, traductions, tailles imposées
    originals/            copies des pages d'origine (PDF / CBZ seulement)
    project.json          de quoi recréer le CBZ / PDF
"""

import json
import os
import re
import shutil
from pathlib import Path


def _to_builtin(value):
    """Types numpy rencontrés dans les résultats OCR."""
    if hasattr(value, "item"):
        return value.item()
    if hasattr(value, "tolist"):
        return value.tolist()
    raise TypeError(f"Type non sérialisable : {type(value)}")


def _write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, default=_to_builtin),
        encoding="utf-8"
    )
    os.replace(temporary, path)


def _store(path, project_dir):
    """Chemin relatif au projet si possible (dossier déplaçable)."""
    try:
        return os.path.relpath(path, project_dir)
    except ValueError:  # autre lecteur sous Windows
        return str(Path(path).resolve())


def _load_path(stored, project_dir):
    return Path(os.path.normpath(Path(project_dir) / stored))


def save_page(project_dir, original, translated, items, groups,
              translations, copy_original=False):

    project_dir = Path(project_dir)
    original = Path(original)
    translated = Path(translated)

    if copy_original:
        kept = project_dir / "originals" / original.name
        kept.parent.mkdir(parents=True, exist_ok=True)
        if kept.resolve() != original.resolve():
            shutil.copy2(original, kept)
        original = kept

    _write_json(
        project_dir / "bubbles" / f"{translated.stem}.json",
        {
            "original": _store(original, project_dir),
            "translated": _store(translated, project_dir),
            "items": items,
            "groups": groups,
            "translations": {str(k): v for k, v in translations.items()},
            "sizes": {}
        }
    )


def list_pages(project_dir):
    """Fichiers de bulles, dans l'ordre naturel des pages."""
    return sorted(
        (Path(project_dir) / "bubbles").glob("*.json"),
        key=lambda path: [
            int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", path.stem)
        ]
    )


def load_page(bubble_file):
    return json.loads(Path(bubble_file).read_text(encoding="utf-8"))


def page_paths(data, bubble_file):
    """(image d'origine, image traduite) d'une page."""
    project_dir = Path(bubble_file).parent.parent
    return (
        _load_path(data["original"], project_dir),
        _load_path(data["translated"], project_dir)
    )


def set_bubble(data, gid, text, size=0):
    """Texte vide = garder le texte d'origine. size 0 = automatique."""
    key = str(gid)

    if text.strip():
        data["translations"][key] = text.strip()
    else:
        data["translations"].pop(key, None)

    if size:
        data["sizes"][key] = int(size)
    else:
        data["sizes"].pop(key, None)


def render_saved_page(bubble_file, data, mask_generator, text_renderer,
                      quality=90):
    """Redessine la page puis enregistre les corrections."""
    from core.rendering import build_render_items, render_page

    original, translated = page_paths(data, bubble_file)

    if not original.exists():
        raise FileNotFoundError(f"Image d'origine introuvable : {original}")

    render_items = build_render_items(
        data["items"],
        data["groups"],
        {int(k): v for k, v in data["translations"].items()},
        {int(k): v for k, v in data["sizes"].items()}
    )

    temporary = translated.with_name(f"{translated.stem}.tmp{translated.suffix}")

    try:
        render_page(original, render_items, temporary,
                    mask_generator, text_renderer, quality)
        os.replace(temporary, translated)
    finally:
        temporary.unlink(missing_ok=True)

    _write_json(bubble_file, data)

    return translated


def save_project_info(project_dir, final_images, output_format,
                      output_base, title=None, language=None):
    project_dir = Path(project_dir)
    _write_json(project_dir / "project.json", {
        "final_images": [_store(p, project_dir) for p in final_images],
        "output_format": output_format,
        "output_base": str(Path(output_base).resolve()),
        "title": title,
        "language": language
    })


def load_project_info(project_dir):
    path = Path(project_dir) / "project.json"

    if not path.exists():
        return None

    info = json.loads(path.read_text(encoding="utf-8"))
    info["final_images"] = [
        _load_path(p, project_dir) for p in info["final_images"]
    ]
    return info
