from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencias import Config, DbSesion
from app.modules.auth.contexto import Contexto
from app.modules.catalogo.service import CatalogoServicio
from app.modules.configuracion.service import ConfiguracionServicio
from app.modules.cotizaciones.schemas import (
    CotizacionActualizacion,
    CotizacionEntrada,
    CotizacionResumen,
    CotizacionSalida,
    VersionDetalle,
    VersionResumen,
)
from app.modules.cotizaciones.service import CotizacionesServicio
from app.modules.empresas.service import ArchivosServicio
from app.modules.lecturas.vinculos import VinculoLecturas
from app.shared.paginacion import Pagina

router = APIRouter(prefix="/cotizaciones", tags=["cotizaciones"])


def servicio(db: DbSesion, ctx: Contexto, settings: Config) -> CotizacionesServicio:
    return CotizacionesServicio(
        db,
        ctx,
        CatalogoServicio(db, ctx.empresa_id),
        ConfiguracionServicio(db, ctx.empresa_id),
        ArchivosServicio(db, ctx.empresa_id, settings.max_archivo_bytes),
        VinculoLecturas(db, ctx.empresa_id),
    )


Servicio = Annotated[CotizacionesServicio, Depends(servicio)]


@router.get("")
def listar(
    srv: Servicio,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Pagina[CotizacionResumen]:
    return srv.listar(q, limit=limit, offset=offset)


@router.post("", status_code=status.HTTP_201_CREATED)
def crear(datos: CotizacionEntrada, srv: Servicio) -> CotizacionSalida:
    return srv.crear(datos)


@router.get("/{cotizacion_id}")
def obtener(cotizacion_id: int, srv: Servicio) -> CotizacionSalida:
    return srv.obtener(cotizacion_id)


@router.put("/{cotizacion_id}")
def actualizar(cotizacion_id: int, datos: CotizacionActualizacion, srv: Servicio) -> CotizacionSalida:
    return srv.actualizar(cotizacion_id, datos)


@router.delete("/{cotizacion_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar(cotizacion_id: int, srv: Servicio) -> None:
    srv.eliminar(cotizacion_id)


@router.post("/{cotizacion_id}/versiones", status_code=status.HTTP_201_CREATED)
def crear_version(cotizacion_id: int, srv: Servicio) -> VersionDetalle:
    """Congela la cotización guardada (con textos y plantilla resueltos) para generar el PDF."""
    return srv.crear_version(cotizacion_id)


@router.get("/{cotizacion_id}/versiones")
def listar_versiones(cotizacion_id: int, srv: Servicio) -> list[VersionResumen]:
    return srv.listar_versiones(cotizacion_id)


@router.get("/{cotizacion_id}/versiones/{version_id}")
def obtener_version(cotizacion_id: int, version_id: int, srv: Servicio) -> VersionDetalle:
    return srv.obtener_version(cotizacion_id, version_id)
