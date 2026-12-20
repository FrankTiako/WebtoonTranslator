"""Traduction d'un chapitre entier en une seule requête IA.

Principe
--------
- Le regroupement des fragments OCR en bulles est fait EN LOCAL, page par
  page (core/pipeline.py : build_groups), sans IA.
- Ce module reçoit la liste de tous les groupes du chapitre, les envoie à
  l'IA dans UNE requête, puis renvoie la traduction de chaque groupe.
- Si le chapitre dépasse le budget de jetons, il est découpé en lots de
  pages entières (jamais au milieu d'une page). Chaque lot est enregistré
  sur disque dès qu'il est traduit : en cas d'arrêt, la reprise ne paie
  pas deux fois les lots déjà faits.
- Un cache local (translation_cache.py) évite de redemander à l'IA un texte
  déjà traduit (même texte, mêmes langues, même contexte, même fournisseur).
- Les onomatopées et idéophones ne sont jamais traduits : l'IA les signale
  (« sfx ») et ils restent tels quels dans l'image.

Format d'un groupe en entrée (dictionnaire) :
    {"uid": "001.png#3", "page": 1, "text": "...", "category": "dialogue",
     "x": 42, "y": 17}          # x, y : centre du groupe en % de la page

Résultat : {uid: {"text": "traduction" | None, "sfx": bool,
                  "missing": bool (facultatif)}}
"""

import hashlib
import json
import os
from collections import OrderedDict
from pathlib import Path

from core.errors import TranslationCancelled
from translation.ai_manager import get_ai_manager
from translation.translation_cache import provider_fingerprint


class ChapterTranslator:

    # Limite haute du budget d'un lot (en jetons estimés). Le budget réel
    # est réduit si un fournisseur a un max_tokens de sortie plus petit
    # (voir effective_budget).
    DEFAULT_MAX_TOKENS = 20000

    def __init__(
        self,
        ai_manager=None,
        max_tokens=DEFAULT_MAX_TOKENS,
        cancel_check=None,
        cache=None
    ):

        self.ai_manager = ai_manager or get_ai_manager()
        self.max_tokens = max_tokens
        self.cancel_check = cancel_check

        # TranslationCache (facultatif) : traductions déjà obtenues
        self.cache = cache

    # ------------------------------------------------------------------
    # Outils
    # ------------------------------------------------------------------
    def _check_cancel(self):

        if self.cancel_check and self.cancel_check():
            raise TranslationCancelled(
                "Traduction arrêtée par l'utilisateur."
            )

    @staticmethod
    def estimate_tokens(text):
        """Estimation grossière : ~3,5 caractères latins par jeton,
        ~1,2 jeton par caractère CJK / hangul / kana."""

        latin = sum(1 for char in text if ord(char) < 0x250)
        other = len(text) - latin

        return int(latin / 3.5 + other * 1.2) + 1

    def effective_budget(self):
        """Budget d'un lot en jetons.

        La réponse de l'IA contient à peu près autant de jetons que le
        texte envoyé. Si le plus petit max_tokens (sortie) parmi les
        fournisseurs est de 4096 (valeur par défaut), un lot de plus de
        ~2800 jetons risquerait d'être coupé en plein JSON. On s'adapte
        donc au fournisseur le plus limité.
        """

        limits = []

        for provider in getattr(self.ai_manager, "providers", []):

            try:
                limits.append(int(provider.get("max_tokens", 4096)))
            except (TypeError, ValueError, AttributeError):
                limits.append(4096)

        if not limits:
            return self.max_tokens

        return max(500, min(self.max_tokens, int(min(limits) * 0.7)))

    # ------------------------------------------------------------------
    # Découpage en lots (pages entières)
    # ------------------------------------------------------------------
    def split_batches(self, groups, budget=None):

        budget = budget or self.effective_budget()

        pages = OrderedDict()

        for group in groups:
            pages.setdefault(group["page"], []).append(group)

        batches = []
        current = []
        current_cost = 0

        for page_groups in pages.values():

            cost = sum(
                self.estimate_tokens(group["text"]) + 14
                for group in page_groups
            )

            if current and current_cost + cost > budget:
                batches.append(current)
                current = []
                current_cost = 0

            current.extend(page_groups)
            current_cost += cost

        if current:
            batches.append(current)

        return batches

    # ------------------------------------------------------------------
    # Prompt
    # ------------------------------------------------------------------
    def _build_prompt(
        self,
        rows,
        context,
        source_language,
        target_language,
        previous_lines
    ):

        data = json.dumps(
            rows,
            ensure_ascii=False,
            separators=(",", ":")
        )

        context_block = f"\nStory context: {context}\n" if context else ""

        previous_block = ""

        if previous_lines:
            previous_block = (
                "\nLines already translated just before this batch (for "
                "continuity of tone and names only; do NOT output them):\n"
                + json.dumps(previous_lines, ensure_ascii=False)
                + "\n"
            )

        return f"""You are a professional webtoon/manga translator.

Below are the text units of a chapter, in reading order, as rows:
[id, page, x%, y%, category_hint, text]
Each row is ONE speech bubble, narration box or caption, already grouped
by a program. (x%, y%) is its centre on the page; category_hint comes from
simple heuristics, "other" means unknown.
{context_block}{previous_block}
Translate every row from {source_language} to {target_language}.

RULES
- Translate each row independently, but keep the dialogue flow, the tone
  and the spelling of character names consistent across rows and pages.
- Natural, fluent, idiomatic {target_language}; never word for word.
- Match the register and the emotion of the speaker; keep the punctuation.
- The OCR may contain mistakes: fix the obvious ones, keep proper names.
- Do not add or remove information. Keep each translation short enough to
  fit in a bubble.
- SOUND EFFECTS: if a row is a sound effect, an onomatopoeia or an
  ideophone (including stylised text that is part of the artwork), do NOT
  translate it: answer {{"id":N,"sfx":true}} for that row.
- Every id must appear exactly once in the answer; never invent an id.
- Answer with JSON only, no comment, no Markdown.

ROWS:
{data}

ANSWER FORMAT:
{{"translations":[{{"id":1,"text":"translation"}},{{"id":2,"sfx":true}}]}}"""

    # ------------------------------------------------------------------
    # Un appel IA pour une liste de lignes
    # ------------------------------------------------------------------
    def _request(
        self,
        rows,
        context,
        source_language,
        target_language,
        previous_lines
    ):
        """Retourne ({id: résultat}, [identifiants manquants])."""

        prompt = self._build_prompt(
            rows,
            context,
            source_language,
            target_language,
            previous_lines
        )

        expected = {row[0] for row in rows}
        last_error = None

        for attempt in range(2):

            self._check_cancel()

            response_text = self.ai_manager.generate(
                prompt,
                temperature=0.2,
                json_mode=True,
                cancel_check=self.cancel_check
            )

            try:

                payload = json.loads(response_text)
                entries = payload["translations"]

                if not isinstance(entries, list):
                    raise ValueError("Format de traductions invalide.")

                parsed = {}

                for entry in entries:

                    row_id = entry["id"]

                    if isinstance(row_id, str) and row_id.strip().isdigit():
                        row_id = int(row_id.strip())

                    if row_id not in expected or row_id in parsed:
                        continue

                    if entry.get("sfx") is True:
                        parsed[row_id] = {"text": None, "sfx": True}
                        continue

                    text = entry.get("text")

                    if isinstance(text, str) and text.strip():
                        parsed[row_id] = {
                            "text": text.strip(),
                            "sfx": False
                        }

                if not parsed:
                    raise ValueError("Aucune traduction exploitable.")

                return parsed, sorted(expected - set(parsed))

            except (ValueError, KeyError, TypeError, AttributeError) as error:

                last_error = error

                print(
                    f"Réponse du chapitre invalide (essai {attempt + 1}/2) : "
                    f"{error}",
                    flush=True
                )

        raise ValueError(
            f"Réponse de traduction du chapitre invalide : {last_error}"
        )

    # ------------------------------------------------------------------
    # Un lot
    # ------------------------------------------------------------------
    def _translate_batch(
        self,
        batch,
        context,
        source_language,
        target_language,
        previous_lines
    ):

        rows = []
        uid_by_id = {}

        for number, group in enumerate(batch, start=1):

            uid_by_id[number] = group["uid"]

            rows.append([
                number,
                group["page"],
                group.get("x", 0),
                group.get("y", 0),
                group.get("category", "other"),
                group["text"]
            ])

        parsed, missing = self._request(
            rows,
            context,
            source_language,
            target_language,
            previous_lines
        )

        # Lignes oubliées : un seul rattrapage, limité à elles
        if missing:

            print(
                f"{len(missing)} ligne(s) oubliée(s), requête de "
                "rattrapage...",
                flush=True
            )

            retry_rows = [row for row in rows if row[0] in set(missing)]

            try:
                extra, missing = self._request(
                    retry_rows,
                    context,
                    source_language,
                    target_language,
                    previous_lines
                )
                parsed.update(extra)

            except TranslationCancelled:
                raise

            except (ValueError, RuntimeError) as error:
                print(f"Rattrapage impossible : {error}", flush=True)

        results = {}

        for number, uid in uid_by_id.items():

            if number in parsed:
                results[uid] = parsed[number]
            else:
                # Texte original conservé dans l'image (rien n'est perdu)
                results[uid] = {
                    "text": None,
                    "sfx": False,
                    "missing": True
                }

        return results

    # ------------------------------------------------------------------
    # Points de reprise (un fichier JSON par lot)
    # ------------------------------------------------------------------
    @staticmethod
    def _signature(batch, source_language, target_language, context):

        raw = json.dumps(
            [
                [group["uid"], group["text"]]
                for group in batch
            ] + [source_language, target_language, context or ""],
            ensure_ascii=False
        )

        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _batch_file(checkpoint_dir, index):

        return Path(checkpoint_dir) / f"batch_{index:03d}.json"

    def _load_batch(self, checkpoint_dir, index, signature):

        if not checkpoint_dir:
            return None

        path = self._batch_file(checkpoint_dir, index)

        if not path.exists():
            return None

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

        if data.get("signature") != signature:
            return None

        return data.get("results")

    def _save_batch(self, checkpoint_dir, index, signature, results):

        if not checkpoint_dir:
            return

        path = self._batch_file(checkpoint_dir, index)
        path.parent.mkdir(parents=True, exist_ok=True)

        temporary = path.with_suffix(".tmp")

        temporary.write_text(
            json.dumps(
                {"signature": signature, "results": results},
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        os.replace(temporary, path)

    # ------------------------------------------------------------------
    # Point d'entrée
    # ------------------------------------------------------------------
    def translate(
        self,
        groups,
        context=None,
        source_language="English",
        target_language="French",
        checkpoint_dir=None,
        progress_callback=None
    ):
        """Traduit tous les groupes du chapitre.

        progress_callback(lots_terminés, total_lots) est appelé avant
        chaque lot et à la fin.
        """

        if not groups:
            return {}

        results = {}
        cache_keys = {}

        # Textes déjà traduits : retrouvés localement, jamais redemandés
        if self.cache is not None and self.cache.enabled:

            provider = provider_fingerprint(self.ai_manager)
            pending = []

            for group in groups:

                key = self.cache.make_key(
                    group["text"],
                    group.get("category"),
                    source_language,
                    target_language,
                    context,
                    provider
                )

                cache_keys[group["uid"]] = key

                cached = self.cache.get(key)

                if cached is not None:
                    results[group["uid"]] = cached
                else:
                    pending.append(group)

            if len(pending) != len(groups):
                print(
                    f"Cache de traduction : {len(groups) - len(pending)} "
                    f"groupe(s) retrouvé(s) sur {len(groups)}.",
                    flush=True
                )

            groups = pending

        batches = self.split_batches(groups) if groups else []

        print(
            f"Traduction du chapitre : {len(groups)} groupe(s) à envoyer, "
            f"{len(batches)} requête(s) (budget "
            f"{self.effective_budget()} jetons).",
            flush=True
        )

        previous_lines = []

        for index, batch in enumerate(batches, start=1):

            self._check_cancel()

            if progress_callback:
                progress_callback(index - 1, len(batches))

            signature = self._signature(
                batch,
                source_language,
                target_language,
                context
            )

            batch_results = self._load_batch(
                checkpoint_dir,
                index,
                signature
            )

            if batch_results is not None:
                print(
                    f"Lot {index}/{len(batches)} repris depuis le disque.",
                    flush=True
                )

            else:
                batch_results = self._translate_batch(
                    batch,
                    context,
                    source_language,
                    target_language,
                    previous_lines
                )

                self._save_batch(
                    checkpoint_dir,
                    index,
                    signature,
                    batch_results
                )

            results.update(batch_results)

            if self.cache is not None and self.cache.enabled:

                for group in batch:

                    key = cache_keys.get(group["uid"])

                    if key is not None:
                        self.cache.put(key, batch_results.get(group["uid"]))

                # Enregistré lot par lot : une panne ne fait rien perdre
                self.cache.save()

            for group in batch:

                text = batch_results.get(group["uid"], {}).get("text")

                if text:
                    previous_lines.append(text)

            previous_lines = previous_lines[-10:]

        if progress_callback:
            progress_callback(len(batches), len(batches))

        return results
