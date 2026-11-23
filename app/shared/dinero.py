"""Dinero en pesos colombianos: siempre enteros, nunca float."""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation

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


_NUMERO = re.compile(r"\d[\d.,\s]*")
_MILLONES = re.compile(r"mill[oó]n(es)?|millones|\bm\b", re.IGNORECASE)
_MIL = re.compile(r"\bmil\b|\bk\b", re.IGNORECASE)


def _decimal_colombiano(texto: str) -> Decimal | None:
    """Número escrito a la colombiana: punto = miles, coma = decimales ('1.700.000,50').
    Acepta también '7.5' o '1,5' (un solo separador seguido de 1 o 2 cifras = decimales)."""
    t = texto.replace(" ", "").strip(".,")
    if not t:
        return None
    if "," in t and "." in t:  # 1.700.000,50  (si viniera 1,700,000.50 se toma igual el último como decimal)
        ultimo = max(t.rfind(","), t.rfind("."))
        entero, decimales = t[:ultimo], t[ultimo + 1 :]
        entero = entero.replace(".", "").replace(",", "")
    else:
        sep = "," if "," in t else "." if "." in t else ""
        partes = t.split(sep) if sep else [t]
        if sep and len(partes) == 2 and 1 <= len(partes[1]) <= 2:
            entero, decimales = partes
        else:  # 1.700.000 / 1,700,000 / 650000
            entero, decimales = "".join(partes), ""
    try:
        return Decimal(f"{entero or '0'}.{decimales or '0'}")
    except InvalidOperation:
        return None


def pesos_desde_texto(texto: str | int | None) -> int | None:
    """Lee un valor en pesos como lo escribe la gente en Colombia. None si no hay un número claro.

    '$1.700.000' -> 1700000 · '2.650.000,00' -> 2650000 · '7 millones' -> 7000000 ·
    '1,5 millones' -> 1500000 · '650 mil' -> 650000 · '$ 23.443.000' -> 23443000
    """
    if texto is None or isinstance(texto, bool):
        return None
    if isinstance(texto, int):
        return texto if texto >= 0 else None
    m = _NUMERO.search(texto)
    if not m:
        return None
    numero = _decimal_colombiano(m.group(0))
    if numero is None:
        return None
    resto = texto[m.end() :]
    if _MILLONES.search(resto):
        numero *= 1_000_000
    elif _MIL.search(resto):
        numero *= 1_000
    valor = int(numero)
    return valor if 0 <= valor <= MAXIMO_PESOS else None
