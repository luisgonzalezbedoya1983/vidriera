from __future__ import annotations

import re
from datetime import datetime

from pydantic import Field, field_validator

from app.modules.usuarios.schemas import NuevoUsuarioBase, UsuarioSalida
from app.shared.esquemas import EsquemaEntrada, EsquemaSalida

PATRON_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,58}[a-z0-9])?$")


def validar_slug(v: str) -> str:
    v = v.strip().lower()
    if not PATRON_SLUG.match(v):
        raise ValueError("Use solo letras minúsculas, números y guiones (máximo 60).")
    return v


class EmpresaEntrada(EsquemaEntrada):
    nombre: str = Field(min_length=2, max_length=150)
    slug: str = Field(min_length=1, max_length=60)
    activa: bool = True

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        return validar_slug(v)


class NuevaEmpresa(EsquemaEntrada):
    nombre: str = Field(min_length=2, max_length=150)
    slug: str = Field(min_length=1, max_length=60)
    admin: NuevoUsuarioBase

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        return validar_slug(v)


class EmpresaSalida(EsquemaSalida):
    id: int
    nombre: str
    slug: str
    activa: bool
    creada_en: datetime


class EmpresaConUsuarios(EmpresaSalida):
    usuarios: int


class EmpresaCreada(EsquemaSalida):
    empresa: EmpresaSalida
    admin: UsuarioSalida
    password_temporal: str


class ArchivoSalida(EsquemaSalida):
    tipo: str
    sha256: str
    mime: str
    ancho: int
    alto: int
    actualizado_en: datetime
