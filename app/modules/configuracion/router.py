from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencias import DbSesion
from app.modules.auth.contexto import Contexto, solo_admin
from app.modules.configuracion.schemas import CampoTexto, ConfiguracionNegocio, esquema_textos
from app.modules.configuracion.service import ConfiguracionServicio

router = APIRouter(prefix="/config", tags=["configuración"])


def servicio(db: DbSesion, ctx: Contexto) -> ConfiguracionServicio:
    return ConfiguracionServicio(db, ctx.empresa_id)


Servicio = Annotated[ConfiguracionServicio, Depends(servicio)]


@router.get("")
def obtener(srv: Servicio) -> ConfiguracionNegocio:
    """Todos los roles la leen: el editor necesita los valores por defecto, textos y plantillas."""
    return srv.obtener()


@router.put("", dependencies=[Depends(solo_admin)])
def guardar(datos: ConfiguracionNegocio, srv: Servicio) -> ConfiguracionNegocio:
    return srv.guardar(datos)


@router.get("/esquema")
def esquema() -> list[CampoTexto]:
    """Describe los textos editables del PDF (para construir los formularios en el navegador)."""
    return esquema_textos()
