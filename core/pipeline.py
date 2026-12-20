from collections import Counter, OrderedDict
from pathlib import Path

import cv2
from PIL import Image

from core.errors import TranslationCancelled  # noqa: F401  (ré-exportée)
from core.text_processor import TextProcessor
from cleaning.mask_generator import MaskGenerator
from ocr.detector import TextDetector
from translation.ai_manager import PROJECT_ROOT
from translation.chapter_translator import ChapterTranslator
from translation.translation_cache import TranslationCache
from typesetting.text_renderer import TextRenderer


class TranslationPipeline:
    """Étapes d'une page, utilisées par core/chapter_job.py :

        analyze_page()       OCR + analyse locale (une langue source)
        build_groups()       regroupement local des fragments, sans IA,
                             onomatopées écartées
        (traduction)         faite pour TOUT le chapitre par ChapterTranslator
        build_render_items() applique les traductions aux fragments
        render_page()        efface le texte d'origine et pose la traduction
    """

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

        # Un détecteur OCR par langue source, créé à la première demande
        self._detectors = {}

        # Traductions déjà obtenues (retrouvées localement lors des relances)
        self.translation_cache = TranslationCache(
            PROJECT_ROOT / "translation_cache.json"
        )

        self.translator = ChapterTranslator(
            cancel_check=self._cancelled,
            cache=self.translation_cache
        )
        self.text_processor = TextProcessor()

        self.mask_generator = MaskGenerator()
        self.text_renderer = TextRenderer(
            font_path=font_path,
            font_size=font_size,
            font_size_mode=font_size_mode
        )

        print("Pipeline prêt.")

    # ------------------------------------------------------------------
    # Annulation / journal
    # ------------------------------------------------------------------
    def _log(self, message):

        if self.verbose:
            print(message, flush=True)

    def _cancelled(self):

        return bool(self.cancel_check and self.cancel_check())

    def _check_cancel(self):

        if self._cancelled():
            raise TranslationCancelled(
                "Traduction arrêtée par l'utilisateur."
            )

    # ------------------------------------------------------------------
    # OCR : une instance par langue, mise en cache
    # ------------------------------------------------------------------
    def get_detector(self, language):

        if language not in self._detectors:
            self._detectors[language] = TextDetector(language=language)

        return self._detectors[language]

    def has_detector(self, language):

        return language in self._detectors

    # ------------------------------------------------------------------
    # 1. Analyse d'une page (OCR + traitement local)
    # ------------------------------------------------------------------
    def analyze_page(self, image_path, source_language="English"):
        """Retourne {"width", "height", "items"} (items = textes traités).

        Le résultat est sérialisable en JSON (utilisé pour la reprise).
        """

        image_path = Path(image_path)

        if not image_path.exists():
            raise FileNotFoundError(f"Image introuvable : {image_path}")

        detector = self.get_detector(source_language)

        detected_items = detector.extract_text(image_path)

        width = detector.image_width
        height = detector.image_height

        self._log(f"OCR terminé : {len(detected_items)} texte(s).")

        items = self.text_processor.process(
            detected_items,
            image_width=width,
            image_height=height
        ) if detected_items else []

        return {"width": width, "height": height, "items": items}

    # ------------------------------------------------------------------
    # 2. Regroupement LOCAL (sans IA)
    # ------------------------------------------------------------------
    def build_groups(self, items, image_width, image_height):
        """Un groupe = les fragments voisins d'une même bulle / zone de
        texte (distance, voir TextProcessor.group_nearby_texts).

        Les fragments classés « sound_effect » sont écartés : ils ne sont
        ni traduits, ni effacés. Ils restent donc intacts dans l'image,
        même s'ils se trouvent à côté d'une bulle.
        """

        spatial = OrderedDict()

        ordered = sorted(
            items,
            key=lambda item: item.get("reading_order", item.get("id", 0))
        )

        for item in ordered:

            key = item.get("group_id")

            if key is None:
                key = f"single_{item['id']}"

            spatial.setdefault(key, []).append(item)

        groups = []

        for fragments in spatial.values():

            kept = [
                fragment for fragment in fragments
                if fragment.get("category") != "sound_effect"
            ]

            if not kept:
                continue

            text = " ".join(
                fragment.get("original_text", "").strip()
                for fragment in kept
                if fragment.get("original_text", "").strip()
            )

            if not text:
                continue

            xs_min, ys_min, xs_max, ys_max = [], [], [], []

            for fragment in kept:

                box = fragment["box"]

                xs_min.append(min(point[0] for point in box))
                ys_min.append(min(point[1] for point in box))
                xs_max.append(max(point[0] for point in box))
                ys_max.append(max(point[1] for point in box))

            bounds = {
                "x_min": min(xs_min),
                "y_min": min(ys_min),
                "x_max": max(xs_max),
                "y_max": max(ys_max)
            }

            center_x = (bounds["x_min"] + bounds["x_max"]) / 2
            center_y = (bounds["y_min"] + bounds["y_max"]) / 2

            category = Counter(
                fragment.get("category", "other") for fragment in kept
            ).most_common(1)[0][0]

            groups.append({
                "gid": len(groups) + 1,
                "item_ids": [fragment["id"] for fragment in kept],
                "text": text,
                "category": category,
                "x": round(center_x * 100 / image_width) if image_width else 0,
                "y": round(center_y * 100 / image_height) if image_height else 0,
                "bounds": bounds
            })

        return groups

    # ------------------------------------------------------------------
    # 3. Application des traductions aux fragments
    # ------------------------------------------------------------------
    def build_render_items(self, items, groups, translations):
        """translations : {gid: texte traduit}.

        Seuls les groupes traduits sont renvoyés : le reste (onomatopées,
        lignes que l'IA a oubliées) n'est ni masqué ni redessiné.
        """

        items_by_id = {item["id"]: item for item in items}

        render_items = []

        for group in groups:

            text = translations.get(group["gid"])

            if not text:
                continue

            fragments = sorted(
                (items_by_id[item_id] for item_id in group["item_ids"]),
                key=lambda item: item.get(
                    "reading_order",
                    item.get("id", 0)
                )
            )

            for position, fragment in enumerate(fragments):

                entry = dict(fragment)

                entry["linguistic_group_id"] = group["gid"]
                entry["group_translated_text"] = text
                entry["translated_text"] = text if position == 0 else ""
                entry["linguistic_bounds"] = dict(group["bounds"])
                entry["status"] = "translated"

                render_items.append(entry)

        return render_items

    # ------------------------------------------------------------------
    # 4. Effacement + insertion du texte
    # ------------------------------------------------------------------
    def render_page(self, image_path, render_items, output_path):
        """Écrit l'image finale dans output_path (extension .png)."""

        image_path = Path(image_path)
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Rien à remplacer : l'image est conservée telle quelle
        if not render_items:

            image = cv2.imread(str(image_path))

            if image is None:
                raise ValueError(
                    f"Impossible de charger l'image : {image_path}"
                )

            if not cv2.imwrite(str(output_path), image):
                raise RuntimeError(
                    f"Impossible d'enregistrer l'image : {output_path}"
                )

            return output_path

        original_bgr, mask = self.mask_generator.generate_mask(
            image_path,
            render_items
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

        cleaned_image = Image.fromarray(
            cv2.cvtColor(cleaned_bgr, cv2.COLOR_BGR2RGB)
        )

        original_image = Image.fromarray(
            cv2.cvtColor(original_bgr, cv2.COLOR_BGR2RGB)
        )

        self.text_renderer.render(
            cleaned_image,
            render_items,
            output_path,
            original_image_path=original_image
        )

        return output_path

    # ------------------------------------------------------------------
    # Image seule : même chaîne que pour un chapitre (1 page, 1 requête)
    # ------------------------------------------------------------------
    def process_image(
        self,
        image_path,
        context=None,
        source_language="English",
        target_language="German",
        output_dir="results"
    ):

        from core.chapter_job import ChapterJob

        job = ChapterJob(
            self,
            [image_path],
            output_dir,
            source_language,
            target_language,
            state_dir=None,
            context=context
        )

        result = job.run()

        if result["failed"]:
            raise RuntimeError(result["failed"][0])

        print(f"Image finale : {result['images'][0]}", flush=True)

        return result["images"][0]
