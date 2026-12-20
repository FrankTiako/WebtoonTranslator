"""Exception d'arrêt, dans un module léger (sans PaddleOCR ni OpenCV)
pour pouvoir être importée partout sans coût."""


class TranslationCancelled(Exception):
    """Levée quand l'utilisateur arrête la traduction."""
