"""Reglas de cálculo de totales (puras, sin base de datos)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class ConValor(Protocol):
    @property
    def valor(self) -> int | None: ...


def suma_items(items: Sequence[ConValor]) -> int:
    return sum(i.valor or 0 for i in items)


def total_principal(total_manual: int | None, items: Sequence[ConValor]) -> int:
    """Total manual si se escribió a mano; si no, la suma de los ítems."""
    return total_manual if total_manual is not None else suma_items(items)


def total_mostrado(total: int, mostrar_total: bool, totales_extra: Sequence[ConValor]) -> int:
    """Lo que se muestra en la lista: el TOTAL o, si no se imprime, el primer total alternativo."""
    if mostrar_total or not totales_extra:
        return total
    return totales_extra[0].valor or 0
