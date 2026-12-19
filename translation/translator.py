
import os
import json

from dotenv import load_dotenv
from google import genai
from google.genai import types

import time
from google.genai.errors import ServerError

from collections import Counter
from translation.ai_manager import AIManager


class GeminiTranslator:

    def __init__(self, model="gemini-3.1-flash-lite"):

        load_dotenv()

        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError(
                "Clé GEMINI_API_KEY introuvable dans le fichier .env"
            )

        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.ai_manager = AIManager()

        print("Gemini Translator initialisé.")

    
    def translate_text(
        self,
        text,
        context=None,
        category="dialogue",
        source_language="English",
        target_language="German"
    ):

        if not text or not text.strip():
            return ""

        if category == "sound_effect":

            category_instruction = """
            Le texte est un effet sonore provenant d'un Webtoon.
            Adapte-le dans la langue cible avec une expression courte,
            naturelle et expressive.
            Conserve son caractère visuel et sonore.
            """

        elif category == "other":

            category_instruction = """
            Le texte est une inscription, un titre ou un élément
            narratif. Traduis-le naturellement et de manière concise.
            """

        else:

            category_instruction = """
            Le texte est un dialogue prononcé par un personnage.
            Utilise un langage naturel et idiomatique.
            Respecte les émotions et le ton du personnage.
            """

        context_instruction = ""

        if context:
            context_instruction = f"""
            Contexte de la scène :
            {context}
            """

        prompt = f"""
        Tu es un traducteur professionnel spécialisé
        dans les Webtoons et les bandes dessinées.

        Traduis le texte suivant de {source_language} vers {target_language}.

        {category_instruction}

        Règles :
        - Préserve le sens du texte original.
        - Conserve les noms propres.
        - Privilégie des formulations concises.
        - Ne donne aucune explication.
        - Retourne uniquement la traduction dans la langue cible.
        - Ne mélange pas plusieurs langues.

        {context_instruction}

        Texte original :
        <texte>
        {text}
        </texte>
        """

        return self.ai_manager.generate(
            prompt,
            temperature=0.2
        )


    def translate_group(
        self,
        items,
        context=None,
        source_language="English",
        target_language="German"
    ):

        if not items:
            return ""

        # Remettre les fragments dans l'ordre de lecture
        ordered_items = sorted(
            items,
            key=lambda item: item.get("reading_order", item.get("id", 0))
        )

        # Reconstruire le texte complet
        original_text = " ".join(
            item["original_text"].strip()
            for item in ordered_items
            if item.get("original_text")
        )

        if not original_text:
            return ""

        # Compter les catégories présentes
        categories = [
            item.get("category", "dialogue")
            for item in ordered_items
        ]

        category_counts = Counter(categories)

        # Déterminer la catégorie dominante
        max_count = max(category_counts.values())

        dominant_category = next(
            category
            for category in categories
            if category_counts[category] == max_count
        )

        print(
            f"Catégorie dominante du groupe : {dominant_category}"
        )

        # Traduire avec la catégorie dominante
        return self.translate_text(
            original_text,
            context=context,
            category=dominant_category,
            source_language=source_language,
            target_language=target_language
        )


    def classify_text(self, text, context=None):

        if not text or not text.strip():
            return "other"

        categories = {
            "dialogue",
            "thought",
            "sound_effect",
            "narration",
            "title",
            "document",
            "other"
        }

        context_instruction = ""

        if context:
            context_instruction = f"""
            Contexte de la scène :
            {context}
            """

        prompt = f"""
        Tu es un expert en analyse de Webtoons et de mangas.

        Ta tâche est de déterminer la fonction du texte
        suivant dans une bande dessinée.

        Voici les catégories possibles :

        - dialogue : paroles prononcées par un personnage.
        - thought : pensées intérieures d'un personnage.
        - sound_effect : bruit ou effet sonore.
        - narration : texte racontant ou décrivant les événements.
        - title : titre d'un chapitre, d'une scène ou d'une œuvre.
        - document : texte provenant d'un document visible
          dans l'histoire, comme une lettre ou un certificat.
        - other : texte dont la fonction ne correspond pas
          clairement aux catégories précédentes.

        Règles :
        - Analyse le sens et la fonction du texte.
        - Utilise le contexte s'il est disponible.
        - Ne confonds pas narration et dialogue.
        - Ne suppose pas qu'un texte est un document
          simplement parce qu'il mentionne une lettre.
        - En cas d'incertitude, choisis other.
        - Retourne uniquement le nom d'une catégorie.
        - N'ajoute aucune explication.

        {context_instruction}

        Texte à analyser :
        {text}
        """

        response_text = self.ai_manager.generate(
            prompt,
            temperature=0.0
        )

        category = response_text.strip().lower()
        category = category.strip("`'\" .\n")

        if category not in categories:
            raise ValueError(
                f"Catégorie retournée par Gemini invalide : "
                f"{response_text}"
            )

        return category



    
    def group_linguistically(self, items):

        if not items:
            return []

        # Préparer les fragments dans l'ordre de lecture
        ordered_items = sorted(
            items,
            key=lambda item: item.get(
                "reading_order",
                item.get("id", 0)
            )
        )

        # Calculer la catégorie dominante de chaque groupe spatial
        spatial_categories = {}

        for index, item in enumerate(ordered_items):

            group_id = item.get("group_id")

            group_key = (
                ("group", group_id)
                if group_id is not None
                else ("single", index)
            )

            spatial_categories.setdefault(group_key, []).append(
                item.get("category", "other")
            )

        dominant_categories = {}

        for group_key, categories in spatial_categories.items():

            counts = Counter(categories)
            max_count = max(counts.values())

            dominant_categories[group_key] = next(
                category
                for category in categories
                if counts[category] == max_count
            )

        # Construire les données envoyées à Gemini
        fragments = []

        for index, item in enumerate(ordered_items):

            group_id = item.get("group_id")

            group_key = (
                ("group", group_id)
                if group_id is not None
                else ("single", index)
            )

            fragments.append({
                "id": item["id"],
                "text": item.get("original_text", ""),
                "reading_order": item.get("reading_order", index),
                "spatial_group_id": group_id,
                "dominant_category": dominant_categories[group_key],
                "position": item.get("geometry", {})
            })

        prompt = f"""
        Tu es un expert en analyse linguistique de Webtoons.

        Ta mission est de regrouper les fragments OCR qui
        appartiennent à une même unité linguistique.

        Tu dois analyser GLOBALement tous les fragments
        de l'image, et non uniquement les fragments proches.

        RÈGLES :

        1. Respecte l'ordre de lecture.

        2. Regroupe les fragments uniquement lorsqu'ils
           forment clairement une même phrase ou expression.

        3. Les fragments peuvent appartenir à des groupes
           spatiaux différents.

        4. Pour regrouper des espaces différents, privilégie
           les groupes ayant la même catégorie dominante.

        5. Ne fusionne jamais deux dialogues indépendants.

        6. Ne fusionne pas des narrations indépendantes.

        7. Ne regroupe pas des catégories dominantes
           différentes.

        8. En cas de doute, conserve les fragments séparés.

        9. Chaque identifiant doit apparaître exactement
           une fois dans le résultat.

        10. Ne modifie et n'invente aucun identifiant.

        DONNÉES OCR :

        {json.dumps(fragments, ensure_ascii=False)}

        FORMAT DE RÉPONSE OBLIGATOIRE :

        {{
            "groups": [
                [1, 2, 3],
                [4, 5],
                [6]
            ]
        }}

        Retourne uniquement un JSON valide.
        """

        response_text = self.ai_manager.generate(
            prompt,
            temperature=0.0,
            json_mode=True
        )

        # Valider la réponse de Gemini
        try:

            if not response_text:
                raise ValueError("Réponse IA vide.")

            result = json.loads(response_text)

            groups = result["groups"]

            if not isinstance(groups, list):
                raise ValueError("Format de groupes invalide.")

            expected_ids = [item["id"] for item in ordered_items]
            returned_ids = [
                item_id
                for group in groups
                for item_id in group
            ]

            # Vérifier que chaque identifiant apparaît une fois
            if Counter(returned_ids) != Counter(expected_ids):
                raise ValueError(
                    "Identifiants manquants, inconnus ou dupliqués."
                )

            # Vérifier les catégories dominantes
            item_categories = {
                item["id"]: item["dominant_category"]
                for item in fragments
            }

            for group in groups:

                if not isinstance(group, list) or not group:
                    raise ValueError("Groupe linguistique invalide.")

                categories = {
                    item_categories[item_id]
                    for item_id in group
                }

                if len(categories) > 1:
                    raise ValueError(
                        "Catégories dominantes incompatibles."
                    )

            print(
                f"Analyse linguistique terminée : "
                f"{len(groups)} groupes détectés."
            )

            return groups

        except (ValueError, KeyError, TypeError) as error:

            print(
                f"Regroupement Gemini invalide : {error}"
            )

            # Sécurité : aucun fragment ne sera perdu
            return [[item["id"]] for item in ordered_items]




    
    
    def translate_items(
        self,
        items,
        context=None,
        source_language="English",
        target_language="German"
    ):

        if not items:
            return []

        translated_items = [item.copy() for item in items]

        # Regrouper les fragments par groupe linguistique
        groups = {}

        for index, item in enumerate(translated_items):

            linguistic_group_id = item.get("linguistic_group_id")

            if linguistic_group_id is None:
                group_key = ("single", index)
            else:
                group_key = ("linguistic", linguistic_group_id)

            groups.setdefault(group_key, []).append(item)

        # Préparer tous les groupes pour une seule requête IA
        batch_groups = []

        for group_key, group_items in groups.items():

            ordered_items = sorted(
                group_items,
                key=lambda item: item.get(
                    "reading_order",
                    item.get("id", 0)
                )
            )

            original_text = " ".join(
                item["original_text"].strip()
                for item in ordered_items
                if item.get("original_text")
            )

            categories = [
                item.get("category", "dialogue")
                for item in ordered_items
            ]

            dominant_category = Counter(categories).most_common(1)[0][0]

            group_id = (
                group_key[1]
                if group_key[0] == "linguistic"
                else f"single_{group_key[1]}"
            )

            batch_groups.append({
                "group_id": group_id,
                "category": dominant_category,
                "text": original_text
            })

        # Contexte facultatif
        context_instruction = ""

        if context:
            context_instruction = f"""
            Contexte général de la scène :
            {context}
            """

        prompt = f"""
        Tu es un traducteur professionnel spécialisé
        dans les Webtoons et les mangas.

        Traduis tous les groupes suivants de
        {source_language} vers {target_language}.

        
    INSTRUCTIONS DE TRADUCTION :

    1. Traduis chaque groupe indépendamment, sans fusionner
       plusieurs groupes.

    2. Privilégie un {target_language} naturel, fluide et idiomatique,
       avec une excellente maîtrise grammaticale et lexicale.

    3. Ne traduis jamais mot à mot lorsqu'une formulation
       {target_language} plus naturelle permet de préserver le sens.

    4. Privilégie la qualité linguistique à la brièveté.
       Une traduction peut être légèrement plus longue
       si cela améliore sa clarté et son naturel.

    5. Respecte les expressions idiomatiques, les nuances,
       les émotions et les intentions des personnages.
       Utilise des équivalents {target_language} naturels.

    6. Analyse le contexte pour comprendre les expressions
       ambiguës et éviter les contresens.

    7. Le texte OCR peut contenir des erreurs.
       Corrige mentalement les erreurs manifestes lorsque
       le contexte permet de retrouver le mot original.
       Ne modifie jamais arbitrairement les noms propres.

    8. Adapte le registre au personnage et à la situation :
       langage familier pour les conversations informelles,
       langage soutenu uniquement lorsque le contexte le justifie.

    9. Respecte la ponctuation et le ton du texte original.

    10. Ne supprime aucune information importante.
        N'ajoute aucune information absente du texte original.

    11. Conserve exactement les identifiants des groupes.

    12. Retourne une traduction {target_language} correcte,
        naturelle et directement utilisable dans un Webtoon.

    13. Retourne uniquement le JSON demandé, sans commentaire.


        {context_instruction}

        GROUPES À TRADUIRE :

        {json.dumps(batch_groups, ensure_ascii=False)}

        FORMAT JSON OBLIGATOIRE :

        {{
            "translations": [
                {{
                    "group_id": 0,
                    "text": "Traduction {target_language}"
                }}
            ]
        }}

        Retourne un JSON valide sans commentaire.
        """

        print(
            f"Traduction groupée : {len(batch_groups)} groupe(s)."
        )

        # Une seule requête IA pour tous les groupes
        response_text = self.ai_manager.generate(
            prompt,
            temperature=0.2,
            json_mode=True
        )

        # Vérifier et extraire les traductions
        try:

            result = json.loads(response_text)

            translations = result["translations"]

            if not isinstance(translations, list):
                raise ValueError("Format de traductions invalide.")

            translation_map = {}

            for entry in translations:

                group_id = entry["group_id"]
                translation = entry["text"]

                if not isinstance(translation, str) or not translation.strip():
                    raise ValueError(
                        f"Traduction vide pour le groupe {group_id}."
                    )

                if group_id in translation_map:
                    raise ValueError(
                        f"Groupe dupliqué : {group_id}."
                    )

                translation_map[group_id] = translation.strip()

            expected_ids = {
                group["group_id"]
                for group in batch_groups
            }

            if set(translation_map.keys()) != expected_ids:
                raise ValueError(
                    "Identifiants de groupes manquants ou inconnus."
                )

        except (ValueError, KeyError, TypeError) as error:

            raise ValueError(
                f"Réponse de traduction groupée invalide : {error}"
            ) from error

        # Répartir les traductions dans les fragments OCR
        for group_key, group_items in groups.items():

            group_id = (
                group_key[1]
                if group_key[0] == "linguistic"
                else f"single_{group_key[1]}"
            )

            translation = translation_map[group_id]

            for item in group_items:

                item["group_translated_text"] = translation
                item["translated_text"] = ""
                item["status"] = "translated"

            # La traduction complète reste dans le premier fragment
            ordered_items = sorted(
                group_items,
                key=lambda item: item.get(
                    "reading_order",
                    item.get("id", 0)
                )
            )

            ordered_items[0]["translated_text"] = translation

        print(
            f"Traduction terminée : "
            f"{len(batch_groups)} groupe(s) traité(s) en une requête."
        )

        return translated_items
