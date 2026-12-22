
import json

from typesetting.text_renderer import TextRenderer


# Charger les traductions Gemini
with open(
    "results/pipeline_results.json",
    "r",
    encoding="utf-8"
) as file:

    translated_items = json.load(file)


# Initialiser le moteur
renderer = TextRenderer()

# Insérer les textes allemands
renderer.render(
    image_path="results/cleaned_test.png",
    items=translated_items,
    output_path="results/final_webtoon.png",
    padding=3
)

print("Composition terminée.")
