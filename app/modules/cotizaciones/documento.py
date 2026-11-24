"""Resuelve el "documento" que dibuja el PDF: datos de la cotización + textos + plantilla.

Se guarda dentro de cada versión inmutable, así que volver a descargarla da exactamente
el mismo PDF aunque después cambie la configuración del negocio.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Protocol

from app.modules.configuracion.schemas import ConfiguracionNegocio
from app.modules.cotizaciones.schemas import CotizacionSalida
from app.shared.fechas import sumar_dias_habiles

# 2: logo y firma por referencia (sha256) a empresa_archivos.
# 3 (0.5.0): ítems con cantidad entera, valor unitario y subtotal (PDF de 4 columnas) y filas antes del TOTAL.
# Los documentos 1 y 2 guardados no se tocan: el navegador los dibuja con las plantillas de 3 columnas.
ESQUEMA_DOCUMENTO = 3


class ArchivoReferenciable(Protocol):
    sha256: str
    mime: str
    ancho: int
    alto: int


def referencia_archivo(archivo: ArchivoReferenciable | None) -> dict[str, Any] | None:
    """El documento guarda la huella del logo/firma usados; el archivo nunca se sobrescribe."""
    if archivo is None:
        return None
    return {"sha256": archivo.sha256, "mime": archivo.mime, "ancho": archivo.ancho, "alto": archivo.alto}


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
    logo: dict[str, Any] | None = None,
    firma: dict[str, Any] | None = None,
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
        "logo": logo,
        "firma": firma,  # None si la empresa no tiene firma o no la incluye en los PDF
    }
