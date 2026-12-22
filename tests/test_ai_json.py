"""Lecture des réponses JSON de l'IA."""

import json

import pytest

from conftest import FakeAI, group
from translation.ai_manager import _clean_json
from translation.chapter_translator import ChapterTranslator


def answer(*entries):
    return json.dumps({"translations": list(entries)})


def translate(*responses, texts=("hello", "bye")):
    ai = FakeAI(responses)
    groups = [group(f"p#{i}", t) for i, t in enumerate(texts)]
    result = ChapterTranslator(ai_manager=ai).translate(groups)
    return ai, result


@pytest.mark.parametrize("raw", [
    '{"a": 1}',
    '```json\n{"a": 1}\n```',
    '```\n{"a": 1}\n```',
    'Voici la réponse :\n{"a": 1}\nBonne lecture.',
])
def test_clean_json_retire_emballage(raw):
    assert json.loads(_clean_json(raw)) == {"a": 1}


def test_ids_texte_sfx_et_espaces():
    _, result = translate(answer(
        {"id": "1", "text": "  salut  "}, {"id": 2, "sfx": True}
    ))
    assert result["p#0"] == {"text": "salut", "sfx": False}
    assert result["p#1"] == {"text": None, "sfx": True}


def test_ids_inconnus_et_doublons_ignores():
    _, result = translate(answer(
        {"id": 99, "text": "inventé"}, {"id": 1, "text": "un"},
        {"id": 1, "text": "doublon"}, {"id": 2, "text": "deux"}
    ))
    assert [r["text"] for r in result.values()] == ["un", "deux"]


@pytest.mark.parametrize("bad", [
    "pas du json",
    '{"autre": []}',
    '{"translations": "texte"}',
    '[{"id": 1, "text": "liste nue"}]',
    '{"translations": [null]}',
])
def test_reponse_invalide_puis_valide(bad):
    ai, result = translate(bad)
    assert ai.calls == 2
    assert result["p#0"]["text"] == "TR(hello)"


def test_deux_reponses_invalides():
    with pytest.raises(ValueError, match="invalide"):
        translate("x", "y")


def test_ligne_oubliee_rattrapee_seule():
    ai, result = translate(answer({"id": 1, "text": "un"}))
    assert ai.texts_sent == ["hello", "bye", "bye"]
    assert result["p#1"]["text"] == "TR(bye)"


def test_ligne_jamais_rendue_marquee_manquante():
    only_first = answer({"id": 1, "text": "un"})
    _, result = translate(only_first, only_first, only_first)
    assert result["p#1"]["missing"] is True
