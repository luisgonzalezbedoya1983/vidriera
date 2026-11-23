"""Puerto y adaptadores para leer cotizaciones desde una imagen o un PDF.

- `ExtractorCotizaciones` (puerto): lo que el servicio necesita.
- `ExtractorClaude`: implementación con el SDK oficial de Anthropic (salida estructurada con Pydantic).
- `ExtractorFalso`: determinista, sin red (pruebas y desarrollo sin clave).

Cambiar de modelo es configuración (`LECTURA_MODELO`); el fallback del lado del servidor ante rechazos solo
se agrega para los modelos que lo admiten (`MODELOS_CON_FALLBACK`). Claude Haiku 5.5 no lo admite.
"""

from __future__ import annotations

import base64
import hashlib
import logging
from dataclasses import dataclass
from typing import Any, Protocol

import anthropic
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errores import ErrorDominio
from app.modules.lecturas.archivos import TIPO_PDF
from app.modules.lecturas.schemas import ItemLeido, LecturaExtraida, TotalLeido

log = logging.getLogger(__name__)

MODELOS_CON_FALLBACK = frozenset({"claude-sonnet-5-5", "claude-opus-5-5"})
BETA_FALLBACK = "server-side-fallback-2026-07-01"

# Fijo (sin fechas ni datos variables) para que se pueda guardar en caché.
PROMPT_SISTEMA = """Usted lee cotizaciones de vidrierías y carpinterías de aluminio de Colombia a partir de \
fotos o PDF (impresas, escaneadas o escritas a mano) y devuelve sus datos de forma estructurada.

Reglas:
1. Lea letra manuscrita con cuidado. Si una palabra o un número no se puede leer con seguridad, no lo adivine:
   deje el valor en null (o el texto vacío) y explíquelo en `nota` con confianza "baja".
2. NUNCA invente valores, ítems ni medidas que no estén en el documento.
3. Valores en pesos colombianos: el punto separa los miles y la coma los decimales. "$1.700.000" es 1700000,
   "2.650.000,00" es 2650000, "650 mil" es 650000, "7 millones" es 7000000. Devuelva enteros, sin decimales.
4. Separe el DETALLE de las MEDIDAS: en `detalle` va la descripción del producto sin medidas ni cantidades;
   en `medidas` van las medidas y cantidades tal como aparecen, una por línea, aunque en el original estén
   dentro del texto (por ejemplo "Ventana en escuadra de 267x 48.6 alto 139 en aluminio ref 744" tiene
   detalle "Ventana en escuadra en aluminio ref 744" y medidas "267x 48.6 alto 139").
5. Conserve en el detalle la referencia del producto (ref 744, 8025, 7038, 1101...), el material, el color,
   el tipo y espesor del vidrio y los accesorios.
6. Las tablas pueden tener filas partidas en varias líneas o entre páginas: junte cada ítem completo.
7. Ignore firmas, sellos, logos, encabezados decorativos y datos de contacto del emisor (salvo su nombre en
   `emisor`).
8. Copie los totales con su etiqueta (TOTAL, TOTAL CON VIDRIO ESPEJO, SUBTOTAL, IVA...).
9. Si el documento no parece una cotización, devuelva listas vacías y explíquelo en `advertencias`.
10. Escriba en español, respetando el texto original (no corrija la ortografía de referencias ni nombres)."""

INSTRUCCION = "Lea esta cotización y devuelva sus datos según el esquema."


@dataclass(frozen=True)
class UsoApi:
    modelo: str
    tokens_entrada: int | None
    tokens_salida: int | None
    request_id: str | None


@dataclass(frozen=True)
class Extraccion:
    datos: LecturaExtraida
    uso: UsoApi


# Fallas que no son del usuario ni de su archivo: no descuentan del límite mensual de la empresa.
CODIGO_LIMITE_CUENTA = "lectura_limite_cuenta"
CODIGOS_QUE_NO_CUENTAN = frozenset({CODIGO_LIMITE_CUENTA})


class ErrorLectura(ErrorDominio):
    """Falla al leer (se guarda en la lectura con su código; el mensaje es para la persona)."""

    estado = 502
    codigo = "lectura_fallida"

    def __init__(self, mensaje: str, *, codigo: str, uso: UsoApi | None = None) -> None:
        super().__init__(mensaje, codigo=codigo)
        self.uso = uso


class ExtractorCotizaciones(Protocol):
    @property
    def modelo(self) -> str: ...

    def extraer(self, archivo: bytes, mime: str) -> Extraccion: ...


# ---------------------------------------------------------------- falso (determinista)
class ExtractorFalso:
    """Devuelve siempre la misma lectura de ejemplo (con datos inventados). No usa la red."""

    modelo = "falso"

    def extraer(self, archivo: bytes, mime: str) -> Extraccion:
        huella = hashlib.sha256(archivo).hexdigest()[:8]
        datos = LecturaExtraida(
            cliente="Cliente de ejemplo",
            empresa="Constructora Ejemplo S.A.S.",
            fecha="12 Nov 2026",
            emisor="Vidriería de ejemplo",
            moneda="COP",
            items=[
                ItemLeido(
                    detalle="Ventana corrediza en aluminio ref 5020 color negro, vidrio laminado 3+3",
                    medidas="1.20x1.50=2\n0.80x1.00=1",
                    cantidad="1",
                    valor=1_700_000,
                    confianza="alta",
                    nota="",
                ),
                ItemLeido(
                    detalle="Puertas mesón en marco aluminio y acrílico",
                    medidas="220x 73",
                    cantidad="1",
                    valor=None,
                    confianza="baja",
                    nota="valor ilegible",
                ),
            ],
            totales=[TotalLeido(etiqueta="TOTAL VIDRIO TRANSPARENTE", valor=7_000_000)],
            advertencias=[f"Lectura de prueba ({mime}, huella {huella})."],
        )
        return Extraccion(datos=datos, uso=UsoApi(self.modelo, 0, 0, f"falso-{huella}"))


# ---------------------------------------------------------------- Claude
class ExtractorClaude:
    """Lee con Claude. Usa el tiempo de espera y los reintentos del cliente del SDK (sin reintentos
    propios)."""

    def __init__(self, cliente: Any, *, modelo: str, effort: str, max_tokens: int) -> None:
        self._cliente = cliente
        self._modelo = modelo
        self._effort = effort
        self._max_tokens = max_tokens
        # Esquema JSON que acepta la salida estructurada (el mismo que usaría messages.parse()).
        self._esquema = anthropic.transform_schema(LecturaExtraida)

    @property
    def modelo(self) -> str:
        return self._modelo

    @staticmethod
    def _bloque_archivo(archivo: bytes, mime: str) -> dict[str, Any]:
        datos = base64.standard_b64encode(archivo).decode("ascii")
        if mime == TIPO_PDF:
            return {"type": "document", "source": {"type": "base64", "media_type": TIPO_PDF, "data": datos}}
        return {"type": "image", "source": {"type": "base64", "media_type": mime, "data": datos}}

    def _peticion(self, archivo: bytes, mime: str) -> dict[str, Any]:
        return {
            "model": self._modelo,
            "max_tokens": self._max_tokens,
            "system": PROMPT_SISTEMA,
            # Sin `thinking`: el modelo piensa de forma adaptativa; la profundidad se controla con effort.
            "output_config": {
                "effort": self._effort,
                "format": {"type": "json_schema", "schema": self._esquema},
            },
            "messages": [
                {
                    "role": "user",
                    # La imagen o el documento va ANTES de la instrucción.
                    "content": [self._bloque_archivo(archivo, mime), {"type": "text", "text": INSTRUCCION}],
                }
            ],
        }

    def _llamar(self, peticion: dict[str, Any]) -> Any:
        if self._modelo in MODELOS_CON_FALLBACK:
            # Fallback del lado del servidor ante un rechazo (solo modelos que lo admiten; nunca Haiku).
            return self._cliente.beta.messages.create(**peticion, betas=[BETA_FALLBACK], fallbacks="default")
        return self._cliente.messages.create(**peticion)

    def extraer(self, archivo: bytes, mime: str) -> Extraccion:
        try:
            respuesta = self._llamar(self._peticion(archivo, mime))
        except anthropic.RateLimitError as exc:
            raise ErrorLectura(
                "El servicio de lectura está ocupado. Intente de nuevo en unos minutos.",
                codigo="lectura_ocupada",
            ) from exc
        except anthropic.BadRequestError as exc:
            log.warning(
                "Lectura rechazada por la API (400): %s %s", getattr(exc, "request_id", None), exc.message
            )
            if "usage limit" in exc.message.lower():
                # Límite de gasto de la cuenta de Anthropic: no es culpa del archivo ni de quien lo sube.
                raise ErrorLectura(
                    "La lectura de fotos está en pausa: la cuenta del servicio de IA llegó a su límite de "
                    "gasto. Avise al administrador de la plataforma.",
                    codigo=CODIGO_LIMITE_CUENTA,
                ) from exc
            raise ErrorLectura(
                "El archivo no se pudo procesar. Pruebe con otra foto o un PDF más pequeño.",
                codigo="lectura_invalida",
            ) from exc
        except anthropic.APIStatusError as exc:
            log.warning(
                "Error de la API de lectura (%s): %s", exc.status_code, getattr(exc, "request_id", None)
            )
            raise ErrorLectura(
                "El servicio de lectura no respondió bien. Intente de nuevo más tarde.",
                codigo="lectura_error_api",
            ) from exc
        except anthropic.APIConnectionError as exc:  # incluye APITimeoutError
            raise ErrorLectura(
                "No se pudo conectar con el servicio de lectura. Revise la conexión e intente de nuevo.",
                codigo="lectura_sin_conexion",
            ) from exc

        usage = getattr(respuesta, "usage", None)
        uso = UsoApi(
            modelo=str(getattr(respuesta, "model", None) or self._modelo),
            tokens_entrada=getattr(usage, "input_tokens", None),
            tokens_salida=getattr(usage, "output_tokens", None),
            request_id=getattr(respuesta, "_request_id", None),
        )
        log.info(
            "Lectura: modelo=%s tokens_entrada=%s tokens_salida=%s request_id=%s stop_reason=%s",
            uso.modelo,
            uso.tokens_entrada,
            uso.tokens_salida,
            uso.request_id,
            respuesta.stop_reason,
        )
        # Siempre revisar stop_reason antes de leer el contenido.
        if respuesta.stop_reason == "refusal":
            raise ErrorLectura(
                "No se pudo leer esta imagen. Pruebe con otra foto de la cotización.",
                codigo="lectura_rechazada",
                uso=uso,
            )
        if respuesta.stop_reason == "max_tokens":
            raise ErrorLectura(
                "La cotización es demasiado larga para leerla de una vez. Divídala en partes (por páginas).",
                codigo="lectura_incompleta",
                uso=uso,
            )
        texto = "".join(b.text for b in respuesta.content if getattr(b, "type", None) == "text")
        try:
            datos = LecturaExtraida.model_validate_json(texto)
        except ValidationError as exc:
            raise ErrorLectura(
                "La lectura no salió completa. Intente de nuevo.", codigo="lectura_ilegible", uso=uso
            ) from exc
        return Extraccion(datos=datos, uso=uso)


def crear_extractor(settings: Settings) -> ExtractorCotizaciones | None:
    """None = función deshabilitada (no hay clave de API)."""
    if settings.lectura_extractor == "falso":
        return ExtractorFalso()
    clave = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else ""
    if not clave:
        return None
    cliente = anthropic.Anthropic(
        api_key=clave, timeout=settings.lectura_timeout_segundos, max_retries=settings.lectura_max_reintentos
    )
    return ExtractorClaude(
        cliente,
        modelo=settings.lectura_modelo,
        effort=settings.lectura_effort,
        max_tokens=settings.lectura_max_tokens,
    )
