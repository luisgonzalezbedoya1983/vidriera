"""Usuarios de la empresa propia (solo administradores)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.dependencias import DbSesion, Hasher
from app.modules.auth.contexto import ContextoAdmin, solo_admin
from app.modules.usuarios.models import Rol
from app.modules.usuarios.schemas import (
    NuevoUsuario,
    PasswordRestablecida,
    UsuarioCreado,
    UsuarioEdicion,
    UsuarioSalida,
)
from app.modules.usuarios.service import UsuariosServicio

router = APIRouter(prefix="/usuarios", tags=["usuarios"], dependencies=[Depends(solo_admin)])


def servicio(db: DbSesion, ctx: ContextoAdmin, contrasenas: Hasher) -> UsuariosServicio:
    return UsuariosServicio(db, ctx.empresa_id, contrasenas)


Servicio = Annotated[UsuariosServicio, Depends(servicio)]


@router.get("")
def listar(srv: Servicio) -> list[UsuarioSalida]:
    return srv.listar()


@router.post("", status_code=status.HTTP_201_CREATED)
def crear(datos: NuevoUsuario, srv: Servicio) -> UsuarioCreado:
    usuario, temporal = srv.crear(datos.usuario, datos.nombre, Rol(datos.rol))
    return UsuarioCreado(usuario=UsuarioSalida.model_validate(usuario), password_temporal=temporal or "")


@router.put("/{usuario_id}")
def actualizar(usuario_id: int, datos: UsuarioEdicion, srv: Servicio, ctx: ContextoAdmin) -> UsuarioSalida:
    return srv.actualizar(usuario_id, datos, actor_id=ctx.usuario_id)


@router.post("/{usuario_id}/restablecer")
def restablecer(usuario_id: int, srv: Servicio, ctx: ContextoAdmin) -> PasswordRestablecida:
    temporal = srv.restablecer_password(usuario_id, puede_tocar_superadmin=ctx.rol == Rol.SUPERADMIN)
    return PasswordRestablecida(password_temporal=temporal)
