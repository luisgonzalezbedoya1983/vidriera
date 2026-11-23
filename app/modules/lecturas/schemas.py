"""Esquemas de la lectura: lo que el modelo debe devolver (salida estructurada) y lo que expone la API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.shared.dinero import pesos_desde_texto
from app.shared.esquemas import EsquemaEntrada, EsquemaSalida, Pesos

Confianza = Literal["alta", "media", "baja"]


# ---------------------------------------------------------------- salida estructurada del modelo
class ItemLeido(BaseModel):
    """Un ítem de la cotización leída."""

    model_config = ConfigDict(extra="ignore")

    detalle: str = Field(
        description="Descripción del producto o servicio SIN medidas ni cantidades. Conserve la referencia "
        "(ref 744, 8025, 7038...), el material, el color y el tipo de vidrio."
    )
    medidas: str = Field(
        description="Medidas y cantidades tal como aparecen, una por línea (por ejemplo '2.90x3.40=1'), "
        "separadas del detalle aunque en el original vengan dentro del texto. Vacío si no hay."
    )
    cantidad: str = Field(description="Cantidad tal como aparece (texto). Vacío si no hay.")
    valor: int | None = Field(
        description="Valor del ítem en pesos colombianos como entero: '1.700.000' es 1700000 (el punto "
        "separa miles). null si no se ve o no se lee con seguridad."
    )
    confianza: Confianza = Field(description="Qué tan seguro está de la lectura de este ítem.")
    nota: str = Field(description="Aclaración corta, por ejemplo 'valor ilegible'. Vacío si no hay.")

    @field_validator("valor", mode="before")
    @classmethod
    def _valor(cls, v: Any) -> int | None:
        return pesos_desde_texto(v) if isinstance(v, str | int) and not isinstance(v, bool) else None


class TotalLeido(BaseModel):
    model_config = ConfigDict(extra="ignore")

    etiqueta: str = Field(
        description="Etiqueta del total tal como aparece, por ejemplo 'TOTAL CON VIDRIO ESPEJO'."
    )
    valor: int | None = Field(description="Valor en pesos como entero, o null si no se lee.")

    @field_validator("valor", mode="before")
    @classmethod
    def _valor(cls, v: Any) -> int | None:
        return pesos_desde_texto(v) if isinstance(v, str | int) and not isinstance(v, bool) else None


class LecturaExtraida(BaseModel):
    """Lo que se lee de una cotización (impresa, a mano, foto o PDF)."""

    model_config = ConfigDict(extra="ignore")

    cliente: str = Field(
        description="Nombre del cliente (después de 'Señor', 'Cliente'...). Vacío si no se ve."
    )
    empresa: str = Field(description="Empresa del cliente si aparece. Vacío si no.")
    fecha: str = Field(description="Fecha tal cual aparece escrita. Vacío si no se ve.")
    emisor: str = Field(description="Proveedor o empresa que emite la cotización, si se ve. Vacío si no.")
    moneda: str = Field(description="Moneda; COP salvo que el documento diga claramente otra.")
    items: list[ItemLeido] = Field(description="Ítems en el orden del documento.")
    totales: list[TotalLeido] = Field(
        description="Totales que aparecen (TOTAL, totales alternativos, subtotales)."
    )
    advertencias: list[str] = Field(
        description="Problemas generales: partes borrosas, cortadas, páginas faltantes."
    )


# ---------------------------------------------------------------- API
class ConfigLecturas(EsquemaSalida):
    habilitada: bool
    motivo: str | None
    max_lado: int
    max_bytes: int
    limite_mensual: int
    usadas_mes: int
    restantes: int


class ExistenteCatalogo(EsquemaSalida):
    id: int
    texto: str
    precio_base: int | None
    ultimo_valor: int | None
    oculto: bool
    ignorado: bool


class ItemConCatalogo(ItemLeido):
    catalogo: ExistenteCatalogo | None = None


class ResultadoLectura(EsquemaSalida):
    cliente: str
    empresa: str
    fecha: str
    emisor: str
    moneda: str
    items: list[ItemConCatalogo]
    totales: list[TotalLeido]
    advertencias: list[str]


class LecturaSalida(EsquemaSalida):
    id: int
    estado: str
    resultado: ResultadoLectura | None
    error: str | None
    error_codigo: str | None
    modelo: str
    tokens_entrada: int | None
    tokens_salida: int | None
    creada_en: datetime
    terminada_en: datetime | None


class LecturaCreada(EsquemaSalida):
    id: int
    estado: str
    restantes: int


class ItemParaCatalogo(EsquemaEntrada):
    detalle: str = Field(min_length=3, max_length=2000)
    precio_base: Pesos | None = None
    actualizar_precio: bool = False  # si ya existe: cambiar su precio base (lo confirma la persona)
    reactivar: bool = False  # si fue eliminado del catálogo: volver a agregarlo (lo confirma la persona)


class AgregarAlCatalogo(EsquemaEntrada):
    items: list[ItemParaCatalogo] = Field(min_length=1, max_length=100)


class ResultadoCatalogo(EsquemaSalida):
    detalle: str
    resultado: Literal["creado", "precio_actualizado", "reactivado", "ya_existe", "ignorado"]
    producto_id: int | None
