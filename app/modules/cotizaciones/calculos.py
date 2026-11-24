"""Reglas de cálculo de totales (puras, sin base de datos)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class ConSubtotal(Protocol):
    @property
    def subtotal(self) -> int | None: ...


class FilaTotal(Protocol):
    @property
    def valor(self) -> int: ...

    @property
    def antes_del_total(self) -> bool: ...


def subtotal(cantidad: int, valor_unitario: int | None) -> int | None:
    """Subtotal de un ítem: cantidad × valor unitario (None si no tiene valor)."""
    return None if valor_unitario is None else cantidad * valor_unitario


def suma_items(items: Sequence[ConSubtotal]) -> int:
    return sum(i.subtotal or 0 for i in items)


def total_principal(total_manual: int | None, items: Sequence[ConSubtotal]) -> int:
    """Total manual si se escribió a mano; si no, la suma de los subtotales."""
    return total_manual if total_manual is not None else suma_items(items)


def total_mostrado(total: int, mostrar_total: bool, totales_extra: Sequence[FilaTotal]) -> int:
    """Lo que se muestra en la lista: el TOTAL o, si no se imprime, el primer total alternativo
    (SUBTOTAL, DESCUENTO e IVA no son totales alternativos)."""
    alternativos = [t for t in totales_extra if not t.antes_del_total]
    if mostrar_total or not alternativos:
        return total
    return alternativos[0].valor
