
from translation.translator import GeminiTranslator

translator = GeminiTranslator()

texts = [
    "I will never forgive you!",
    "What are you doing here?",
    "You have no idea who you're dealing with."
]

print("\n=== TEST DE TRADUCTION ===")

for text in texts:

    translation = translator.translate_text(text)

    print("\nAnglais :", text)
    print("Allemand :", translation)
    print("----------------------------")
