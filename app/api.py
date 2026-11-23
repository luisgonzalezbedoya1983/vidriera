"""Registro de módulos de la API.

Todo router agregado a `MODULOS` queda protegido por sesión automáticamente.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.dependencias import requerir_sesion
from app.core.errores import NoEncontrado
from app.modules.auth import router as auth
from app.modules.catalogo import router as catalogo
from app.modules.configuracion import router as configuracion
from app.modules.cotizaciones import router as cotizaciones
from app.modules.exportacion import router as exportacion

MODULOS: list[APIRouter] = [
    auth.router,
    cotizaciones.router,
    configuracion.router,
    catalogo.router,
    exportacion.router,
    # clientes.router, productos.router, ordenes.router, ... (módulos futuros)
]


def crear_router_api() -> APIRouter:
    api = APIRouter(prefix="/api")
    api.include_router(auth.router_publico)  # única ruta pública: /api/login

    protegidas = APIRouter(dependencies=[Depends(requerir_sesion)])
    for modulo in MODULOS:
        protegidas.include_router(modulo)

    @protegidas.api_route(
        "/{ruta:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False
    )
    def no_existe(ruta: str) -> None:
        raise NoEncontrado("Ruta de la API no encontrada.")

    api.include_router(protegidas)
    return api
