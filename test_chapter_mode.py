"""Tests du mode chapitre (sans PaddleOCR ni vraie IA) : python test_chapter_mode.py"""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PIL import Image
from core.cancellation import TranslationCancelled
from core.chapter_pipeline import ChapterPipeline
from translation.chapter_translator import ChapterTranslator, DATA_MARKER


class FakeAI:
    """Traduit chaque groupe reçu en TR(texte)."""
    def __init__(self, max_tokens=4096, omit_first=None, garbage_calls=0, fail_after=None, truncate_first=None):
        self.max_tokens = max_tokens
        self.omit_first = omit_first or set()
        self.garbage_calls = garbage_calls
        self.fail_after = fail_after
        self.truncate_first = truncate_first
        self.calls = []
    def min_output_tokens(self):
        return self.max_tokens
    def generate(self, prompt, temperature=0.2, json_mode=False):
        n = len(self.calls)
        self.calls.append(prompt)
        if self.fail_after is not None and n >= self.fail_after:
            raise RuntimeError("Tous les fournisseurs IA disponibles ont échoué")
        if n < self.garbage_calls:
            return "ceci n'est pas du json"
        data = json.loads(prompt.split(DATA_MARKER + "\n")[1].split("\n")[0])
        out = []
        for page in data["pages"]:
            for g in page["groups"]:
                if n == 0 and g["id"] in self.omit_first:
                    continue
                out.append({"id": g["id"], "text": "TR(" + g["text"] + ")"})
        text = json.dumps({"translations": out}, ensure_ascii=False)
        if n == 0 and self.truncate_first:
            text = text[:int(len(text) * self.truncate_first)]
        return text


class FakeGrouper:
    """Remplace GeminiTranslator.group_linguistically : 1 groupe par bulle."""
    def __init__(self): self.calls = 0
    def group_linguistically(self, items):
        self.calls += 1
        groups = {}
        for it in sorted(items, key=lambda i: i["reading_order"]):
            groups.setdefault(it["group_id"], []).append(it["id"])
        return list(groups.values())


class FakePipeline:
    def __init__(self, texts_per_page=6, ocr_fail=None):
        self.translator = FakeGrouper()
        self.cancel = False
        self.cancel_after_renders = None
        self.ocr_calls = []
        self.rendered = []
        self.texts_per_page = texts_per_page
        self.ocr_fail = ocr_fail or set()
    def _check_cancel(self):
        if self.cancel: raise TranslationCancelled("stop")
    def analyze_image(self, path):
        self.ocr_calls.append(Path(path).name)
        if Path(path).name in self.ocr_fail: raise ValueError("OCR cassé")
        items = []
        for k in range(1, self.texts_per_page + 1):
            y = k * 100
            items.append({"id": k, "original_text": f"{Path(path).stem}-t{k}", "category": "other",
                          "reading_order": k, "group_id": (k + 1) // 2,
                          "box": [[10, y], [90, y], [90, y + 20], [10, y + 20]], "confidence": 0.9})
        return items, 100, 1000
    def render_page(self, path, items, output_dir):
        out = Path(output_dir) / (Path(path).stem + ".png")
        out.write_text(json.dumps([(i["id"], i["translated_text"], i["group_translated_text"], i["linguistic_bounds"]) for i in items]))
        self.rendered.append(Path(path).name)
        if self.cancel_after_renders and len(self.rendered) >= self.cancel_after_renders:
            self.cancel = True
        return out


def make_pages(tmp, n):
    paths = []
    for i in range(1, n + 1):
        p = Path(tmp) / f"p{i:02d}.png"
        Image.new("RGB", (4, 4), (i, i, i)).save(p)
        paths.append(p)
    return paths

def run(pipe, ai, pages, out, grouping=True, **kw):
    cp = ChapterPipeline(pipe, ChapterTranslator(ai_manager=ai, cancel_check=pipe._check_cancel, **kw), linguistic_grouping=grouping)
    return cp, cp.process_chapter(pages, "English", "French", out, chapter_key="ch1")

def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: sys.exit(1)

# 1. Chapitre qui tient dans un lot : N groupages + 1 traduction
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 10); out = Path(tmp) / "out"
ai = FakeAI(max_tokens=16000); pipe = FakePipeline()
cp, r = run(pipe, ai, pages, out)
ok(r["grouping_requests"] == 10 and r["translation_requests"] == 1, f"10 pages -> {r['grouping_requests']} groupages + {r['translation_requests']} traduction")
ok(len(r["results"]) == 10 and not r["failed"] and r["untranslated"] == 0, "10 pages rendues, rien en échec")
ok(not (out / "_cache" / "ch1.json").exists(), "cache supprimé après succès complet")
render = json.loads((out / "p01.png").read_text())
ok(render[0][1] == "TR(p01-t1 p01-t2)" and render[1][1] == "" and render[1][2] == "TR(p01-t1 p01-t2)", "un groupe = un texte complet traduit, placé dans le 1er fragment")
ok(render[0][3] == {"x_min": 10, "y_min": 100, "x_max": 90, "y_max": 220}, "boîte du groupe issue de l'OCR (coordonnées locales)")
prompt = ai.calls[0]
ok("x_min" not in prompt and '"box"' not in prompt, "aucune coordonnée envoyée à l'IA pour la traduction")
ok('"text":"p01-t1 p01-t2"' in prompt, "l'IA reçoit le texte complet de chaque groupe")

# 2. Budget serré -> plusieurs lots de traduction
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 30); out = Path(tmp) / "out"
ai = FakeAI(max_tokens=1200); pipe = FakePipeline()
cp, r = run(pipe, ai, pages, out)
ok(r["translation_requests"] > 1 and len(r["results"]) == 30, f"30 pages, max_tokens=1200 -> {r['translation_requests']} lots de traduction")
ok("TRADUCTIONS PRÉCÉDENTES" in ai.calls[1] and "TRADUCTIONS PRÉCÉDENTES" not in ai.calls[0], "le lot 2 reçoit le contexte du lot 1, pas le lot 1")

# 3. Mode sans IA pour le groupage
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 10); out = Path(tmp) / "out"
ai = FakeAI(max_tokens=16000); pipe = FakePipeline()
cp, r = run(pipe, ai, pages, out, grouping=False)
ok(r["requests"] == 1 and pipe.translator.calls == 0, "groupage local -> 1 seule requête pour 10 pages")

# 4. Groupe oublié par l'IA -> seul le manquant est redemandé
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 3); out = Path(tmp) / "out"
ai = FakeAI(max_tokens=16000, omit_first={"2_1"}); pipe = FakePipeline()
cp, r = run(pipe, ai, pages, out)
ok(r["translation_requests"] == 2 and r["untranslated"] == 0, "groupe oublié -> 2 requêtes de traduction, tout traduit")
second = json.loads(ai.calls[1].split(DATA_MARKER + "\n")[1].split("\n")[0])
ok([g["id"] for p in second["pages"] for g in p["groups"]] == ["2_1"], "la reprise ne contient que le groupe manquant")

# 5. JSON invalide -> bissection
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 4); out = Path(tmp) / "out"
ai = FakeAI(max_tokens=16000, garbage_calls=1); pipe = FakePipeline()
cp, r = run(pipe, ai, pages, out)
ok(r["translation_requests"] == 3 and len(r["results"]) == 4, f"JSON invalide -> bissection ({r['translation_requests']} requêtes), 4 pages traduites")

# 6. Échec persistant -> textes laissés tels quels, pas d'exception
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 2); out = Path(tmp) / "out"
ai = FakeAI(max_tokens=16000, garbage_calls=99); pipe = FakePipeline(texts_per_page=2)
cp, r = run(pipe, ai, pages, out)
ok(r["untranslated"] == 2 and len(r["results"]) == 2, f"IA inutilisable -> {r['untranslated']} groupes en échec, pages quand même produites")
ok(len(ai.calls) <= 12, f"nombre de requêtes borné ({len(ai.calls)})")
ok((out / "_cache" / "ch1.json").exists(), "cache conservé pour retenter")
ok(json.loads((out / "p01.png").read_text()) == [], "page sans traduction : aucun texte effacé ni écrit")

# 7. Arrêt puis reprise : ni OCR, ni groupage refaits
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 30); out = Path(tmp) / "out"
ai = FakeAI(max_tokens=1200); pipe = FakePipeline(); pipe.cancel_after_renders = 8
try:
    run(pipe, ai, pages, out); ok(False, "arrêt attendu")
except TranslationCancelled:
    ok(True, f"arrêt pris en compte après {len(pipe.rendered)} pages rendues")
ok((out / "_cache" / "ch1.json").exists(), "cache présent après l'arrêt")
pipe2 = FakePipeline(); ai2 = FakeAI(max_tokens=1200)
cp, r = run(pipe2, ai2, pages, out)
ok(pipe2.ocr_calls == [] and pipe2.translator.calls == 0, "reprise : aucun OCR ni groupage refaits")
ok(len(r["results"]) == 30 and r["untranslated"] == 0, f"reprise : chapitre terminé avec {r['translation_requests']} requête(s) de traduction")

# 8. Changement de langue -> cache ignoré
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 2); out = Path(tmp) / "out"
run(FakePipeline(texts_per_page=1), FakeAI(garbage_calls=99, max_tokens=16000), pages, out)
pipe3 = FakePipeline(texts_per_page=1)
cp2 = ChapterPipeline(pipe3, ChapterTranslator(ai_manager=FakeAI(max_tokens=16000)))
cp2.process_chapter(pages, "English", "German", out, chapter_key="ch1")
ok(len(pipe3.ocr_calls) == 2, "autre langue cible -> cache ignoré (OCR refait)")

# 9. Échec d'OCR sur une page : les autres continuent
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 3); out = Path(tmp) / "out"
pipe = FakePipeline(ocr_fail={"p02.png"})
cp, r = run(pipe, FakeAI(max_tokens=16000), pages, out)
ok(len(r["results"]) == 2 and list(r["failed"]) == [str(pages[1])], "page en erreur OCR signalée, les autres traduites")

# 10. Panne de l'IA en cours de route : progression gardée, reprise possible
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 30); out = Path(tmp) / "out"
ai = FakeAI(max_tokens=1200, fail_after=2); pipe = FakePipeline()
try:
    run(pipe, ai, pages, out); ok(False, "erreur attendue")
except RuntimeError as e:
    ok("sauvegardée" in str(e) and len(pipe.rendered) > 0, f"panne IA -> {len(pipe.rendered)} pages déjà rendues, message de reprise")
pipe2 = FakePipeline()
cp, r = run(pipe2, FakeAI(max_tokens=1200), pages, out)
ok(pipe2.ocr_calls == [] and len(r["results"]) == 30, "reprise après panne : chapitre terminé sans OCR")

# 11. Panne de l'IA pendant le groupage : reprise sans refaire les pages déjà groupées
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 6); out = Path(tmp) / "out"
pipe = FakePipeline()
orig = pipe.translator.group_linguistically
def flaky(items, _n=[0]):
    _n[0] += 1
    if _n[0] == 4: raise RuntimeError("Tous les fournisseurs IA disponibles ont échoué")
    return orig(items)
pipe.translator.group_linguistically = flaky
try:
    run(pipe, FakeAI(max_tokens=16000), pages, out); ok(False, "erreur attendue")
except RuntimeError as e:
    ok("sauvegardée" in str(e), "panne pendant le groupage -> message de reprise")
pipe2 = FakePipeline()
cp, r = run(pipe2, FakeAI(max_tokens=16000), pages, out)
ok(pipe2.translator.calls == 3 and len(r["results"]) == 6, f"reprise : seulement {pipe2.translator.calls} groupages refaits sur 6 pages")

# 12. Tout le chapitre en UNE requête, groupage local
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 40); out = Path(tmp) / "out"
ai = FakeAI(max_tokens=1200); pipe = FakePipeline()   # budget minuscule, ignoré
cp = ChapterPipeline(pipe, ChapterTranslator(ai_manager=ai, single_request=True, cancel_check=pipe._check_cancel), linguistic_grouping=False)
r = cp.process_chapter(pages, "English", "French", out, chapter_key="ch1")
ok(r["requests"] == 1 and len(ai.calls) == 1 and pipe.translator.calls == 0, "40 pages -> 1 seule requête IA, 0 groupage IA")
ok(len(r["results"]) == 40 and r["untranslated"] == 0, "les 40 pages sont traduites")

# 13. Réponse tronquée : on garde ce qui est lisible, on redemande le reste
tmp = tempfile.mkdtemp(); pages = make_pages(tmp, 40); out = Path(tmp) / "out"
ai = FakeAI(max_tokens=1200, truncate_first=0.5); pipe = FakePipeline()
cp = ChapterPipeline(pipe, ChapterTranslator(ai_manager=ai, single_request=True, cancel_check=pipe._check_cancel), linguistic_grouping=False)
r = cp.process_chapter(pages, "English", "French", out, chapter_key="ch1")
first = json.loads(ai.calls[0].split(DATA_MARKER + "\n")[1].split("\n")[0])
total_groups = sum(len(p["groups"]) for p in first["pages"])
second = json.loads(ai.calls[1].split(DATA_MARKER + "\n")[1].split("\n")[0])
redo = sum(len(p["groups"]) for p in second["pages"])
ok(r["untranslated"] == 0 and len(r["results"]) == 40, "réponse coupée à 50 % -> chapitre quand même complet")
ok(0 < redo < total_groups and r["translation_requests"] == 2, f"seuls {redo} groupes sur {total_groups} redemandés (2 requêtes au total)")

print("\nTOUS LES TESTS PASSENT")
