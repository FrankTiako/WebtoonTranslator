"""Cache local des traductions déjà obtenues.

Une traduction est retrouvée localement quand ces cinq éléments sont
identiques :

    - le texte OCR du groupe,
    - sa catégorie (dialogue, narration...),
    - la langue source et la langue cible,
    - le contexte saisi par l'utilisateur (s'il y en a un),
    - le fournisseur IA principal (type + modèle, jamais la clé API).

Cela sert surtout aux relances après une erreur ou un arrêt : seuls les
textes jamais traduits sont envoyés à l'IA.

Le fichier est un JSON unique, écrit de façon atomique. Il est borné
(MAX_ENTRIES) : les entrées les plus anciennes sont oubliées en premier.
Les échecs (texte manquant) ne sont jamais enregistrés.
"""

import hashlib
import json
import os
import threading
import time
from pathlib import Path


CACHE_VERSION = 1
MAX_ENTRIES = 20000


def provider_fingerprint(ai_manager):
    """Identifie le fournisseur principal (le premier de la liste).

    Les fournisseurs suivants ne servent que de secours : tant que le
    premier reste le même, le cache reste valable.
    """

    try:
        providers = ai_manager.describe_providers()
    except Exception:
        return ""

    if not providers:
        return ""

    first = providers[0]

    return f"{first.get('type', '')}:{first.get('model', '')}"


class TranslationCache:

    def __init__(self, path, enabled=True):

        self.path = Path(path)
        self.enabled = enabled

        self._lock = threading.Lock()
        self._entries = {}
        self._dirty = False

        self.hits = 0
        self.misses = 0

        self._load()

    # ------------------------------------------------------------------
    # Clé
    # ------------------------------------------------------------------
    @staticmethod
    def make_key(text, category, source_language, target_language,
                 context, provider):

        raw = json.dumps(
            [
                " ".join(str(text).split()),
                category or "",
                source_language,
                target_language,
                context or "",
                provider or ""
            ],
            ensure_ascii=False
        )

        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    # ------------------------------------------------------------------
    # Lecture / écriture
    # ------------------------------------------------------------------
    def _load(self):

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return

        if not isinstance(data, dict) or data.get("version") != CACHE_VERSION:
            return

        entries = data.get("entries")

        if isinstance(entries, dict):
            self._entries = entries

    def get(self, key):
        """Retourne {"text", "sfx"} ou None."""

        if not self.enabled:
            return None

        with self._lock:
            entry = self._entries.get(key)

        if not isinstance(entry, dict):
            self.misses += 1
            return None

        if entry.get("sfx") is True:
            self.hits += 1
            return {"text": None, "sfx": True}

        text = entry.get("text")

        if isinstance(text, str) and text.strip():
            self.hits += 1
            return {"text": text, "sfx": False}

        self.misses += 1
        return None

    def put(self, key, result):
        """Enregistre un résultat valide (jamais un échec)."""

        if not self.enabled or not isinstance(result, dict):
            return

        if result.get("missing"):
            return

        if result.get("sfx") is True:
            entry = {"sfx": True}

        elif isinstance(result.get("text"), str) and result["text"].strip():
            entry = {"text": result["text"], "sfx": False}

        else:
            return

        entry["t"] = int(time.time())

        with self._lock:
            # Réinsérer place l'entrée en dernier (la plus récente)
            self._entries.pop(key, None)
            self._entries[key] = entry
            self._dirty = True

    def save(self):

        if not self.enabled:
            return

        with self._lock:

            if not self._dirty:
                return

            excess = len(self._entries) - MAX_ENTRIES

            if excess > 0:
                for old_key in list(self._entries)[:excess]:
                    del self._entries[old_key]

            payload = json.dumps(
                {"version": CACHE_VERSION, "entries": self._entries},
                ensure_ascii=False
            )

            self._dirty = False

        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)

            temporary = self.path.with_name(self.path.name + ".tmp")
            temporary.write_text(payload, encoding="utf-8")
            os.replace(temporary, self.path)

        except OSError as error:
            # Le cache est un confort : une erreur disque ne doit jamais
            # faire échouer une traduction
            print(f"Cache de traduction non enregistré : {error}", flush=True)

    def clear(self):

        with self._lock:
            self._entries = {}
            self._dirty = False

        try:
            self.path.unlink()
        except OSError:
            pass

    def __len__(self):

        with self._lock:
            return len(self._entries)
