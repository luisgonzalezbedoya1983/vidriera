from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any

from pydantic import Field, computed_field, field_validator, model_validator

from app.modules.configuracion.schemas import CLAVES_TEXTOS, PlantillaPdf
from app.modules.cotizaciones.calculos import subtotal, total_mostrado, total_principal
from app.shared.dinero import MAXIMO_PESOS, formatear_pesos
from app.shared.esquemas import Cantidad, EsquemaEntrada, EsquemaSalida, Pesos

MAX_ITEMS = 100
MAX_DETALLE = 6000
MAX_TOTALES_EXTRA = 6
MAX_TEXTO_PERSONALIZADO = 300


class ItemEntrada(EsquemaEntrada):
    """El subtotal lo calcula siempre el servidor: no se acepta del cliente."""

    # 6000: cabe lo que antes eran detalle (2000) + medidas (3000), que la migración 0006 unió.
    detalle: str = Field(default="", max_length=MAX_DETALLE)
    cantidad: Cantidad = 1
    valor_unitario: Pesos | None = None

    @model_validator(mode="after")
    def _subtotal_maximo(self) -> ItemEntrada:
        if (subtotal(self.cantidad, self.valor_unitario) or 0) > MAXIMO_PESOS:
            raise ValueError(f"El subtotal de un ítem no puede pasar de {formatear_pesos(MAXIMO_PESOS)}.")
        return self


class TotalExtraEntrada(EsquemaEntrada):
    etiqueta: str = Field(min_length=1, max_length=120)
    valor: Pesos
    antes_del_total: Annotated[bool, Field(strict=True)] = False

    @field_validator("etiqueta")
    @classmethod
    def _etiqueta(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Escriba la etiqueta del total alternativo.")
        return v


class CotizacionEntrada(EsquemaEntrada):
    cliente: str = Field(default="", max_length=150)
    empresa: str = Field(default="", max_length=150)
    cedula: str = Field(default="", max_length=30)
    proyecto: str = Field(default="", max_length=120)
    ciudad: str = Field(default="", max_length=80)
    fecha: date | None = None
    intro: str = Field(default="", max_length=500)
    condiciones: str = Field(default="", max_length=3000)
    items: list[ItemEntrada] = Field(default_factory=list, max_length=MAX_ITEMS)
    total_manual: Pesos | None = None
    mostrar_total: bool = True
    totales_extra: list[TotalExtraEntrada] = Field(default_factory=list, max_length=MAX_TOTALES_EXTRA)
    plantilla_pdf: PlantillaPdf | None = None
    dias_validez: int | None = Field(default=None, ge=1, le=365)
    textos: dict[str, str] = Field(default_factory=dict, max_length=len(CLAVES_TEXTOS))
    lectura_id: int | None = Field(default=None, ge=1, description="Lectura (foto o PDF) de la que salió")

    @field_validator("textos")
    @classmethod
    def _textos(cls, v: dict[str, str]) -> dict[str, str]:
        desconocidas = sorted(set(v) - CLAVES_TEXTOS)
        if desconocidas:
            raise ValueError(f"Textos desconocidos: {', '.join(desconocidas)}.")
        for clave, texto in v.items():
            if len(texto) > MAX_TEXTO_PERSONALIZADO:
                raise ValueError(f"El texto '{clave}' supera {MAX_TEXTO_PERSONALIZADO} caracteres.")
        return dict(v)

    @model_validator(mode="after")
    def _algun_total(self) -> CotizacionEntrada:
        if not self.mostrar_total and all(t.antes_del_total for t in self.totales_extra):
            raise ValueError("Si oculta la fila TOTAL, agregue al menos un total alternativo.")
        return self


class CotizacionActualizacion(CotizacionEntrada):
    version: int = Field(ge=1, description="Versión que se editó (concurrencia optimista)")


class ItemSalida(EsquemaSalida):
    detalle: str
    cantidad: int
    valor_unitario: int | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def subtotal(self) -> int | None:
        return subtotal(self.cantidad, self.valor_unitario)


class TotalExtraSalida(EsquemaSalida):
    etiqueta: str
    valor: int
    antes_del_total: bool


class CotizacionSalida(EsquemaSalida):
    id: int
    numero: int
    cliente: str
    empresa: str
    cedula: str
    proyecto: str
    ciudad: str
    fecha: date | None
    intro: str
    condiciones: str
    items: list[ItemSalida]
    total_manual: int | None
    mostrar_total: bool
    totales_extra: list[TotalExtraSalida]
    plantilla_pdf: str | None
    dias_validez: int | None
    textos: dict[str, str]
    lectura_id: int | None
    envios: int
    version: int
    creada: datetime
    actualizada: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def numero_texto(self) -> str:
        return f"{self.numero:03d}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total(self) -> int:
        return total_principal(self.total_manual, self.items)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_mostrado(self) -> int:
        return total_mostrado(self.total, self.mostrar_total, self.totales_extra)


class CotizacionResumen(EsquemaSalida):
    id: int
    numero: int
    numero_texto: str
    cliente: str
    empresa: str
    cedula: str
    proyecto: str
    fecha: date | None
    total_mostrado: int
    envios: int
    actualizada: datetime


class VersionResumen(EsquemaSalida):
    id: int
    numero: int
    plantilla: str
    total: int
    creada_en: datetime


class VersionDetalle(VersionResumen):
    cotizacion_id: int
    snapshot: dict[str, Any]
