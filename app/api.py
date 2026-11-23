"""Registro de módulos de la API.

Todo router agregado a `MODULOS` queda protegido por sesión automáticamente (dependencia
`contexto_actual`, que además bloquea todo si el usuario debe cambiar su contraseña). Los permisos por
rol se declaran en cada router (`solo_admin`, `solo_superadmin`).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.errores import NoEncontrado
from app.modules.auth import router as auth
from app.modules.auth.contexto import contexto_actual
from app.modules.catalogo import router as catalogo
from app.modules.configuracion import router as configuracion
from app.modules.cotizaciones import router as cotizaciones
from app.modules.empresas import router as empresas
from app.modules.exportacion import router as exportacion
from app.modules.lecturas import router as lecturas
from app.modules.usuarios import router as usuarios

MODULOS: list[APIRouter] = [
    auth.router,
    cotizaciones.router,
    configuracion.router,
    catalogo.router,
    exportacion.router,
    usuarios.router,
    lecturas.router,
    empresas.router,
    empresas.router_admin,
    # clientes.router, productos.router, ordenes.router, ... (módulos futuros)
]


def crear_router_api() -> APIRouter:
    api = APIRouter(prefix="/api")
    api.include_router(auth.router_publico)  # única ruta pública: /api/login

    protegidas = APIRouter(dependencies=[Depends(contexto_actual)])
    for modulo in MODULOS:
        protegidas.include_router(modulo)

    @protegidas.api_route(
        "/{ruta:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False
    )
    def no_existe(ruta: str) -> None:
        raise NoEncontrado("Ruta de la API no encontrada.")

    api.include_router(protegidas)
    return api
