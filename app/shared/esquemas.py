"""Bases para los esquemas Pydantic de entrada y salida."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.shared.dinero import MAXIMO_PESOS


class EsquemaEntrada(BaseModel):
    """Entrada de la API: estricta, rechaza campos desconocidos."""

    model_config = ConfigDict(extra="forbid", str_max_length=10_000)


class EsquemaSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# Pesos: entero estricto (no acepta "123" ni 12.5), sin negativos.
Pesos = Annotated[int, Field(strict=True, ge=0, le=MAXIMO_PESOS)]
