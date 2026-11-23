"""Respuesta paginada genérica."""

from __future__ import annotations

from pydantic import BaseModel


class Pagina[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int
