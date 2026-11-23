"""Dinero en pesos colombianos: siempre enteros, nunca float."""

from __future__ import annotations

from collections.abc import Iterable

MAXIMO_PESOS = 999_999_999_999  # tope de validación (casi un billón de pesos)


def formatear_pesos(valor: int) -> str:
    """23443000 -> '$23.443.000' (formato colombiano, sin decimales)."""
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise TypeError("El valor debe ser un entero en pesos")
    signo = "-" if valor < 0 else ""
    return f"{signo}${abs(valor):,}".replace(",", ".")


def solo_digitos(texto: str) -> str:
    return "".join(c for c in texto if c.isdigit() and c.isascii())


def leer_pesos(texto: str) -> int | None:
    """'$ 23.443.000' -> 23443000. Devuelve None si no hay dígitos."""
    digitos = solo_digitos(texto)
    return int(digitos) if digitos else None


def sumar(valores: Iterable[int | None]) -> int:
    return sum(v for v in valores if v is not None)
