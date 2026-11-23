from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from app.shared.esquemas import EsquemaEntrada, EsquemaSalida

PATRON_USUARIO = re.compile(r"^[a-z0-9][a-z0-9._-]{2,59}$")
MIN_PASSWORD = 10

RolEmpresa = Literal["admin", "vendedor"]


def normalizar_usuario(v: str) -> str:
    v = v.strip().lower()
    if not PATRON_USUARIO.match(v):
        raise ValueError("Usuario de 3 a 60 caracteres: letras, números, punto, guion o guion bajo.")
    return v


class NuevoUsuarioBase(EsquemaEntrada):
    usuario: str = Field(min_length=3, max_length=60)
    nombre: str = Field(min_length=1, max_length=120)

    @field_validator("usuario")
    @classmethod
    def _usuario(cls, v: str) -> str:
        return normalizar_usuario(v)


class NuevoUsuario(NuevoUsuarioBase):
    rol: RolEmpresa = "vendedor"


class UsuarioEdicion(EsquemaEntrada):
    nombre: str = Field(min_length=1, max_length=120)
    rol: RolEmpresa
    activo: bool


class UsuarioSalida(EsquemaSalida):
    id: int
    usuario: str
    nombre: str
    rol: str
    activo: bool
    debe_cambiar_password: bool
    ultimo_ingreso: datetime | None
    creado_en: datetime


class UsuarioCreado(EsquemaSalida):
    usuario: UsuarioSalida
    password_temporal: str  # se muestra UNA sola vez


class PasswordRestablecida(EsquemaSalida):
    password_temporal: str
