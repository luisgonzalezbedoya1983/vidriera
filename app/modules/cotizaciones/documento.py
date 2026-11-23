"""Resuelve el "documento" que dibuja el PDF: datos de la cotización + textos + plantilla.

Se guarda dentro de cada versión inmutable, así que volver a descargarla da exactamente
el mismo PDF aunque después cambie la configuración del negocio.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from app.modules.configuracion.schemas import ConfiguracionNegocio
from app.modules.cotizaciones.schemas import CotizacionSalida
from app.shared.fechas import sumar_dias_habiles

ESQUEMA_DOCUMENTO = 1


def resolver_textos(cfg: ConfiguracionNegocio, personalizados: dict[str, str]) -> dict[str, str]:
    textos = cfg.textos.model_dump()
    textos.update({k: v for k, v in personalizados.items() if k in textos})
    return textos


def resolver_documento(
    cot: CotizacionSalida,
    cfg: ConfiguracionNegocio,
    *,
    numero_version: int,
    generada_en: datetime,
    hoy: date,
) -> dict[str, Any]:
    fecha = cot.fecha or hoy
    dias = cot.dias_validez or cfg.dias_validez
    return {
        "esquema": ESQUEMA_DOCUMENTO,
        "plantilla": cot.plantilla_pdf or cfg.plantilla_pdf,
        "numero": cot.numero,
        "numero_texto": cot.numero_texto,
        "version": numero_version,
        "generada_en": generada_en.isoformat(),
        "cliente": cot.cliente,
        "empresa": cot.empresa,
        "cedula": cot.cedula,
        "proyecto": cot.proyecto,
        "ciudad": cot.ciudad,
        "fecha": cot.fecha.isoformat() if cot.fecha else "",
        "dias_validez": dias,
        "valida_hasta": sumar_dias_habiles(fecha, dias).isoformat(),
        "intro": cot.intro,
        "condiciones": cot.condiciones,
        "items": [i.model_dump() for i in cot.items],
        "total": cot.total,
        "mostrar_total": cot.mostrar_total,
        "totales_extra": [t.model_dump() for t in cot.totales_extra],
        "textos": resolver_textos(cfg, cot.textos),
        "negocio": cfg.negocio.model_dump(),
        "firma": cfg.firma,
    }
