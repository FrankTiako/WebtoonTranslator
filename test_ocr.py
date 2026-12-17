# -*- coding: utf-8 -*-

from ocr.detector import TextDetector

image_path = input("Image path: ")

print("Initialisation du detecteur...", flush=True)
detector = TextDetector()

print("Debut du test OCR...", flush=True)
results = detector.extract_text(image_path)

print("OCR termine avec succes.", flush=True)
print("Nombre de textes detectes :", len(results))
