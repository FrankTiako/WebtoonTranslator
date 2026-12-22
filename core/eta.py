"""Estimation du temps restant, à partir des durées réellement mesurées."""

import time

# En dessous, l'unité venait du disque (reprise) : elle n'apprend rien
MIN_SAMPLE = 0.05

# Valeurs supposées tant qu'une phase n'a pas été mesurée
RENDER_PER_OCR = 0.15       # un rendu ~ 15 % d'un OCR
DEFAULT_TRANSLATION = 20.0  # secondes par requête IA


class EtaEstimator:

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.seconds = {}       # phase -> durée moyenne (gardée entre travaux)
        self.future_pages = 0   # pages des chapitres suivants (mode lots)
        self.start()

    def start(self, future_pages=0):
        """À appeler au début de chaque chapitre."""
        self.future_pages = future_pages
        self._last = self.clock()
        self._skip_next = False

    def _learn(self, phase, duration):
        if duration < MIN_SAMPLE:
            return
        old = self.seconds.get(phase)
        self.seconds[phase] = (
            duration if old is None else 0.7 * old + 0.3 * duration
        )

    def update(self, phase, current, count):
        """Retourne les secondes restantes, ou None si inconnu."""
        now = self.clock()
        duration, self._last = now - self._last, now

        if phase == "load_ocr":
            # La page suivante inclut le chargement du modèle : non mesurée
            self._skip_next = True
            return None

        # « translate 0/n » marque seulement le début de la requête
        if not (phase == "translate" and current == 0):
            if not self._skip_next:
                self._learn(phase, duration)
            self._skip_next = False

        ocr = self.seconds.get("ocr")

        if ocr is None:
            return None

        render = self.seconds.get("render", ocr * RENDER_PER_OCR)
        translation = self.seconds.get("translate", DEFAULT_TRANSLATION)

        if phase == "ocr":
            remaining = (count - current) * ocr + translation + count * render
        elif phase == "translate":
            # count = nombre de requêtes ; les pages viennent du rendu
            remaining = (count - current) * translation
            remaining += getattr(self, "_pages", 0) * render
        else:
            remaining = (count - current) * render

        if phase == "ocr":
            self._pages = count

        return remaining + self.future_pages * (ocr + render)


def format_duration(seconds):
    seconds = int(round(seconds))

    if seconds < 5:
        return "quelques secondes"
    if seconds < 60:
        return f"{seconds} s"

    minutes, seconds = divmod(seconds, 60)

    if minutes < 60:
        return f"{minutes} min {seconds:02d} s"

    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min"
