from pathlib import Path

import cv2
from PIL import Image

from ocr.detector import TextDetector
from translation.translator import GeminiTranslator
from core.text_processor import TextProcessor

from cleaning.mask_generator import MaskGenerator
from typesetting.text_renderer import TextRenderer


class TranslationCancelled(Exception):
    """Levée quand l'utilisateur arrête la traduction."""


class TranslationPipeline:

    def __init__(
        self,
        font_path=None,
        font_size=20,
        font_size_mode="automatic",
        verbose=False
    ):

        print("Initialisation du pipeline...")

        # verbose=True réaffiche les messages de debug détaillés
        self.verbose = verbose

        # Fonction sans argument, renvoie True si l'arrêt est demandé
        # (branchée par le worker)
        self.cancel_check = None

        self.detector = TextDetector()
        self.translator = GeminiTranslator()
        self.text_processor = TextProcessor()

        self.mask_generator = MaskGenerator()
        self.text_renderer = TextRenderer(
            font_path=font_path,
            font_size=font_size,
            font_size_mode=font_size_mode
        )

        print("Pipeline prêt.")



    def _log(self, message):

        if self.verbose:
            print(message, flush=True)



    def _check_cancel(self):

        if self.cancel_check and self.cancel_check():
            raise TranslationCancelled(
                "Traduction arrêtée par l'utilisateur."
            )



    def process_image(
        self,
        image_path,
        context=None,
        source_language="English",
        target_language="German",
        output_dir="results"
    ):

        image_path = Path(image_path)

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        if not image_path.exists():
            raise FileNotFoundError(
                f"Image introuvable : {image_path}"
            )

        print(f"Analyse de l'image : {image_path.name}", flush=True)

        self._check_cancel()

        # 1. Extraction des textes (OCR)
        detected_items = self.detector.extract_text(image_path)

        self._log(f"OCR terminé : {len(detected_items)} texte(s).")

        self._check_cancel()

        # Si aucun texte n'est détecté, conserver l'image originale
        if not detected_items:

            final_image_path = (
                output_dir / f"{image_path.stem}_translated.png"
            )

            image = cv2.imread(str(image_path))

            if image is None:
                raise ValueError(
                    f"Impossible de charger l'image : {image_path}"
                )

            success = cv2.imwrite(str(final_image_path), image)

            if not success:
                raise RuntimeError(
                    f"Impossible d'enregistrer l'image : {final_image_path}"
                )

            print(
                f"Aucun texte détecté. Image copiée : {final_image_path}",
                flush=True
            )

            return final_image_path

        # 2. Préparation des textes (catégories, géométrie, groupes)
        translated_items = self.text_processor.process(
            detected_items,
            image_width=self.detector.image_width,
            image_height=self.detector.image_height
        )

        # 3. Regroupement linguistique
        # Avec un seul fragment, il n'y a rien à regrouper : on évite
        # un aller-retour complet avec l'IA.
        if len(translated_items) > 1:
            linguistic_groups = self.translator.group_linguistically(
                translated_items
            )
        else:
            linguistic_groups = [
                [item["id"]] for item in translated_items
            ]

        self._check_cancel()

        items_by_id = {
            item["id"]: item
            for item in translated_items
        }

        for linguistic_group_id, group_ids in enumerate(linguistic_groups):

            for item_id in group_ids:
                items_by_id[item_id]["linguistic_group_id"] = (
                    linguistic_group_id
                )

        # Limites de chaque groupe linguistique
        linguistic_bounds = {}

        for item in translated_items:

            group_id = item.get("linguistic_group_id")
            box = item.get("box")

            if group_id is None or not box:
                continue

            x_min = min(point[0] for point in box)
            y_min = min(point[1] for point in box)
            x_max = max(point[0] for point in box)
            y_max = max(point[1] for point in box)

            if group_id not in linguistic_bounds:

                linguistic_bounds[group_id] = {
                    "x_min": x_min,
                    "y_min": y_min,
                    "x_max": x_max,
                    "y_max": y_max
                }

            else:

                bounds = linguistic_bounds[group_id]

                bounds["x_min"] = min(bounds["x_min"], x_min)
                bounds["y_min"] = min(bounds["y_min"], y_min)
                bounds["x_max"] = max(bounds["x_max"], x_max)
                bounds["y_max"] = max(bounds["y_max"], y_max)

        for item in translated_items:

            group_id = item.get("linguistic_group_id")

            if group_id in linguistic_bounds:
                item["linguistic_bounds"] = linguistic_bounds[group_id]

        print(
            f"{len(translated_items)} texte(s) préparé(s), "
            f"{len(linguistic_groups)} groupe(s).",
            flush=True
        )

        # 4. Traduction
        results = self.translator.translate_items(
            translated_items,
            context=context,
            source_language=source_language,
            target_language=target_language
        )

        self._check_cancel()

        # 5. Masque + suppression du texte original, entièrement en
        # mémoire (plus de fichiers temporaires à écrire puis relire)
        original_bgr, mask = self.mask_generator.generate_mask(
            image_path,
            results
        )

        if mask.any():
            cleaned_bgr = cv2.inpaint(
                original_bgr,
                mask,
                1,
                cv2.INPAINT_TELEA
            )
        else:
            cleaned_bgr = original_bgr

        self._check_cancel()

        # 6. Insertion des textes traduits
        cleaned_image = Image.fromarray(
            cv2.cvtColor(cleaned_bgr, cv2.COLOR_BGR2RGB)
        )

        original_image = Image.fromarray(
            cv2.cvtColor(original_bgr, cv2.COLOR_BGR2RGB)
        )

        final_image_path = output_dir / f"{image_path.stem}.png"

        self.text_renderer.render(
            cleaned_image,
            results,
            final_image_path,
            original_image_path=original_image
        )

        print(f"Image finale : {final_image_path}", flush=True)

        return final_image_path