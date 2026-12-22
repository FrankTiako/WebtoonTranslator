
from translation.translator import GeminiTranslator

translator = GeminiTranslator()

tests = [
    {
        "original_text": "THROB",
        "category": "sound_effect"
    },
    {
        "original_text": "I WILL FIND YOU!",
        "category": "dialogue"
    },
    {
        "original_text": "MY ADMISSION LETTER!",
        "category": "other"
    }
]

results = translator.translate_items(tests)

for item in results:
    print("\nOriginal :", item["original_text"])
    print("Catégorie :", item["category"])
    print("Traduction :", item["translated_text"])
