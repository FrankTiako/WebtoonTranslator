from translation.translator import GeminiTranslator

translator = GeminiTranslator()

items = [
    {
        "id": 1,
        "original_text": "THEY KILLED",
        "category": "narration",
        "group_id": 1,
        "reading_order": 1,
        "geometry": {"center_x": 200, "center_y": 100}
    },
    {
        "id": 2,
        "original_text": "THREE OF THE FIVE",
        "category": "narration",
        "group_id": 2,
        "reading_order": 2,
        "geometry": {"center_x": 200, "center_y": 220}
    },
    {
        "id": 3,
        "original_text": "DEMON KINGS",
        "category": "narration",
        "group_id": 3,
        "reading_order": 3,
        "geometry": {"center_x": 200, "center_y": 340}
    },
    {
        "id": 4,
        "original_text": "WHERE ARE YOU GOING?",
        "category": "dialogue",
        "group_id": 4,
        "reading_order": 4,
        "geometry": {"center_x": 700, "center_y": 500}
    },
    {
        "id": 5,
        "original_text": "I AM GOING HOME.",
        "category": "dialogue",
        "group_id": 5,
        "reading_order": 5,
        "geometry": {"center_x": 700, "center_y": 650}
    }
]

groups = translator.group_linguistically(items)

print("\nRésultat du regroupement :")
print(groups)
