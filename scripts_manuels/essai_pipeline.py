
import json

from core.pipeline import TranslationPipeline


pipeline = TranslationPipeline()

results = pipeline.process_image(
    "samples/0181.jpg",
    context="Webtoon fantasy. Preserve character names and dialogue tone."
)

print(
    "Largeur :",
    pipeline.detector.image_width
)

print(
    "Hauteur :",
    pipeline.detector.image_height
)

print("\n=== RÉSULTATS DU PIPELINE ===")

for item in results:

    print("\nID :", item["id"])
    print("Original :", item["original_text"])
    print("Allemand :", item["translated_text"])
    print("Confiance :", item["confidence"])
    print("Coordonnées :", item["box"])
    print("Statut :", item["status"])
    print("Proximité :", item["proximity"])
    print("Groupe :", item["group_id"])
    print("Nombre de textes :", item["text_count"])
    print("Catégorie du groupe :", item["group_category"])
    print("Centre du groupe :", item["group_center"])

# Sauvegarde des résultats
with open(
    "results/pipeline_results.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        results,
        file,
        ensure_ascii=False,
        indent=4
    )

print("\nRésultats enregistrés dans results/pipeline_results.json")
