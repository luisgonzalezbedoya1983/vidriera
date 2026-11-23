"""Respaldo descargable: JSON completo y CSV para abrir en Excel (español)."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any

from app.modules.catalogo.service import CatalogoServicio
from app.modules.configuracion.service import ConfiguracionServicio
from app.modules.cotizaciones.schemas import CotizacionSalida
from app.modules.cotizaciones.service import CotizacionesServicio
from app.shared.dinero import formatear_pesos
from app.shared.fechas import a_hora_colombia, ahora_utc

FORMATO_RESPALDO = 1
COLUMNAS_CSV = [
    "Número",
    "Fecha",
    "Cliente",
    "Empresa",
    "Cédula/NIT",
    "Proyecto",
    "Ciudad",
    "Cantidad de ítems",
    "Ítems",
    "Total",
    "Total escrito a mano",
    "Muestra fila TOTAL",
    "Totales alternativos",
    "Total mostrado",
    "Veces enviada",
    "Plantilla PDF",
    "Creada",
    "Actualizada",
]
_PELIGROSOS = ("=", "+", "-", "@", "\t", "\r")


def celda_segura(valor: Any) -> Any:
    """Evita inyección de fórmulas al abrir el CSV en Excel."""
    if isinstance(valor, str) and valor.startswith(_PELIGROSOS):
        return "'" + valor
    return valor


def _hora_local(momento: datetime) -> str:
    return a_hora_colombia(momento).strftime("%Y-%m-%d %H:%M")


def fila_csv(c: CotizacionSalida) -> list[Any]:
    items = " | ".join(
        f"{n}) {' / '.join(linea.strip() for linea in i.detalle.splitlines() if linea.strip())}"
        + (f" — {formatear_pesos(i.valor)}" if i.valor is not None else "")
        for n, i in enumerate(c.items, start=1)
        if i.detalle.strip() or i.valor is not None
    )
    alternativos = " | ".join(f"{t.etiqueta}: {formatear_pesos(t.valor)}" for t in c.totales_extra)
    return [
        c.numero_texto,
        c.fecha.isoformat() if c.fecha else "",
        c.cliente,
        c.empresa,
        c.cedula,
        c.proyecto,
        c.ciudad,
        len(c.items),
        items,
        c.total,
        c.total_manual if c.total_manual is not None else "",
        "Sí" if c.mostrar_total else "No",
        alternativos,
        c.total_mostrado,
        c.envios,
        c.plantilla_pdf or "(la de ajustes)",
        _hora_local(c.creada),
        _hora_local(c.actualizada),
    ]


class ExportacionServicio:
    def __init__(
        self,
        cotizaciones: CotizacionesServicio,
        configuracion: ConfiguracionServicio,
        catalogo: CatalogoServicio,
        *,
        empresa: str,
    ) -> None:
        self.empresa = empresa
        self.cotizaciones = cotizaciones
        self.configuracion = configuracion
        self.catalogo = catalogo

    def respaldo_json(self) -> dict[str, Any]:
        return {
            "formato": FORMATO_RESPALDO,
            "exportado_en": ahora_utc().isoformat(),
            "empresa": self.empresa,
            "configuracion": self.configuracion.obtener().model_dump(mode="json"),
            "cotizaciones": self.cotizaciones.exportar(),
            "catalogo": self.catalogo.exportar(),
        }

    def csv(self) -> str:
        """CSV con BOM UTF-8 y separador ';' (Excel en español lo abre bien con doble clic)."""
        salida = io.StringIO()
        escritor = csv.writer(salida, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
        escritor.writerow(COLUMNAS_CSV)
        for c in self.cotizaciones.vigentes():
            escritor.writerow([celda_segura(v) for v in fila_csv(c)])
        return "﻿" + salida.getvalue()
