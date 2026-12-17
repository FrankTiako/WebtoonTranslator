
import cv2
from pathlib import Path


class ImageInpainter:

    def remove_text(
        self,
        image_path,
        mask_path,
        output_path,
        radius=1,
        method="telea"
    ):

        image = cv2.imread(str(image_path))
        mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)

        if image is None:
            raise FileNotFoundError(
                f"Image introuvable : {image_path}"
            )

        if mask is None:
            raise FileNotFoundError(
                f"Masque introuvable : {mask_path}"
            )

        if image.shape[:2] != mask.shape[:2]:
            raise ValueError(
                "Les dimensions de l'image et du masque "
                "ne correspondent pas."
            )

        if method.lower() == "telea":
            algorithm = cv2.INPAINT_TELEA

        elif method.lower() == "ns":
            algorithm = cv2.INPAINT_NS

        else:
            raise ValueError(
                "Méthode inconnue. Utilise telea ou ns."
            )

        result = cv2.inpaint(
            image,
            mask,
            radius,
            algorithm
        )

        output_path = Path(output_path)
        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        success = cv2.imwrite(
            str(output_path),
            result
        )

        if not success:
            raise RuntimeError(
                "Impossible d'enregistrer l'image."
            )

        print(f"Image nettoyée : {output_path}")

        return result
