"""Traduction d'un chapitre (liste d'images) avec reprise possible.

Les trois phases :

    1. OCR + analyse locale de chaque page            (sauvegardé page par page)
    2. Traduction de TOUT le chapitre en une requête   (sauvegardée lot par lot)
       (plusieurs requêtes seulement si le budget de jetons est dépassé)
    3. Effacement du texte d'origine + insertion       (page par page, atomique)

Si le travail s'arrête (bouton Stop, panne réseau, plantage, coupure de
courant), le dossier `state_dir` est conservé. Relancer la MÊME traduction
(mêmes images, mêmes langues) reprend exactement où elle s'est arrêtée :
aucune page n'est relue par l'OCR, aucun lot n'est repayé à l'IA, aucune
page déjà rendue n'est redessinée.

Si les images ou les langues changent, l'ancien état est ignoré et effacé.
Quand le chapitre est terminé, l'état est supprimé.
"""

import json
import os
import shutil
from pathlib import Path

from core import edit_project
from core.app_logging import log
from core.errors import TranslationCancelled
from core.image_io import output_suffix

STATE_VERSION = 1


def _json_default(value):
    """Convertit les types numpy rencontrés dans les résultats OCR."""

    if hasattr(value, "item"):
        return value.item()

    if hasattr(value, "tolist"):
        return value.tolist()

    raise TypeError(f"Type non sérialisable : {type(value)}")


def _write_json(path, data):
    """Écriture atomique : le fichier est complet ou absent."""

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary = path.with_name(path.name + ".tmp")

    temporary.write_text(
        json.dumps(data, ensure_ascii=False, default=_json_default),
        encoding="utf-8"
    )

    os.replace(temporary, path)


def _read_json(path):

    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class ChapterJob:

    def __init__(
        self,
        pipeline,
        image_paths,
        output_dir,
        source_language,
        target_language,
        state_dir=None,
        context=None,
        progress_callback=None,
        image_format="png",
        edit_dir=None,
        keep_originals=False
    ):
        """
        image_format      : "png", "jpg" ou "webp".
        edit_dir          : dossier des données de correction des bulles
                            (None = pas de correction possible ensuite).
        keep_originals    : copier les pages d'origine dans edit_dir (quand
                            elles sont temporaires : PDF / CBZ).
        state_dir         : dossier de l'état de reprise (None = pas de
                            reprise, tout reste en mémoire).
        progress_callback : fonction appelée avec
                            (unités_faites, unités_totales, phase,
                             courant, total, dernière_image)
                            phase = "load_ocr", "ocr", "translate" ou
                            "render".
        """

        self.pipeline = pipeline
        self.image_paths = [Path(path) for path in image_paths]
        self.output_dir = Path(output_dir)
        self.source_language = source_language
        self.target_language = target_language
        self.state_dir = Path(state_dir) if state_dir else None
        self.context = context
        self.progress_callback = progress_callback
        self.image_format = image_format
        self.edit_dir = Path(edit_dir) if edit_dir else None
        self.keep_originals = keep_originals

        self.rendered = {}

    # ------------------------------------------------------------------
    # Outils
    # ------------------------------------------------------------------
    def _progress(self, done, total, phase, current=0, count=0, last=""):

        if self.progress_callback:
            self.progress_callback(done, total, phase, current, count, last)

    def _check_cancel(self):

        self.pipeline._check_cancel()

    # ------------------------------------------------------------------
    # État de reprise
    # ------------------------------------------------------------------
    def _signature(self):

        pages = []

        for path in self.image_paths:

            try:
                size = path.stat().st_size
            except OSError:
                size = -1

            pages.append([path.name, size])

        return {
            "version": STATE_VERSION,
            "source": self.source_language,
            "target": self.target_language,
            "context": self.context or "",
            "pages": pages
        }

    def _save_state(self):

        if not self.state_dir:
            return

        _write_json(
            self.state_dir / "state.json",
            {
                "signature": self._state_signature,
                "rendered": self.rendered
            }
        )

    def _prepare_state(self):
        """Retourne True si un état compatible existe (reprise)."""

        self._state_signature = self._signature()
        self.rendered = {}

        if not self.state_dir:
            return False

        data = _read_json(self.state_dir / "state.json")

        if data and data.get("signature") == self._state_signature:

            self.rendered = dict(data.get("rendered", {}))

            done = len(self.rendered)

            print(
                f"Reprise d'un travail interrompu : {done} page(s) déjà "
                "rendue(s).",
                flush=True
            )

            return True

        # Aucun état, ou état d'un autre travail : on repart de zéro
        shutil.rmtree(self.state_dir, ignore_errors=True)
        self.state_dir.mkdir(parents=True, exist_ok=True)

        self._save_state()

        return False

    def _clear_state(self):

        if self.state_dir:
            shutil.rmtree(self.state_dir, ignore_errors=True)

    def _remove_original_copy(self, source, final_path):
        """Supprime la copie de l'original laissée par une tentative
        précédente en échec (ex. 001.jpg à côté de 001.png), sans jamais
        toucher à l'image source elle-même."""

        copy = self.output_dir / source.name

        try:
            if (
                copy.exists()
                and copy.resolve() != final_path.resolve()
                and copy.resolve() != source.resolve()
            ):
                copy.unlink()
        except OSError:
            pass

    def _ocr_file(self, name):

        return self.state_dir / "ocr" / f"{name}.json"

    # ------------------------------------------------------------------
    # Exécution
    # ------------------------------------------------------------------
    def run(self):
        """Retourne {"images": [chemins dans l'ordre], "failed": [str],
        "failed_pages": [chemins des images sources en échec],
        "last_result": str, "skipped_groups": int}.

        "failed_pages" permet de relancer uniquement ces pages (il suffit
        de créer un nouveau ChapterJob avec cette liste, même dossier de
        sortie)."""

        pipeline = self.pipeline

        count = len(self.image_paths)

        if count == 0:
            raise ValueError("Aucune image à traduire.")

        self.output_dir.mkdir(parents=True, exist_ok=True)

        self._prepare_state()

        total_units = 2 * count + 1
        done_units = 0

        failed = []
        failed_pages = {}
        pages = []

        # ------------------------------------------------------------
        # 1. OCR + analyse locale
        # ------------------------------------------------------------
        for index, path in enumerate(self.image_paths, start=1):

            self._check_cancel()

            page = {
                "index": index,
                "path": path,
                "error": None,
                "width": 0,
                "height": 0,
                "items": [],
                "groups": []
            }

            pages.append(page)

            cached = (
                _read_json(self._ocr_file(path.name))
                if self.state_dir else None
            )

            try:

                if cached is not None:
                    analysis = cached

                else:

                    if not pipeline.has_detector(self.source_language):
                        self._progress(
                            done_units,
                            total_units,
                            "load_ocr",
                            0,
                            0
                        )

                    analysis = pipeline.analyze_page(
                        path,
                        self.source_language
                    )

                    if self.state_dir:
                        _write_json(self._ocr_file(path.name), analysis)

                page["width"] = analysis["width"]
                page["height"] = analysis["height"]
                page["items"] = analysis["items"]

                page["groups"] = pipeline.build_groups(
                    page["items"],
                    page["width"],
                    page["height"]
                )

            except Exception as error:

                if isinstance(error, TranslationCancelled):
                    raise

                page["error"] = str(error)
                failed.append(f"- {path.name} : {error}")
                failed_pages[path.name] = path

                print(f"ERREUR OCR sur {path} : {error}", flush=True)
                log.error("OCR en échec sur %s", path, exc_info=True)

            done_units += 1

            self._progress(done_units, total_units, "ocr", index, count)

        # ------------------------------------------------------------
        # 2. Traduction du chapitre entier
        # ------------------------------------------------------------
        self._check_cancel()

        groups_for_ai = []

        for page in pages:

            for group in page["groups"]:

                groups_for_ai.append({
                    "uid": f"{page['path'].name}#{group['gid']}",
                    "page": page["index"],
                    "text": group["text"],
                    "category": group["category"],
                    "x": group["x"],
                    "y": group["y"]
                })

        def on_batch(finished, total):

            self._progress(
                count + (finished / total if total else 1),
                total_units,
                "translate",
                finished,
                total
            )

        results = pipeline.translator.translate(
            groups_for_ai,
            context=self.context,
            source_language=self.source_language,
            target_language=self.target_language,
            checkpoint_dir=(
                self.state_dir / "translations" if self.state_dir else None
            ),
            progress_callback=on_batch
        )

        done_units = count + 1

        # ------------------------------------------------------------
        # 3. Rendu page par page
        # ------------------------------------------------------------
        images = []
        last_result = ""
        skipped_groups = 0

        for page in pages:

            self._check_cancel()

            path = page["path"]
            suffix = output_suffix(
                self.image_format, page["width"], page["height"]
            )
            final_path = self.output_dir / f"{path.stem}{suffix}"

            try:

                if page["error"] is not None:
                    raise RuntimeError(page["error"])

                already_done = (
                    self.rendered.get(path.name) == final_path.name
                    and final_path.exists()
                )

                if not already_done:

                    if final_path.resolve() == path.resolve():
                        raise ValueError(
                            "La destination écraserait l'image d'origine : "
                            "choisissez un autre dossier."
                        )

                    translations = {}

                    for group in page["groups"]:

                        uid = f"{path.name}#{group['gid']}"
                        result = results.get(uid)

                        if result and result.get("text") and not result.get("sfx"):
                            translations[group["gid"]] = result["text"]

                        elif result and result.get("missing"):
                            skipped_groups += 1

                    render_items = pipeline.build_render_items(
                        page["items"],
                        page["groups"],
                        translations
                    )

                    temporary = self.output_dir / f"{path.stem}.tmp{suffix}"

                    try:
                        pipeline.render_page(path, render_items, temporary)
                        os.replace(temporary, final_path)

                    finally:
                        if temporary.exists():
                            temporary.unlink()

                    self._remove_original_copy(path, final_path)

                    if self.edit_dir:
                        edit_project.save_page(
                            self.edit_dir,
                            path,
                            final_path,
                            page["items"],
                            page["groups"],
                            translations,
                            copy_original=self.keep_originals
                        )

                    self.rendered[path.name] = final_path.name
                    self._save_state()

                images.append(final_path)
                last_result = str(final_path)

            except Exception as error:

                if isinstance(error, TranslationCancelled):
                    raise

                # La page d'origine est conservée : le résultat reste complet
                kept = self.output_dir / path.name

                try:
                    if kept.resolve() != path.resolve():
                        shutil.copy2(path, kept)
                except OSError:
                    pass

                images.append(kept)

                if not any(line.startswith(f"- {path.name} :") for line in failed):
                    failed.append(f"- {path.name} : {error}")

                failed_pages[path.name] = path

                print(f"ERREUR sur {path} : {error}", flush=True)
                log.error("Page en échec : %s", path, exc_info=True)

            done_units += 1

            self._progress(
                done_units,
                total_units,
                "render",
                page["index"],
                count,
                last_result
            )

        if skipped_groups:
            print(
                f"{skipped_groups} texte(s) non traduit(s) par l'IA : "
                "conservé(s) dans leur langue d'origine.",
                flush=True
            )

        self._clear_state()

        return {
            "images": images,
            "failed": failed,
            "failed_pages": list(failed_pages.values()),
            "last_result": last_result,
            "skipped_groups": skipped_groups
        }
