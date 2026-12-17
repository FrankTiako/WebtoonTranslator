
from cleaning.inpainting import ImageInpainter


inpainter = ImageInpainter()

result = inpainter.remove_text(
    image_path="samples/test.jpg",
    mask_path="results/text_mask.png",
    output_path="results/cleaned_test.png",
    radius=1,
    method="telea"
)

print("Nettoyage terminé avec succès.")
