"""Reglas que aplica la aplicación (no el modelo) sobre lo leído.

- Si una línea tiene valor unitario y cantidad numérica pero no se leyó su total, se calcula
  (unitario × cantidad) y se anota.
- Si unitario × cantidad no coincide con el total de la línea leído, se conserva el total leído, la
  confianza baja a media y se anota la diferencia.
"""

from __future__ import annotations

from app.modules.lecturas.schemas import ItemLeido, LecturaExtraida
from app.shared.dinero import MAXIMO_PESOS, formatear_pesos

TOLERANCIA = 1  # pesos (redondeos)


def _anotar(nota: str, texto: str) -> str:
    return f"{nota} {texto}".strip() if nota else texto


def completar_item(item: ItemLeido) -> ItemLeido:
    if item.valor_unitario is None or item.cantidad_numero is None or item.cantidad_numero <= 0:
        return item
    calculado = round(item.valor_unitario * item.cantidad_numero)
    if calculado > MAXIMO_PESOS:
        return item
    if item.valor is None:
        return item.model_copy(
            update={
                "valor": calculado,
                "nota": _anotar(
                    item.nota,
                    f"Valor calculado: {formatear_pesos(item.valor_unitario)} × {item.cantidad_numero:g}.",
                ),
            }
        )
    if abs(calculado - item.valor) > TOLERANCIA:
        return item.model_copy(
            update={
                "confianza": "media" if item.confianza == "alta" else item.confianza,
                "nota": _anotar(
                    item.nota,
                    f"El unitario × cantidad da {formatear_pesos(calculado)}, distinto del total de la línea "
                    f"({formatear_pesos(item.valor)}): se dejó el total leído.",
                ),
            }
        )
    return item


def completar(datos: LecturaExtraida) -> LecturaExtraida:
    return datos.model_copy(update={"items": [completar_item(i) for i in datos.items]})
