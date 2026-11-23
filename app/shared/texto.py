"""Utilidades de texto: normalización para búsquedas sin tildes ni mayúsculas."""

from __future__ import annotations

import hashlib
import re
import unicodedata

_ESPACIOS = re.compile(r"\s+")


def quitar_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def normalizar(texto: str) -> str:
    """'  Arq. Diego  HERNÁNDEZ ' -> 'arq. diego hernandez' (sin tildes, minúsculas, espacios colapsados)."""
    return _ESPACIOS.sub(" ", quitar_tildes(texto).casefold()).strip()


def terminos_busqueda(consulta: str | None, maximo: int = 8) -> list[str]:
    """Divide la consulta normalizada en términos (todos deben coincidir)."""
    if not consulta:
        return []
    return [t for t in normalizar(consulta).split(" ") if t][:maximo]


def escapar_like(termino: str, escape: str = "\\") -> str:
    return termino.replace(escape, escape * 2).replace("%", escape + "%").replace("_", escape + "_")


def huella(texto_normalizado: str) -> str:
    """Clave corta y estable para deduplicar textos largos (índice único portable)."""
    return hashlib.sha256(texto_normalizado.encode("utf-8")).hexdigest()
