
import json
import cv2

from cleaning.mask_generator import MaskGenerator


image_path = "samples/test.jpg"

with open(
    "results/pipeline_results.json",
    "r",
    encoding="utf-8"
) as file:

    items = json.load(file)


generator = MaskGenerator()

image, mask = generator.generate_mask(
    image_path,
    items,
    padding=1
)

generator.save_mask(
    mask,
    "results/text_mask.png"
)

# Créer une prévisualisation en rouge
overlay = image.copy()

overlay[mask > 0] = (0, 0, 255)

preview = cv2.addWeighted(
    image,
    0.7,
    overlay,
    0.3,
    0
)

cv2.imwrite(
    "results/mask_preview.png",
    preview
)

print("Prévisualisation enregistrée.")
