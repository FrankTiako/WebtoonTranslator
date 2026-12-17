
import cv2
import numpy as np

from pathlib import Path


class MaskGenerator:

    def generate_mask(
        self,
        image_path,
        items,
        padding=1,
        min_confidence=0.60
    ):

        image_path = Path(image_path)
        image = cv2.imread(str(image_path))

        if image is None:
            raise FileNotFoundError(
                f"Impossible de charger : {image_path}"
            )

        height, width = image.shape[:2]

        mask = np.zeros(
            (height, width),
            dtype=np.uint8
        )

        for item in items:

            box = item.get("box")

            if not box:
                continue

            confidence = item.get("confidence", 1.0)

            if confidence < min_confidence:
                continue

            points = np.array(
                box,
                dtype=np.int32
            )

            points[:, 0] = np.clip(
                points[:, 0], 0, width - 1
            )

            points[:, 1] = np.clip(
                points[:, 1], 0, height - 1
            )

            cv2.fillPoly(
                mask,
                [points],
                255
            )

        # Dilatation minimale pour éviter
        # de fusionner les lignes rapprochées.
        if padding > 0:

            kernel_size = padding * 2 + 1

            kernel = np.ones(
                (kernel_size, kernel_size),
                np.uint8
            )

            mask = cv2.dilate(
                mask,
                kernel,
                iterations=1
            )

        return image, mask

    def save_mask(self, mask, output_path):

        output_path = Path(output_path)

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        cv2.imwrite(
            str(output_path),
            mask
        )

        print(f"Masque enregistré : {output_path}")
