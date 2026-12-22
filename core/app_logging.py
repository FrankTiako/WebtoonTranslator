"""Journal des erreurs dans logs/webtoon_translator.log."""

import logging
import re
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FILE = Path(__file__).resolve().parent.parent / "logs" / "webtoon_translator.log"

log = logging.getLogger("webtoon")

# Les messages d'erreur des SDK peuvent contenir la clé API : on la masque
_SECRETS = re.compile(
    r"(sk-[A-Za-z0-9_\-]{8,}|gsk_[A-Za-z0-9]{8,}|AIza[A-Za-z0-9_\-]{20,}"
    r"|(?<=Bearer )[A-Za-z0-9._\-]{8,}|(?<=key=)[A-Za-z0-9._\-]{8,})"
)


class RedactingFormatter(logging.Formatter):

    def format(self, record):
        return _SECRETS.sub("***", super().format(record))


def setup_logging(log_file=LOG_FILE):
    """Active le journal (avertissements et erreurs). Sans effet s'il l'est déjà."""
    if log.handlers:
        return

    log_file = Path(log_file)
    log_file.parent.mkdir(parents=True, exist_ok=True)

    handler = RotatingFileHandler(
        log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(
        RedactingFormatter("%(asctime)s %(levelname)s %(message)s")
    )

    log.addHandler(handler)
    log.setLevel(logging.INFO)

    # Plantages non prévus, dans l'interface comme dans les threads
    def on_crash(kind, value, trace):
        log.critical("Erreur non gérée", exc_info=(kind, value, trace))
        sys.__excepthook__(kind, value, trace)

    sys.excepthook = on_crash
    threading.excepthook = lambda args: on_crash(
        args.exc_type, args.exc_value, args.exc_traceback
    )
