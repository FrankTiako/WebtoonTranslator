"""Sauvegarde de la progression d'un chapitre (reprise après arrêt).

Un fichier JSON par chapitre contient, pour chaque page :
  - une empreinte de l'image (pour savoir si elle a changé),
  - le résultat de l'OCR (textes, boîtes, géométrie),
  - le groupage linguistique de la page ("units" : groupes d'ids),
  - les traductions déjà obtenues (groupes d'identifiants + texte).

Au relancement, une page déjà analysée n'est pas re-OCRisée et un texte
déjà traduit n'est pas redemandé à l'IA. Si la langue source ou cible
change, le cache est ignoré.
"""

import hashlib
import json
import os
from pathlib import Path


CACHE_VERSION = 2


def file_signature(path):
    """Empreinte du contenu d'une image (stable même si le fichier est
    recréé, par exemple quand un PDF est de nouveau décomposé)."""

    digest = hashlib.blake2b(digest_size=16)

    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)

    return digest.hexdigest()


def _json_default(value):

    if hasattr(value, "tolist"):
        return value.tolist()

    if hasattr(value, "item"):
        return value.item()

    raise TypeError(f"Non sérialisable : {type(value)}")


class ChapterCache:

    def __init__(self, path, source_language, target_language):

        self.path = Path(path)
        self.source_language = source_language
        self.target_language = target_language
        self.pages = {}

        self._load()

    def _load(self):

        if not self.path.exists():
            return

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return

        if not isinstance(data, dict):
            return

        if data.get("version") != CACHE_VERSION:
            return

        if (
            data.get("source_language") != self.source_language
            or data.get("target_language") != self.target_language
        ):
            return

        pages = data.get("pages")

        if isinstance(pages, dict):
            self.pages = pages

    def get_page(self, name, signature):
        """Entrée de cache d'une page, ou None si absente / modifiée."""

        entry = self.pages.get(name)

        if (
            isinstance(entry, dict)
            and entry.get("signature") == signature
            and isinstance(entry.get("items"), list)
            and isinstance(entry.get("groups"), list)
        ):
            return entry

        return None

    def set_page(self, name, signature, width, height, items):
        """Enregistre le résultat de l'OCR d'une page (sans traduction)."""

        entry = {
            "signature": signature,
            "width": width,
            "height": height,
            "items": items,
            "units": None,
            "groups": []
        }

        self.pages[name] = entry

        return entry

    def prune(self, names):
        """Oublie les pages qui ne font plus partie du chapitre."""

        keep = set(names)

        for name in list(self.pages):
            if name not in keep:
                del self.pages[name]

    def save(self):
        """Écriture atomique : un arrêt brutal ne corrompt pas le fichier."""

        self.path.parent.mkdir(parents=True, exist_ok=True)

        data = {
            "version": CACHE_VERSION,
            "source_language": self.source_language,
            "target_language": self.target_language,
            "pages": self.pages
        }

        temp_path = self.path.with_suffix(".json.tmp")

        temp_path.write_text(
            json.dumps(data, ensure_ascii=False, default=_json_default),
            encoding="utf-8"
        )

        os.replace(temp_path, self.path)

    def delete(self):

        try:
            self.path.unlink()
        except OSError:
            return

        try:
            self.path.parent.rmdir()
        except OSError:
            pass
