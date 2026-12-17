
from pathlib import Path
import os
import cv2

from ocr.detector import TextDetector
from translation.translator import GeminiTranslator
from core.text_processor import TextProcessor

from cleaning.mask_generator import MaskGenerator
from cleaning.inpainting import ImageInpainter
from typesetting.text_renderer import TextRenderer

class TranslationPipeline:

    def __init__(self, font_path=None, font_size=20, font_size_mode="automatic"):

        print("Initialisation du pipeline...")

        self.detector = TextDetector()
        self.translator = GeminiTranslator()
        self.text_processor = TextProcessor()

        self.mask_generator = MaskGenerator()
        self.inpainter = ImageInpainter()
        self.text_renderer = TextRenderer(
            font_path=font_path,
            font_size=font_size,
            font_size_mode=font_size_mode
        )

        print("Pipeline prêt.")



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

        print(f"\nAnalyse de l'image : {image_path.name}")

        # 1. Extraction des textes
        print("[DEBUG] Début de l'extraction OCR...", flush=True)

        detected_items = self.detector.extract_text(image_path)

        print(
            f"[DEBUG] OCR terminé : {len(detected_items)} texte(s) détecté(s).",
            flush=True
        )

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

            success = cv2.imwrite(
                str(final_image_path),
                image
            )

            if not success:
                raise RuntimeError(
                    f"Impossible d'enregistrer l'image : {final_image_path}"
                )

            print(
                f"Aucun texte détecté. Image copiée : {final_image_path}",
                flush=True
            )

            return final_image_path

        # 2. Connaître les dimensions de l'image qu'il analyse.
        translated_items = self.text_processor.process(
            detected_items,
            image_width=self.detector.image_width,
            image_height=self.detector.image_height
        )


        # # 3. Vérification des catégories incertaines avec Gemini
        # for item in translated_items:

        #     if item.get("classification_pending", False):

        #         # Informations géométriques du texte
        #         geometry = item["geometry"]

        #         # Textes appartenant au même groupe
        #         group_texts = [
        #             other["original_text"]
        #             for other in translated_items
        #             if (
        #                 other["group_id"] == item["group_id"]
        #                 and other["id"] != item["id"]
        #             )
        #         ]

        #         classification_context = f"""
        #         Contexte général :
        #         {context if context else "Non disponible"}

        #         Position du texte :
        #         - Horizontal : {geometry["horizontal_position"]}
        #         - Vertical : {geometry["vertical_position"]}

        #         Dimensions :
        #         - Largeur : {geometry["width"]} pixels
        #         - Hauteur : {geometry["height"]} pixels
        #         - Rapport largeur/hauteur : {geometry["aspect_ratio"]}

        #         Informations du groupe :
        #         - Nombre de textes : {item["text_count"]}
        #         - Orientation : {item["group_orientation"]}
        #         - Autres textes du groupe : {group_texts}
        #         """

        #         category = self.translator.classify_text(
        #             item["original_text"],
        #             context=classification_context
        #         )

        #         item["category"] = category
        #         item["classification_pending"] = False
        #         item["classification_source"] = "gemini"

        #         print(
        #             f"Classification Gemini | "
        #             f"ID {item['id']} | "
        #             f"{item['original_text']} | "
        #             f"{category}"
        #         )

        # Analyse globale du regroupement linguistique
        linguistic_groups = self.translator.group_linguistically(
            translated_items
        )

        # Associer chaque texte à son groupe linguistique
        items_by_id = {
            item["id"]: item
            for item in translated_items
        }

        for linguistic_group_id, group_ids in enumerate(
            linguistic_groups
        ):

            for item_id in group_ids:

                items_by_id[item_id]["linguistic_group_id"] = (
                    linguistic_group_id
                )

                print(
                    f"Groupe linguistique {linguistic_group_id} "
                    f"| ID {item_id}"
                )


        # Calcul des limites de chaque groupe linguistique
        linguistic_bounds = {}

        for item in translated_items:

            group_id = item.get("linguistic_group_id")

            if group_id is None:
                continue

            box = item.get("box")

            if not box:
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

        # Associer les limites globales à chaque texte
        for item in translated_items:

            group_id = item.get("linguistic_group_id")

            if group_id in linguistic_bounds:

                item["linguistic_bounds"] = (
                    linguistic_bounds[group_id]
                )


        print("\n--- LIMITES DES GROUPES LINGUISTIQUES ---")

        for group_id, bounds in linguistic_bounds.items():

            print(
                f"Groupe {group_id} | "
                f"X: {bounds['x_min']} - {bounds['x_max']} | "
                f"Y: {bounds['y_min']} - {bounds['y_max']}"
            )


        print("\n--- DEBUG GROUPES LINGUISTIQUES ---")

        for item in translated_items:

            print(
                f"ID: {item['id']} | "
                f"Texte: {item['original_text']} | "
                f"Groupe spatial: {item.get('group_id')} | "
                f"Groupe linguistique: {item.get('linguistic_group_id')} | "
                f"Bounds: {item.get('group_bounds')}"
            )


        print(
            f"{len(translated_items)} texte(s) préparé(s)."
        )

        for item in translated_items:
            print(
                f"ID {item['id']} | "
                f"{item['category']} | "
                f"{item['original_text']}"
            )

        # 3. Traduction avec Gemini
        results = self.translator.translate_items(
            translated_items,
            context=context,
            source_language=source_language,
            target_language=target_language
        )

        print("Traduction terminée.")

        # 4. Génération du masque
        mask_path = output_dir / f"{image_path.stem}_mask.png"

        _, mask = self.mask_generator.generate_mask(
            image_path,
            results
        )

        self.mask_generator.save_mask(
            mask,
            mask_path
        )

        print("Masque généré :", mask_path)

        # 5. Suppression du texte original
        cleaned_image_path = (
            output_dir / f"{image_path.stem}_cleaned.png"
        )

        self.inpainter.remove_text(
            image_path,
            mask_path,
            cleaned_image_path,
            radius=1,
            method="telea"
        )

        print("Image nettoyée :", cleaned_image_path)

        # 6. Insertion des textes allemands
        final_image_path = (
            output_dir / f"{image_path.stem}.png"
        )

        self.text_renderer.render(
            cleaned_image_path,
            results,
            final_image_path,
            original_image_path=image_path
        )

        print("Image finale :", final_image_path)

        # Suppression des fichiers temporaires
        for temporary_file in [mask_path, cleaned_image_path]:

            if temporary_file.exists():
                os.remove(temporary_file)

                print(
                    f"Fichier temporaire supprimé : {temporary_file}"
                )

        return final_image_path
