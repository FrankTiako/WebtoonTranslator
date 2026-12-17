from core.text_processor import TextProcessor

processor = TextProcessor()

tests = [
    "THROB",
    "BOOM",
    "I WILL FIND YOU!",
    "MY ADMISSION LETTER!",
    "WHY ARE YOU HERE?",
    "NEW QUEST",
    "SYSTEM ACTIVATED",
    "CRASH",
    "WELCOME TO THE TOWER",
    "YOU MUST LEAVE!"
]

for text in tests:
    print(f"{text:30} -> {processor.classify_text(text)}")

additional_tests = [
    "MY ADMISSION LETTER!",
    "WELCOME!",
    "HELP!",
    "STOP!",
    "THE KING'S RETURN",
    "QUEST COMPLETED",
    "ARE YOU READY!",
    "WHO ARE YOU?"
]

for text in additional_tests:
    print(f"{text:30} -> {processor.classify_text(text)}")