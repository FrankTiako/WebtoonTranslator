"""Outils communs. Aucun test n'a besoin de PaddleOCR, d'une IA ou du réseau."""

import json
import sys
import types

import pytest
from PIL import Image

# PaddleOCR est lourd (et inutile ici) : remplacé par une coquille vide
_paddle = types.ModuleType("paddleocr")
_paddle.PaddleOCR = object
sys.modules["paddleocr"] = _paddle


class FakeAI:
    """Sans réponse imposée, traduit chaque ligne reçue en TR(texte)."""

    def __init__(self, responses=(), model="m1"):
        self.providers = [{"max_tokens": 16000}]
        self.model = model
        self.responses = list(responses)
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

        if self.responses:
            return self.responses.pop(0)

        return json.dumps({"translations": [
            {"id": row[0], "text": f"TR({row[5]})"} for row in rows
        ]})


def group(uid, text, page=1):
    return {"uid": uid, "page": page, "text": text,
            "category": "dialogue", "x": 1, "y": 1}


@pytest.fixture
def make_pages(tmp_path):
    def make(names, size=(50, 50), folder="src"):
        target = tmp_path / folder
        target.mkdir(exist_ok=True)
        paths = []

        for name in names:
            path = target / name
            Image.new("RGB", size, "white").save(path)
            paths.append(path)

        return paths

    return make
