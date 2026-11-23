from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.core.dependencias import DbSesion
from app.modules.catalogo.service import CatalogoServicio
from app.modules.configuracion.service import ConfiguracionServicio
from app.modules.cotizaciones.service import CotizacionesServicio
from app.modules.exportacion.service import ExportacionServicio
from app.shared.fechas import hoy_colombia

router = APIRouter(tags=["exportación"])


def servicio(db: DbSesion) -> ExportacionServicio:
    catalogo = CatalogoServicio(db)
    configuracion = ConfiguracionServicio(db)
    return ExportacionServicio(CotizacionesServicio(db, catalogo, configuracion), configuracion, catalogo)


Servicio = Annotated[ExportacionServicio, Depends(servicio)]


def _adjunto(nombre: str) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{nombre}"'}


@router.get("/export.json")
def exportar_json(srv: Servicio) -> Response:
    contenido = json.dumps(srv.respaldo_json(), ensure_ascii=False, indent=2)
    return Response(
        contenido,
        media_type="application/json; charset=utf-8",
        headers=_adjunto(f"respaldo_cotizaciones_{hoy_colombia().isoformat()}.json"),
    )


@router.get("/export.csv")
def exportar_csv(srv: Servicio) -> Response:
    return Response(
        srv.csv().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers=_adjunto(f"cotizaciones_{hoy_colombia().isoformat()}.csv"),
    )
