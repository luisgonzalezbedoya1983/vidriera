"""Dependencias comunes de FastAPI: sesión de BD, autenticación, configuración."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.db import BaseDatos
from app.core.errores import NoAutenticado
from app.core.seguridad import NOMBRE_COOKIE, GestorSesiones

METODOS_LECTURA = frozenset({"GET", "HEAD", "OPTIONS"})


def obtener_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def obtener_db(request: Request) -> Iterator[Session]:
    """Una sesión por petición. Las peticiones que escriben abren transacción de escritura."""
    bd: BaseDatos = request.app.state.bd
    with bd.sesion(escritura=request.method not in METODOS_LECTURA) as sesion:
        yield sesion


def obtener_gestor_sesiones(request: Request) -> GestorSesiones:
    gestor: GestorSesiones = request.app.state.sesiones
    return gestor


def requerir_sesion(request: Request) -> None:
    gestor = obtener_gestor_sesiones(request)
    if not gestor.es_valida(request.cookies.get(NOMBRE_COOKIE)):
        raise NoAutenticado("Debe iniciar sesión para continuar.")


def ip_cliente(request: Request) -> str:
    settings = obtener_settings(request)
    if settings.trust_fly_client_ip:
        ip = request.headers.get("fly-client-ip", "").strip()
        if ip:
            return ip[:64]
    return request.client.host if request.client else "desconocida"


DbSesion = Annotated[Session, Depends(obtener_db)]
Config = Annotated[Settings, Depends(obtener_settings)]
