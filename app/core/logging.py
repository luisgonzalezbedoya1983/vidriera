"""Configuración mínima de logs (a stdout, que es lo que recoge `fly logs`)."""

from __future__ import annotations

import logging
import sys

FORMATO = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configurar_logging(nivel: str = "INFO") -> None:
    raiz = logging.getLogger()
    if not any(getattr(h, "_cotizaciones", False) for h in raiz.handlers):
        manejador = logging.StreamHandler(sys.stdout)
        manejador.setFormatter(logging.Formatter(FORMATO))
        manejador._cotizaciones = True  # type: ignore[attr-defined]
        raiz.addHandler(manejador)
    raiz.setLevel(nivel.upper())
