
from translation.translator import GeminiTranslator

translator = GeminiTranslator()

items = [
    {
        "id": 1,
        "original_text": "NO, STILL NOT.",
        "category": "dialogue",
        "group_id": 1,
        "reading_order": 1
    },
    {
        "id": 2,
        "original_text": "I THINK HE MUST TOLD HER",
        "category": "thought",
        "group_id": 1,
        "reading_order": 2
    },
    {
        "id": 3,
        "original_text": "TO HIDE BEFORE WE",
        "category": "dialogue",
        "group_id": 1,
        "reading_order": 3
    },
    {
        "id": 4,
        "original_text": "CAME TO ARREST HIM.",
        "category": "dialogue",
        "group_id": 1,
        "reading_order": 4
    }
]

results = translator.translate_items(
    items,
    context="Webtoon fantasy. Preserve character names and dialogue tone."
)

print("\n=== TEST DE TRADUCTION PAR GROUPE ===")

for item in results:
    print("\nID :", item["id"])
    print("Original :", item["original_text"])
    print("Traduction individuelle :", item["translated_text"])
    print("Traduction du groupe :", item["group_translated_text"])
    print("Statut :", item["status"])
