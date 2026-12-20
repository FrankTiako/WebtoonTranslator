"""Traduction d'un chapitre : OCR de toutes les pages, traduction par
lots (peu de requêtes IA), puis rendu page par page.

Phases :
  1. par page : OCR local, puis groupage linguistique (une petite requête
     par image, avec les positions, comme dans l'ancien pipeline) ;
     le tout est mis en cache ;
  2. traduction par lots de tous les groupes : l'IA ne reçoit que des
     identifiants et des textes, jamais de coordonnées ;
  3. rendu : chaque traduction est replacée grâce au registre local
     (boîtes de l'OCR), dès qu'une page est complète.

Le cache permet de reprendre après un arrêt ou une erreur sans refaire
ni l'OCR, ni les requêtes déjà réussies.
"""

import re
from pathlib import Path

from core.cancellation import TranslationCancelled
from core.chapter_cache import ChapterCache, file_signature
from translation.chapter_translator import ChapterTranslator, build_units


def _safe_name(name):

    cleaned = re.sub(r"[^\w\-. ]", "_", str(name)).strip(" .")

    return cleaned or "chapter"


def build_render_items(items, groups):
    """Applique les traductions aux items OCR (registre local).

    Retourne uniquement les items traduits, avec les champs attendus par
    MaskGenerator et TextRenderer : linguistic_group_id,
    group_translated_text, translated_text, linguistic_bounds.
    """

    by_id = {item["id"]: dict(item) for item in items}

    for group_number, group in enumerate(groups):

        members = [
            by_id[item_id]
            for item_id in group["ids"]
            if item_id in by_id
        ]

        if not members:
            continue

        members.sort(
            key=lambda item: item.get("reading_order", item["id"])
        )

        points = [point for item in members for point in item["box"]]

        bounds = {
            "x_min": min(point[0] for point in points),
            "y_min": min(point[1] for point in points),
            "x_max": max(point[0] for point in points),
            "y_max": max(point[1] for point in points)
        }

        for item in members:
            item["linguistic_group_id"] = group_number
            item["group_translated_text"] = group["text"]
            item["translated_text"] = ""
            item["status"] = "translated"
            item["linguistic_bounds"] = bounds

        # La traduction complète reste dans le premier fragment
        members[0]["translated_text"] = group["text"]

    return [
        by_id[item["id"]]
        for item in items
        if "group_translated_text" in by_id[item["id"]]
    ]


class ChapterPipeline:

    def __init__(self, pipeline, translator=None, linguistic_grouping=False):
        """
        pipeline            : TranslationPipeline (OCR, nettoyage, rendu).
        translator          : ChapterTranslator (créé par défaut).
        linguistic_grouping : False -> groupes spatiaux de l'OCR seulement
                                       (group_id du TextProcessor, aucune
                                       requête IA) ;
                              True  -> groupage par l'IA page par page
                                       (1 petite requête / image).
        """

        self.pipeline = pipeline
        self.linguistic_grouping = linguistic_grouping

        self.translator = translator or ChapterTranslator(
            cancel_check=pipeline._check_cancel
        )

    def _group_page(self, items):
        """Groupes d'ids d'une page (liste de listes d'identifiants)."""

        if not items:
            return []

        if self.linguistic_grouping:

            groups = self.pipeline.translator.group_linguistically(items)

            self.grouping_requests += 1

            return [list(group) for group in groups]

        # Sans IA : un groupe par bulle détectée par l'OCR
        spatial = {}

        for item in sorted(
            items,
            key=lambda item: item.get("reading_order", item["id"])
        ):

            key = item.get("group_id")

            if key is None:
                key = f"single_{item['id']}"

            spatial.setdefault(key, []).append(item["id"])

        return list(spatial.values())

    def process_chapter(
        self,
        image_paths,
        source_language,
        target_language,
        output_dir,
        cache_dir=None,
        chapter_key=None,
        progress_callback=None,
        status_callback=None
    ):
        """Traduit une liste d'images (un chapitre ou un document).

        progress_callback(faites, total, réussies, dernière_image)
        status_callback(texte)

        Retourne un dictionnaire :
          results       : {chemin image source: chemin image traduite}
          failed        : {chemin image source: message d'erreur}
          last_result   : dernière image traduite
          requests      : requêtes IA au total (groupage + traduction)
          untranslated  : nombre de textes que l'IA n'a pas su traduire
        """

        image_paths = [Path(path) for path in image_paths]

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        cache_dir = Path(cache_dir) if cache_dir else output_dir / "_cache"

        cache = ChapterCache(
            cache_dir / f"{_safe_name(chapter_key or 'chapter')}.json",
            source_language,
            target_language
        )

        translator = self.translator
        translator.reset_stats()
        self.grouping_requests = 0

        total = len(image_paths)

        results = {}
        failed = {}
        state = {"done": 0, "last": ""}

        def notify(text):

            if status_callback:
                status_callback(text)

        def advance():

            state["done"] += 1

            if progress_callback:
                progress_callback(
                    state["done"],
                    total,
                    len(results),
                    state["last"]
                )

        # --------------------------------------------------------------
        # Phase 1 : OCR (avec cache)
        # --------------------------------------------------------------

        pages = []
        used_keys = set()

        for index, path in enumerate(image_paths, start=1):

            self.pipeline._check_cancel()

            notify(f"Analyse des pages (OCR) : {index}/{total}")

            key = path.name

            if key in used_keys:
                key = f"{index:04d}_{path.name}"

            used_keys.add(key)

            try:

                signature = file_signature(path)
                entry = cache.get_page(key, signature)

                if entry is None:

                    items, width, height = self.pipeline.analyze_image(path)

                    entry = cache.set_page(
                        key, signature, width, height, items
                    )

                    cache.save()

            except TranslationCancelled:
                cache.save()
                raise

            except Exception as error:

                failed[str(path)] = str(error)
                print(f"ERREUR OCR sur {path} : {error}", flush=True)

                advance()
                continue

            # Groupage linguistique de la page (avec les positions)
            if entry["units"] is None:

                notify(f"Analyse linguistique : {index}/{total}")

                try:

                    entry["units"] = self._group_page(entry["items"])

                except TranslationCancelled:
                    cache.save()
                    raise

                except Exception as error:

                    cache.save()

                    raise RuntimeError(
                        f"{error}\n\nLa progression est sauvegardée : "
                        "relance la traduction pour reprendre là où elle "
                        "s'est arrêtée."
                    ) from error

                cache.save()

            pages.append({
                "key": key,
                "number": index,
                "path": path,
                "items": entry["items"],
                "units": build_units(entry["items"], entry["units"]),
                "groups": entry["groups"]
            })

        cache.prune(used_keys)
        cache.save()

        # --------------------------------------------------------------
        # Phase 3 (appelée après chaque lot) : rendu des pages complètes
        # --------------------------------------------------------------

        rendered = set()

        def flush_ready_pages():

            for page in pages:

                if page["key"] in rendered:
                    continue

                if not translator.is_page_complete(page):
                    continue

                self.pipeline._check_cancel()

                notify(f"Rendu : page {page['number']}/{total}")

                path = page["path"]

                try:

                    render_items = build_render_items(
                        page["items"],
                        page["groups"]
                    )

                    result = self.pipeline.render_page(
                        path,
                        render_items,
                        output_dir
                    )

                    results[str(path)] = str(result)
                    state["last"] = str(result)

                except TranslationCancelled:
                    raise

                except Exception as error:

                    failed[str(path)] = str(error)
                    print(f"ERREUR de rendu sur {path} : {error}", flush=True)

                rendered.add(page["key"])

                advance()

        # --------------------------------------------------------------
        # Phase 2 : traduction par lots
        # --------------------------------------------------------------

        flush_ready_pages()

        batches = translator.build_batches(
            translator.pending_entries(pages)
        )

        for number, batch in enumerate(batches, start=1):

            first = batch[0]["page"]["number"]
            last = batch[-1]["page"]["number"]

            notify(
                f"Traduction : lot {number}/{len(batches)} "
                f"(pages {first} à {last})"
            )

            try:

                translator.translate_batch(
                    batch,
                    pages,
                    source_language,
                    target_language
                )

            except TranslationCancelled:

                cache.save()
                raise

            except Exception as error:

                cache.save()
                flush_ready_pages()

                raise RuntimeError(
                    f"{error}\n\nLa progression est sauvegardée : relance "
                    "la traduction pour reprendre là où elle s'est arrêtée."
                ) from error

            cache.save()

            flush_ready_pages()

        # Tout est terminé : le cache n'est plus utile, sauf s'il reste
        # des textes ou des pages en échec à retenter au prochain essai.
        if not translator.failed and not failed:
            cache.delete()

        requests = self.grouping_requests + translator.request_count

        print(
            f"Chapitre terminé : {requests} requête(s) IA pour {total} "
            f"page(s) ({self.grouping_requests} de groupage, "
            f"{translator.request_count} de traduction).",
            flush=True
        )

        return {
            "results": results,
            "failed": failed,
            "last_result": state["last"],
            "requests": requests,
            "grouping_requests": self.grouping_requests,
            "translation_requests": translator.request_count,
            "untranslated": len(translator.failed)
        }
