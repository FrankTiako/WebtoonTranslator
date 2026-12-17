import json

from ocr.detector import TextDetector
from core.text_processor import TextProcessor


# 1. Initialiser l'OCR
detector = TextDetector()

# 2. Extraire les textes
ocr_results = detector.extract_text("samples/test.jpg")

# 3. Organiser les résultats
processor = TextProcessor()
processed_results = processor.process(ocr_results)

# 4. Afficher les résultats
for item in processed_results:
    print(item)

# 5. Enregistrer les données
with open(
    "results/processed_texts.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        processed_results,
        file,
        ensure_ascii=False,
        indent=4
    )

print("Traitement terminé.")