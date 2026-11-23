from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from app.core.db import BaseDatos
from app.core.dependencias import Config, DbSesion
from app.modules.auth.contexto import Contexto
from app.modules.lecturas.extractores import ExtractorCotizaciones
from app.modules.lecturas.schemas import (
    AgregarAlCatalogo,
    ConfigLecturas,
    LecturaCreada,
    LecturaSalida,
    ResultadoCatalogo,
)
from app.modules.lecturas.service import LecturasServicio, procesar_lectura

router = APIRouter(prefix="/lecturas", tags=["lecturas"])


def obtener_extractor(request: Request) -> ExtractorCotizaciones | None:
    extractor: ExtractorCotizaciones | None = request.app.state.extractor
    return extractor


def servicio(
    db: DbSesion,
    ctx: Contexto,
    settings: Config,
    extractor: Annotated[ExtractorCotizaciones | None, Depends(obtener_extractor)],
) -> LecturasServicio:
    return LecturasServicio(db, ctx, settings, extractor)


Servicio = Annotated[LecturasServicio, Depends(servicio)]


@router.get("/config")
def configuracion(srv: Servicio) -> ConfigLecturas:
    """Si la función está habilitada, el tamaño máximo de la foto y cuántas lecturas quedan este mes."""
    return srv.configuracion()


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def leer(
    archivo: Annotated[UploadFile, File(description="Foto (JPEG, PNG, WEBP) o PDF")],
    request: Request,
    tareas: BackgroundTasks,
    srv: Servicio,
    ctx: Contexto,
) -> LecturaCreada:
    """Recibe el archivo, crea la lectura y la procesa en segundo plano (consulte GET /api/lecturas/{id})."""
    datos = await archivo.read()
    await archivo.close()
    lectura, mime, restantes = await run_in_threadpool(srv.iniciar, datos)
    bd: BaseDatos = request.app.state.bd
    if srv.extractor is None:  # pragma: no cover - iniciar() ya lo verificó
        raise RuntimeError("extractor no configurado")
    tareas.add_task(
        procesar_lectura,
        bd,
        empresa_id=ctx.empresa_id,
        lectura_id=lectura.id,
        archivo=datos,
        mime=mime,
        extractor=srv.extractor,
    )
    return LecturaCreada(id=lectura.id, estado=lectura.estado, restantes=restantes)


@router.get("/{lectura_id}")
def obtener(lectura_id: int, srv: Servicio) -> LecturaSalida:
    return srv.obtener(lectura_id)


@router.post("/{lectura_id}/catalogo")
def agregar_al_catalogo(lectura_id: int, datos: AgregarAlCatalogo, srv: Servicio) -> list[ResultadoCatalogo]:
    return srv.agregar_al_catalogo(lectura_id, datos)
