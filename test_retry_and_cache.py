"""Tests (sans PaddleOCR, sans vraie IA, sans PySide6) :
   - cache de traduction persistant,
   - relance des seules pages en échec,
   - export PDF (page très haute).

python test_retry_and_cache.py
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PIL import Image

from core.chapter_job import ChapterJob
from documents.exporter import export_pdf
from translation.chapter_translator import ChapterTranslator
from translation.translation_cache import TranslationCache


class FakeAI:
    """Traduit chaque ligne reçue en TR(texte) et compte les requêtes."""

    def __init__(self, model="m1"):
        self.providers = [{"max_tokens": 16000}]
        self.model = model
        self.calls = 0
        self.texts_sent = []

    def describe_providers(self):
        return [{"name": "fake", "type": "openai_compatible",
                 "model": self.model, "source": "test"}]

    def generate(self, prompt, temperature=0.2, json_mode=False,
                 cancel_check=None):
        self.calls += 1
        rows = json.loads(prompt.split("ROWS:\n")[1].split("\n\nANSWER")[0])
        self.texts_sent += [row[5] for row in rows]
        return json.dumps({"translations": [
            {"id": row[0], "text": f"TR({row[5]})"} for row in rows
        ]})


class FakePipeline:
    """OCR factice : une bulle par page, texte « hello <numéro> »."""

    def __init__(self, translator, failing=()):
        self.translator = translator
        self.failing = set(failing)
        self.ocr_calls = []

    def _check_cancel(self):
        pass

    def has_detector(self, language):
        return True

    def analyze_page(self, path, language):
        self.ocr_calls.append(Path(path).name)
        if Path(path).name in self.failing:
            raise RuntimeError("OCR en panne")
        number = Path(path).stem
        return {"width": 100, "height": 100,
                "items": [{"id": 0, "text": f"hello {number}"}]}

    def build_groups(self, items, width, height):
        return [{"gid": 0, "text": items[0]["text"],
                 "category": "dialogue", "x": 1, "y": 1}]

    def build_render_items(self, items, groups, translations):
        return [translations]

    def render_page(self, image_path, render_items, output_path):
        Image.open(image_path).save(output_path, "PNG")


def make_pages(folder, names):
    paths = []
    for name in names:
        path = folder / name
        Image.new("RGB", (50, 50), "white").save(path)
        paths.append(path)
    return paths


def run_job(pipeline, pages, out, state):
    return ChapterJob(pipeline, pages, out, "English", "French",
                      state_dir=state).run()


def main():
    root = Path(tempfile.mkdtemp())

    # --- 1. cache : un texte déjà traduit n'est pas redemandé ------------
    cache = TranslationCache(root / "cache.json")
    ai = FakeAI()
    translator = ChapterTranslator(ai_manager=ai, cache=cache)
    groups = [{"uid": "a#0", "page": 1, "text": "hello", "category": "dialogue", "x": 1, "y": 1},
              {"uid": "a#1", "page": 1, "text": "bye", "category": "dialogue", "x": 1, "y": 1}]

    first = translator.translate(groups, source_language="English", target_language="French")
    assert ai.calls == 1 and first["a#0"]["text"] == "TR(hello)"

    # Nouvelle instance (= redémarrage de l'application) : tout vient du disque
    ai2 = FakeAI()
    translator2 = ChapterTranslator(ai_manager=ai2, cache=TranslationCache(root / "cache.json"))
    again = translator2.translate(groups, source_language="English", target_language="French")
    assert ai2.calls == 0 and again == first
    print("OK  cache persistant : 0 requête à la relance")

    # Langue, contexte ou modèle différents : on redemande
    translator2.translate(groups, source_language="English", target_language="German")
    translator2.translate(groups, context="autre histoire", source_language="English", target_language="French")
    assert ai2.calls == 2
    ai3 = FakeAI(model="m2")
    ChapterTranslator(ai_manager=ai3, cache=TranslationCache(root / "cache.json")).translate(
        groups, source_language="English", target_language="French")
    assert ai3.calls == 1
    print("OK  cache : langue / contexte / modèle différents => nouvelle requête")

    # Un texte nouveau seul est envoyé
    ai4 = FakeAI()
    ChapterTranslator(ai_manager=ai4, cache=TranslationCache(root / "cache.json")).translate(
        groups + [{"uid": "a#2", "page": 1, "text": "new", "category": "dialogue", "x": 1, "y": 1}],
        source_language="English", target_language="French")
    assert ai4.texts_sent == ["new"]
    print("OK  cache : seul le texte nouveau est envoyé")

    # Cache désactivé
    off = TranslationCache(root / "cache.json", enabled=False)
    ai5 = FakeAI()
    ChapterTranslator(ai_manager=ai5, cache=off).translate(
        groups, source_language="English", target_language="French")
    assert ai5.calls == 1
    print("OK  cache désactivé : tout est redemandé")

    # --- 2. relance des seules pages en échec ----------------------------
    src = root / "src"
    out = root / "out"
    src.mkdir()
    pages = make_pages(src, ["001.png", "002.jpg", "003.png"])

    ai = FakeAI()
    translator = ChapterTranslator(ai_manager=ai, cache=TranslationCache(root / "c2.json"))
    pipeline = FakePipeline(translator, failing={"002.jpg"})

    result = run_job(pipeline, pages, out, out / ".resume")
    assert [p.name for p in result["failed_pages"]] == ["002.jpg"]
    assert len(result["images"]) == 3
    assert (out / "002.jpg").exists()          # copie de l'original
    assert ai.texts_sent == ["hello 001", "hello 003"]
    print("OK  1re passe : 2 pages traduites, 002.jpg en échec et recopiée")

    # Relance : seulement la page en échec
    pipeline.failing = set()
    pipeline.ocr_calls.clear()
    ai.texts_sent.clear()

    retry = run_job(pipeline, result["failed_pages"], out, out / ".resume")
    assert retry["failed_pages"] == []
    assert pipeline.ocr_calls == ["002.jpg"]            # pas d'OCR des autres pages
    assert ai.texts_sent == ["hello 002"]               # une seule traduction demandée
    assert (out / "002.png").exists()
    assert not (out / "002.jpg").exists()               # copie de l'original supprimée
    assert sorted(p.name for p in out.iterdir() if p.suffix) == ["001.png", "002.png", "003.png"]
    print("OK  relance : OCR et traduction de 002 seulement, copie obsolète supprimée")

    # --- 3. export PDF d'une bande très haute ----------------------------
    tall = root / "tall.png"
    Image.new("RGB", (800, 30000), "white").save(tall)
    pdf = export_pdf([tall], root / "o.pdf", dpi=96)
    assert pdf.exists() and pdf.stat().st_size > 0
    print("OK  export PDF d'une page de 30 000 px")

    print("\nTous les tests passent.")


if __name__ == "__main__":
    main()
