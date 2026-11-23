"""Sesión y cuenta propia. `POST /api/login` es la única ruta de /api que no exige sesión."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.core.config import Settings
from app.core.dependencias import Config, DbSesion, Hasher, ip_cliente, obtener_gestor_sesiones
from app.core.limitador import LimitadorIntentos
from app.core.seguridad import NOMBRE_COOKIE
from app.core.version import version_app
from app.modules.auth.contexto import Contexto
from app.modules.auth.schemas import CambioPassword, EmpresaSesion, EstadoSesion, LoginEntrada, UsuarioSesion
from app.modules.auth.service import AuthServicio
from app.modules.empresas.models import Empresa
from app.modules.usuarios.models import Usuario

router_publico = APIRouter(tags=["sesión"])
router = APIRouter(tags=["sesión"])


def servicio(request: Request, db: DbSesion, contrasenas: Hasher) -> AuthServicio:
    ip: LimitadorIntentos = request.app.state.limitador_login
    por_usuario: LimitadorIntentos = request.app.state.limitador_login_usuario
    return AuthServicio(db, contrasenas, ip, por_usuario)


Servicio = Annotated[AuthServicio, Depends(servicio)]


def _poner_cookie(request: Request, respuesta: Response, usuario: Usuario, settings: Settings) -> None:
    gestor = obtener_gestor_sesiones(request)
    respuesta.set_cookie(
        NOMBRE_COOKIE,
        gestor.crear(usuario.id, usuario.sesion_version),
        max_age=gestor.max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def _estado(u: Usuario | UsuarioSesion, e: Empresa | EmpresaSesion, debe_cambiar: bool) -> EstadoSesion:
    return EstadoSesion(
        autenticado=True,
        usuario=UsuarioSesion.model_validate(u),
        empresa=EmpresaSesion.model_validate(e),
        debe_cambiar_password=debe_cambiar,
    )


@router_publico.post("/login")
def login(
    datos: LoginEntrada, request: Request, respuesta: Response, settings: Config, srv: Servicio
) -> EstadoSesion:
    usuario, empresa = srv.iniciar_sesion(datos.usuario, datos.password, ip_cliente(request))
    _poner_cookie(request, respuesta, usuario, settings)
    return _estado(usuario, empresa, usuario.debe_cambiar_password)


@router.post("/logout")
def logout(respuesta: Response, settings: Config) -> EstadoSesion:
    respuesta.delete_cookie(
        NOMBRE_COOKIE, path="/", secure=settings.cookie_secure, httponly=True, samesite="lax"
    )
    return EstadoSesion(autenticado=False)


@router.get("/sesion")
def sesion(ctx: Contexto) -> EstadoSesion:
    return EstadoSesion(
        autenticado=True,
        usuario=UsuarioSesion(id=ctx.usuario_id, usuario=ctx.usuario, nombre=ctx.nombre, rol=ctx.rol.value),
        empresa=EmpresaSesion(id=ctx.empresa_id, nombre=ctx.empresa_nombre, slug=ctx.empresa_slug),
        debe_cambiar_password=ctx.debe_cambiar_password,
    )


@router.post("/cuenta/password")
def cambiar_password(
    datos: CambioPassword,
    ctx: Contexto,
    request: Request,
    respuesta: Response,
    settings: Config,
    srv: Servicio,
) -> EstadoSesion:
    usuario = srv.cambiar_password(ctx.usuario_id, datos.actual, datos.nueva)
    _poner_cookie(request, respuesta, usuario, settings)  # la sesión actual sigue abierta
    return EstadoSesion(
        autenticado=True,
        usuario=UsuarioSesion.model_validate(usuario),
        empresa=EmpresaSesion(id=ctx.empresa_id, nombre=ctx.empresa_nombre, slug=ctx.empresa_slug),
        debe_cambiar_password=False,
    )


@router.get("/version")
def version() -> dict[str, str]:
    return {"version": version_app()}
