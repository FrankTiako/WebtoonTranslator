"""Cache de traduction, relance des pages en échec, export PDF."""

from pathlib import Path

from PIL import Image

from conftest import FakeAI, group
from core.chapter_job import ChapterJob
from documents.exporter import export_pdf
from translation.chapter_translator import ChapterTranslator
from translation.translation_cache import TranslationCache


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


def translator(tmp_path, ai):
    return ChapterTranslator(
        ai_manager=ai, cache=TranslationCache(tmp_path / "cache.json")
    )


def run_job(pipeline, pages, out):
    return ChapterJob(pipeline, pages, out, "English", "French",
                      state_dir=out / ".resume").run()


def test_cache_persistant(tmp_path):
    groups = [group("a#0", "hello")]
    first = translator(tmp_path, FakeAI()).translate(groups)

    ai = FakeAI()
    assert translator(tmp_path, ai).translate(groups) == first
    assert ai.calls == 0

    translator(tmp_path, ai).translate(groups, target_language="German")
    translator(tmp_path, ai).translate(groups, context="autre")
    assert ai.calls == 2

    other = FakeAI(model="m2")
    translator(tmp_path, other).translate(groups)
    assert other.calls == 1


def test_cache_n_envoie_que_le_nouveau(tmp_path):
    translator(tmp_path, FakeAI()).translate([group("a#0", "hello")])

    ai = FakeAI()
    translator(tmp_path, ai).translate(
        [group("a#0", "hello"), group("a#1", "new")]
    )
    assert ai.texts_sent == ["new"]


def test_cache_desactive(tmp_path):
    groups = [group("a#0", "hello")]
    translator(tmp_path, FakeAI()).translate(groups)

    ai = FakeAI()
    ChapterTranslator(ai_manager=ai, cache=TranslationCache(
        tmp_path / "cache.json", enabled=False
    )).translate(groups)
    assert ai.calls == 1


def test_relance_des_seules_pages_en_echec(tmp_path, make_pages):
    pages = make_pages(["001.png", "002.jpg", "003.png"])
    out = tmp_path / "out"
    ai = FakeAI()
    pipeline = FakePipeline(translator(tmp_path, ai), failing={"002.jpg"})

    result = run_job(pipeline, pages, out)
    assert [p.name for p in result["failed_pages"]] == ["002.jpg"]
    assert len(result["images"]) == 3
    assert (out / "002.jpg").exists()

    pipeline.failing = set()
    pipeline.ocr_calls.clear()
    ai.texts_sent.clear()

    retry = run_job(pipeline, result["failed_pages"], out)
    assert retry["failed_pages"] == []
    assert pipeline.ocr_calls == ["002.jpg"]
    assert ai.texts_sent == ["hello 002"]
    assert sorted(p.name for p in out.iterdir() if p.suffix) == [
        "001.png", "002.png", "003.png"
    ]


def test_export_pdf_page_tres_haute(tmp_path):
    tall = tmp_path / "tall.png"
    Image.new("RGB", (800, 30000), "white").save(tall)
    assert export_pdf([tall], tmp_path / "o.pdf").stat().st_size > 0
