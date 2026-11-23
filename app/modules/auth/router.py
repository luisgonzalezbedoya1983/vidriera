"""Rutas de sesión. `/login` es la única ruta de /api que no exige sesión."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.core.config import Settings
from app.core.dependencias import Config, ip_cliente, obtener_gestor_sesiones
from app.core.limitador import LimitadorIntentos
from app.core.seguridad import NOMBRE_COOKIE, GestorSesiones
from app.core.version import version_app
from app.modules.auth.schemas import EstadoSesion, LoginEntrada
from app.modules.auth.service import AuthServicio

router_publico = APIRouter(tags=["sesión"])
router = APIRouter(tags=["sesión"])


def servicio(request: Request, settings: Config) -> AuthServicio:
    limitador: LimitadorIntentos = request.app.state.limitador_login
    return AuthServicio(settings.app_password.get_secret_value(), obtener_gestor_sesiones(request), limitador)


def _poner_cookie(respuesta: Response, token: str, settings: Settings, gestor: GestorSesiones) -> None:
    respuesta.set_cookie(
        NOMBRE_COOKIE,
        token,
        max_age=gestor.max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


@router_publico.post("/login")
def login(
    datos: LoginEntrada,
    request: Request,
    respuesta: Response,
    settings: Config,
    srv: Annotated[AuthServicio, Depends(servicio)],
) -> EstadoSesion:
    token = srv.iniciar_sesion(datos.password, ip_cliente(request))
    _poner_cookie(respuesta, token, settings, obtener_gestor_sesiones(request))
    return EstadoSesion(autenticado=True)


@router.post("/logout")
def logout(respuesta: Response, settings: Config) -> EstadoSesion:
    respuesta.delete_cookie(
        NOMBRE_COOKIE, path="/", secure=settings.cookie_secure, httponly=True, samesite="lax"
    )
    return EstadoSesion(autenticado=False)


@router.get("/sesion")
def sesion() -> EstadoSesion:
    """Responde 200 si la cookie es válida (la dependencia común responde 401 si no)."""
    return EstadoSesion(autenticado=True)


@router.get("/version")
def version() -> dict[str, str]:
    return {"version": version_app()}
