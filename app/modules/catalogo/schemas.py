from __future__ import annotations

from datetime import datetime

from pydantic import Field, field_validator

from app.shared.esquemas import EsquemaEntrada, EsquemaSalida, Pesos

MAX_TEXTO = 6000  # entra el detalle completo; se guarda sin medidas


class ProductoEntrada(EsquemaEntrada):
    texto: str = Field(min_length=3, max_length=MAX_TEXTO)
    ultimo_valor: Pesos | None = None
    precio_base: Pesos | None = None
    favorito: bool = False
    oculto: bool = False

    @field_validator("texto")
    @classmethod
    def _sin_vacio(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Escriba al menos 3 caracteres.")
        return v


class ProductoSalida(EsquemaSalida):
    id: int
    texto: str
    veces_usado: int
    ultimo_uso: datetime | None
    ultimo_valor: int | None
    precio_base: int | None
    favorito: bool
    oculto: bool
    origen: str
    lectura_id: int | None
    creado: datetime
    actualizado: datetime


class UsoProducto(EsquemaEntrada):
    """Lo que el catálogo aprende de un ítem: solo el detalle (sin medidas) y el valor UNITARIO."""

    texto: str
    valor: int | None = None
