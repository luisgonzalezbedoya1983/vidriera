"""Datos fijos del negocio y textos del PDF.

Agregar un texto nuevo al PDF = agregar un campo a `TextosPdf` (con su valor por defecto y su título)
y usarlo en la plantilla de `public/js/pdf/`. La pantalla de ajustes y la sección
"Personalizar textos de esta cotización" lo muestran solas (GET /api/config/esquema).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from app.shared.esquemas import EsquemaEntrada

PlantillaPdf = Literal["clasica", "profesional"]
PLANTILLAS_PDF: tuple[str, ...] = ("clasica", "profesional")

CONDICIONES_ESTANDAR = (
    "*Cotización valida por 15 días hábiles.\n"
    "*Tiempo entrega 20 dias habiles\n"
    "*Modalidad 50% anticipo y 50% a la entrega del servicio.\n"
    "*incluido servicio de instalación."
)
CONDICIONES_RAPIDA = (
    "*Cotización valida por 8 días hábiles.\n"
    "*Modalidad 50% anticipo y 50% a la entrega del servicio.\n"
    "*incluido servicio de instalación."
)


def _texto(defecto: str, titulo: str, grupo: str = "ambas", maximo: int = 120) -> Any:
    return Field(default=defecto, max_length=maximo, title=titulo, json_schema_extra={"grupo": grupo})


class TextosPdf(EsquemaEntrada):
    """Textos fijos que imprime el PDF. Cada cotización puede sobrescribir cualquiera."""

    senor: str = _texto("SEÑOR:", "Antes del nombre del cliente")
    cc_nit: str = _texto("C.C./NIT:", "Antes de la cédula o NIT")
    col_detalle: str = _texto("Detalle", "Encabezado de la columna de detalle")
    col_cantidad: str = _texto("Cantidad", "Encabezado de la columna de cantidad")
    col_total: str = _texto("Total", "Encabezado de la columna de valor")
    total: str = _texto("TOTAL", "Etiqueta de la fila de total")
    cargo: str = _texto("REPRESENTANTE LEGAL", "Cargo de quien firma")
    nombre: str = _texto("MAURICIO GONZALEZ", "Nombre de quien firma")
    tel: str = _texto("TEL:", "Antes del teléfono de quien firma")
    telefono: str = _texto("3207380648", "Teléfono de quien firma", maximo=40)
    titulo: str = _texto("COTIZACIÓN", "Título del documento", "profesional")
    numero: str = _texto("N°", "Antes del número de cotización", "profesional")
    fecha: str = _texto("Fecha:", "Antes de la fecha", "profesional")
    valida_hasta: str = _texto("Válida hasta:", "Antes de la fecha de vencimiento", "profesional")
    empresa: str = _texto("EMPRESA:", "Antes del nombre de la empresa", "profesional")
    proyecto: str = _texto("PROYECTO:", "Antes del nombre del proyecto", "profesional")
    col_item: str = _texto("#", "Encabezado de la columna de número de ítem", "profesional")
    condiciones: str = _texto("CONDICIONES", "Título de las condiciones", "profesional")
    nit_negocio: str = _texto("NIT", "Antes del NIT del negocio", "profesional")
    pagina: str = _texto(
        "Página {n} de {t}", "Numeración de páginas ({n} = página, {t} = total)", "profesional"
    )


CLAVES_TEXTOS: frozenset[str] = frozenset(TextosPdf.model_fields)


class DatosNegocio(EsquemaEntrada):
    """Encabezado de la plantilla profesional. Lo que esté vacío no se imprime."""

    nombre: str = Field(default="Aluvidrios del Eje", max_length=120)
    nit: str = Field(default="", max_length=40)
    direccion: str = Field(default="", max_length=160)
    telefono: str = Field(default="", max_length=60)
    correo: str = Field(default="", max_length=120)


class PlantillaCondiciones(EsquemaEntrada):
    nombre: str = Field(min_length=1, max_length=60)
    texto: str = Field(max_length=3000)
    dias_validez: int | None = Field(default=None, ge=1, le=365)


def _plantillas_iniciales() -> list[PlantillaCondiciones]:
    return [
        PlantillaCondiciones(nombre="Estándar 15 días", texto=CONDICIONES_ESTANDAR, dias_validez=15),
        PlantillaCondiciones(nombre="Rápida 8 días", texto=CONDICIONES_RAPIDA, dias_validez=8),
    ]


class ConfiguracionNegocio(EsquemaEntrada):
    """Datos fijos del negocio (PUT /api/config recibe el objeto completo)."""

    ciudad: str = Field(default="Pereira", max_length=80)
    intro: str = Field(default="A Continuación, el detallado del servicio solicitado:", max_length=500)
    condiciones: str = Field(default=CONDICIONES_ESTANDAR, max_length=3000)
    firma: bool = True
    plantilla_pdf: PlantillaPdf = "clasica"
    dias_validez: int = Field(default=15, ge=1, le=365)
    negocio: DatosNegocio = Field(default_factory=DatosNegocio)
    textos: TextosPdf = Field(default_factory=TextosPdf)
    plantillas_condiciones: list[PlantillaCondiciones] = Field(
        default_factory=_plantillas_iniciales, max_length=20
    )


class CampoTexto(EsquemaEntrada):
    clave: str
    etiqueta: str
    por_defecto: str
    grupo: str
    maximo: int


def esquema_textos() -> list[CampoTexto]:
    campos = []
    for clave, info in TextosPdf.model_fields.items():
        extra = info.json_schema_extra if isinstance(info.json_schema_extra, dict) else {}
        maximo = next((m.max_length for m in info.metadata if hasattr(m, "max_length")), 120)
        campos.append(
            CampoTexto(
                clave=clave,
                etiqueta=info.title or clave,
                por_defecto=str(info.default),
                grupo=str(extra.get("grupo", "ambas")),
                maximo=int(maximo or 120),
            )
        )
    return campos
