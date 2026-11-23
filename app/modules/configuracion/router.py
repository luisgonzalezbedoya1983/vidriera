from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencias import DbSesion
from app.modules.configuracion.schemas import CampoTexto, ConfiguracionNegocio, esquema_textos
from app.modules.configuracion.service import ConfiguracionServicio

router = APIRouter(prefix="/config", tags=["configuración"])


def servicio(db: DbSesion) -> ConfiguracionServicio:
    return ConfiguracionServicio(db)


Servicio = Annotated[ConfiguracionServicio, Depends(servicio)]


@router.get("")
def obtener(srv: Servicio) -> ConfiguracionNegocio:
    return srv.obtener()


@router.put("")
def guardar(datos: ConfiguracionNegocio, srv: Servicio) -> ConfiguracionNegocio:
    return srv.guardar(datos)


@router.get("/esquema")
def esquema() -> list[CampoTexto]:
    """Describe los textos editables del PDF (para construir los formularios en el navegador)."""
    return esquema_textos()
