from __future__ import annotations

from pydantic import Field

from app.shared.esquemas import EsquemaEntrada, EsquemaSalida


class LoginEntrada(EsquemaEntrada):
    usuario: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


class CambioPassword(EsquemaEntrada):
    actual: str = Field(min_length=1, max_length=200)
    nueva: str = Field(min_length=1, max_length=200)


class UsuarioSesion(EsquemaSalida):
    id: int
    usuario: str
    nombre: str
    rol: str


class EmpresaSesion(EsquemaSalida):
    id: int
    nombre: str
    slug: str


class EstadoSesion(EsquemaSalida):
    autenticado: bool
    usuario: UsuarioSesion | None = None
    empresa: EmpresaSesion | None = None
    debe_cambiar_password: bool = False
