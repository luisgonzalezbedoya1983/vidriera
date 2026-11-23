from __future__ import annotations

from pydantic import Field

from app.shared.esquemas import EsquemaEntrada


class LoginEntrada(EsquemaEntrada):
    password: str = Field(min_length=1, max_length=200)


class EstadoSesion(EsquemaEntrada):
    autenticado: bool
