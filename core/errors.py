"""Exceptions communes à tout le projet.

TranslationCancelled est définie ici (et non dans core/pipeline.py) pour
que translation/ai_manager.py puisse la lever sans import circulaire.
core/pipeline.py la ré-exporte : `from core.pipeline import
TranslationCancelled` continue donc de fonctionner.
"""


class TranslationCancelled(Exception):
    """Levée quand l'utilisateur arrête la traduction."""
