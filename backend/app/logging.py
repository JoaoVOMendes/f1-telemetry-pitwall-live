"""Logging do servidor — uma linha por evento relevante, nunca por amostra."""

from __future__ import annotations

import logging
import os
import sys

_CONFIGURED = False


def setup_logging(level: str | None = None) -> logging.Logger:
    """Configura o logger raiz uma única vez."""
    global _CONFIGURED
    lvl = (level or os.environ.get("PITWALL_LOG", "INFO")).upper()

    root = logging.getLogger("pitwall")
    if not _CONFIGURED:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-5s %(name)s · %(message)s",
                              datefmt="%H:%M:%S")
        )
        root.addHandler(handler)
        root.setLevel(getattr(logging, lvl, logging.INFO))
        root.propagate = False
        _CONFIGURED = True
    return root


def get_logger(name: str) -> logging.Logger:
    return setup_logging().getChild(name)
