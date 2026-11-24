"""Esquemas de la lectura: lo que el modelo debe devolver (salida estructurada) y lo que expone la API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.shared.dinero import pesos_desde_texto
from app.shared.esquemas import EsquemaEntrada, EsquemaSalida, Pesos

Confianza = Literal["alta", "media", "baja"]
TipoDocumento = Literal["cotizacion", "factura", "remision", "cuenta_de_cobro", "otro"]

# Compatibilidad: las lecturas guardadas antes de la 0.4.0 no tienen los campos nuevos; por eso todos los
# campos nuevos tienen valor por defecto (la salida estructurada igual los pide todos al modelo).


def _pesos(v: Any) -> int | None:
    return pesos_desde_texto(v) if isinstance(v, str | int) and not isinstance(v, bool) else None


def _numero(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        return float(v) if v >= 0 else None
    if isinstance(v, str):
        t = v.strip().replace(",", ".")
        try:
            n = float(t)
        except ValueError:
            return None
        return n if n >= 0 else None
    return None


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
    cantidad: str = Field(
        description="Cantidad tal como aparece (texto), por ejemplo '2 und'. Vacío si no hay."
    )
    cantidad_numero: float | None = Field(
        default=None,
        description="La cantidad como número (2 und -> 2; 3 pzas -> 3). null si no es un número claro.",
    )
    valor_unitario: int | None = Field(
        default=None,
        description="Valor unitario (columna V. unitario, o 'c/u') en pesos como entero. null si no "
        "aparece o no se lee.",
    )
    valor: int | None = Field(
        description="Valor TOTAL de la línea en pesos colombianos como entero: '1.700.000' es 1700000 (el "
        "punto separa miles). null si no se ve o no se lee con seguridad. No lo calcule: cópielo."
    )
    confianza: Confianza = Field(description="Qué tan seguro está de la lectura de este ítem.")
    nota: str = Field(description="Aclaración corta, por ejemplo 'valor ilegible'. Vacío si no hay.")

    @field_validator("valor", "valor_unitario", mode="before")
    @classmethod
    def _valor(cls, v: Any) -> int | None:
        return _pesos(v)

    @field_validator("cantidad_numero", mode="before")
    @classmethod
    def _cantidad(cls, v: Any) -> float | None:
        return _numero(v)


class TotalLeido(BaseModel):
    model_config = ConfigDict(extra="ignore")

    etiqueta: str = Field(
        description="Etiqueta del total tal como aparece, por ejemplo 'TOTAL CON VIDRIO ESPEJO'."
    )
    valor: int | None = Field(description="Valor en pesos como entero, o null si no se lee.")

    @field_validator("valor", mode="before")
    @classmethod
    def _valor(cls, v: Any) -> int | None:
        return _pesos(v)


class IvaLeido(BaseModel):
    model_config = ConfigDict(extra="ignore")

    valor: int | None = Field(description="Valor del IVA en pesos como entero, o null si no se lee.")
    porcentaje: float | None = Field(description="Porcentaje del IVA si se ve (19 para 19 %), o null.")

    @field_validator("valor", mode="before")
    @classmethod
    def _valor(cls, v: Any) -> int | None:
        return _pesos(v)

    @field_validator("porcentaje", mode="before")
    @classmethod
    def _porcentaje(cls, v: Any) -> float | None:
        n = _numero(v.replace("%", "") if isinstance(v, str) else v)
        return n if n is not None and n <= 100 else None


class LecturaExtraida(BaseModel):
    """Lo que se lee de una cotización o factura (impresa, a mano, foto o PDF)."""

    model_config = ConfigDict(extra="ignore")

    tipo_documento: TipoDocumento = Field(
        default="otro", description="Qué documento es: cotizacion, factura, remision, cuenta_de_cobro u otro."
    )
    numero_documento: str = Field(
        default="", description="Número del documento si se ve (N° 0123). Vacío si no."
    )

    cliente: str = Field(
        description="Nombre del cliente (después de 'Señor', 'Cliente'...). Vacío si no se ve."
    )
    empresa: str = Field(description="Empresa del cliente si aparece. Vacío si no.")
    cedula_nit: str = Field(default="", description="Cédula o NIT del cliente si aparece. Vacío si no.")
    ciudad: str = Field(default="", description="Ciudad del documento o del cliente si aparece. Vacío si no.")
    proyecto: str = Field(default="", description="Proyecto u obra si aparece. Vacío si no.")
    fecha: str = Field(description="Fecha tal cual aparece escrita. Vacío si no se ve.")
    fecha_iso: str | None = Field(
        default=None,
        description="La fecha como AAAA-MM-DD, leyendo día/mes/año (formato colombiano): '12/11/26' es "
        "2026-11-12. null si no hay fecha o si no se ve el año (explíquelo en advertencias).",
    )
    emisor: str = Field(description="Proveedor o empresa que emite la cotización, si se ve. Vacío si no.")
    moneda: str = Field(description="Moneda; COP salvo que el documento diga claramente otra.")
    items: list[ItemLeido] = Field(description="Ítems en el orden del documento.")
    subtotal: int | None = Field(default=None, description="SUBTOTAL impreso, en pesos. null si no aparece.")
    iva: IvaLeido | None = Field(default=None, description="IVA si aparece; null si no.")
    descuento: int | None = Field(
        default=None, description="Descuento impreso, en pesos. null si no aparece."
    )
    total: int | None = Field(default=None, description="TOTAL a secas, en pesos. null si no aparece.")
    totales: list[TotalLeido] = Field(
        description="Totales de opciones con etiqueta propia, todos (por ejemplo TOTAL VIDRIO TRANSPARENTE y "
        "TOTAL CON VIDRIO ESPEJO). No repita aquí "
        "subtotal, IVA, descuento ni el total final."
    )
    condiciones: list[str] = Field(
        default_factory=list,
        description="Condiciones comerciales, una por elemento (validez, tiempo de entrega, forma de pago, "
        "anticipo, garantía, instalación). Van aquí, NO en advertencias.",
    )
    advertencias: list[str] = Field(
        description="SOLO problemas de lectura: partes borrosas, cortadas, tachones, páginas faltantes."
    )

    @field_validator("subtotal", "descuento", "total", mode="before")
    @classmethod
    def _valor(cls, v: Any) -> int | None:
        return _pesos(v)

    @field_validator("fecha_iso", mode="before")
    @classmethod
    def _fecha(cls, v: Any) -> str | None:
        if not isinstance(v, str):
            return None
        try:
            return date.fromisoformat(v.strip()).isoformat()
        except ValueError:
            return None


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


class ResultadoLectura(LecturaExtraida):
    items: list[ItemConCatalogo]  # type: ignore[assignment]


class LecturaSalida(EsquemaSalida):
    id: int
    estado: str
    resultado: ResultadoLectura | None
    error: str | None
    error_codigo: str | None
    modelo: str
    tokens_entrada: int | None
    tokens_salida: int | None
    cotizacion_id: int | None
    creada_en: datetime
    terminada_en: datetime | None


class LecturaCreada(EsquemaSalida):
    id: int
    estado: str
    restantes: int


class ItemParaCatalogo(EsquemaEntrada):
    detalle: str = Field(min_length=3, max_length=6000)
    precio_base: Pesos | None = None
    actualizar_precio: bool = False  # si ya existe: cambiar su precio base (lo confirma la persona)
    reactivar: bool = False  # si fue eliminado del catálogo: volver a agregarlo (lo confirma la persona)


class AgregarAlCatalogo(EsquemaEntrada):
    items: list[ItemParaCatalogo] = Field(min_length=1, max_length=100)


class ResultadoCatalogo(EsquemaSalida):
    detalle: str
    resultado: Literal["creado", "precio_actualizado", "reactivado", "ya_existe", "ignorado", "sin_texto"]
    producto_id: int | None
