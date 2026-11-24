from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.core.dependencias import Config, DbSesion
from app.modules.auth.contexto import ContextoAdmin, solo_admin
from app.modules.catalogo.service import CatalogoServicio
from app.modules.configuracion.service import ConfiguracionServicio
from app.modules.cotizaciones.service import CotizacionesServicio
from app.modules.empresas.service import ArchivosServicio
from app.modules.exportacion.service import ExportacionServicio
from app.modules.lecturas.vinculos import VinculoLecturas
from app.shared.fechas import hoy_colombia

router = APIRouter(tags=["exportación"], dependencies=[Depends(solo_admin)])


def servicio(db: DbSesion, ctx: ContextoAdmin, settings: Config) -> ExportacionServicio:
    catalogo = CatalogoServicio(db, ctx.empresa_id)
    configuracion = ConfiguracionServicio(db, ctx.empresa_id)
    archivos = ArchivosServicio(db, ctx.empresa_id, settings.max_archivo_bytes)
    cotizaciones = CotizacionesServicio(
        db, ctx, catalogo, configuracion, archivos, VinculoLecturas(db, ctx.empresa_id)
    )
    return ExportacionServicio(cotizaciones, configuracion, catalogo, empresa=ctx.empresa_slug)


Servicio = Annotated[ExportacionServicio, Depends(servicio)]


def _adjunto(nombre: str) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{nombre}"'}


@router.get("/export.json")
def exportar_json(srv: Servicio) -> Response:
    contenido = json.dumps(srv.respaldo_json(), ensure_ascii=False, indent=2)
    return Response(
        contenido,
        media_type="application/json; charset=utf-8",
        headers=_adjunto(f"respaldo_{srv.empresa}_{hoy_colombia().isoformat()}.json"),
    )


@router.get("/export.csv")
def exportar_csv(srv: Servicio) -> Response:
    return Response(
        srv.csv().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers=_adjunto(f"cotizaciones_{srv.empresa}_{hoy_colombia().isoformat()}.csv"),
    )


@router.get("/export_items.csv")
def exportar_csv_items(srv: Servicio) -> Response:
    return Response(
        srv.csv_items().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers=_adjunto(f"items_{srv.empresa}_{hoy_colombia().isoformat()}.csv"),
    )
