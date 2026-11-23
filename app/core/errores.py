"""Errores de dominio y su traducción a respuestas HTTP (en un solo lugar).

Los servicios lanzan `ErrorDominio` y sus subclases; nunca construyen respuestas HTTP.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger(__name__)


class ErrorDominio(Exception):
    estado = 400
    codigo = "solicitud_invalida"

    def __init__(self, mensaje: str, *, codigo: str | None = None) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje
        if codigo:
            self.codigo = codigo


class NoEncontrado(ErrorDominio):
    estado = 404
    codigo = "no_encontrado"


class Conflicto(ErrorDominio):
    estado = 409
    codigo = "conflicto"


class DatosInvalidos(ErrorDominio):
    estado = 422
    codigo = "datos_invalidos"


class NoAutenticado(ErrorDominio):
    estado = 401
    codigo = "no_autenticado"


class Prohibido(ErrorDominio):
    estado = 403
    codigo = "prohibido"


class DemasiadosIntentos(ErrorDominio):
    estado = 429
    codigo = "demasiados_intentos"

    def __init__(self, mensaje: str, *, reintentar_en: int) -> None:
        super().__init__(mensaje)
        self.reintentar_en = reintentar_en


def cuerpo_error(codigo: str, mensaje: str, **extra: Any) -> dict[str, Any]:
    return {"error": {"codigo": codigo, "mensaje": mensaje, **extra}}


MENSAJES_HTTP = {
    400: "La solicitud no es válida.",
    401: "Debe iniciar sesión.",
    403: "No tiene permiso para esta acción.",
    404: "No encontrado.",
    405: "Método no permitido.",
    413: "La información enviada es demasiado grande.",
    415: "Formato de datos no soportado.",
    429: "Demasiadas solicitudes. Espere un momento.",
}


def _mensaje_campo(error: dict[str, Any]) -> str:
    tipo = error.get("type", "")
    ctx = error.get("ctx") or {}
    traducciones: dict[str, str] = {
        "missing": "Este campo es obligatorio.",
        "extra_forbidden": "Este campo no está permitido.",
        "string_type": "Debe ser un texto.",
        "string_too_long": "Máximo {max_length} caracteres.",
        "string_too_short": "Mínimo {min_length} caracteres.",
        "too_long": "Máximo {max_length} elementos.",
        "too_short": "Mínimo {min_length} elementos.",
        "int_type": "Debe ser un número entero.",
        "int_parsing": "Debe ser un número entero.",
        "int_from_float": "Debe ser un número entero, sin decimales.",
        "less_than_equal": "Debe ser menor o igual a {le}.",
        "greater_than_equal": "Debe ser mayor o igual a {ge}.",
        "bool_type": "Debe ser verdadero o falso.",
        "bool_parsing": "Debe ser verdadero o falso.",
        "date_type": "Fecha no válida (use AAAA-MM-DD).",
        "date_parsing": "Fecha no válida (use AAAA-MM-DD).",
        "date_from_datetime_parsing": "Fecha no válida (use AAAA-MM-DD).",
        "literal_error": "Valor no permitido. Opciones: {expected}.",
        "list_type": "Debe ser una lista.",
        "dict_type": "Debe ser un objeto.",
        "model_type": "Debe ser un objeto.",
        "json_invalid": "El JSON enviado no es válido.",
    }
    if tipo == "value_error":
        return str(ctx.get("error") or error.get("msg", "Valor no válido."))
    plantilla = traducciones.get(tipo)
    if plantilla is None:
        return "Valor no válido."
    try:
        return plantilla.format(**ctx)
    except KeyError, IndexError:
        return plantilla


def traducir_errores_validacion(errores: Sequence[Any]) -> list[dict[str, str]]:
    campos = []
    for error in errores:
        loc = [str(p) for p in error.get("loc", ()) if p not in ("body", "query", "path")]
        campos.append({"campo": ".".join(loc) or "(cuerpo)", "mensaje": _mensaje_campo(error)})
    return campos


def registrar_manejadores(app: FastAPI) -> None:
    @app.exception_handler(ErrorDominio)
    async def _dominio(_: Request, exc: ErrorDominio) -> JSONResponse:
        cabeceras = None
        if isinstance(exc, DemasiadosIntentos):
            cabeceras = {"Retry-After": str(exc.reintentar_en)}
        return JSONResponse(cuerpo_error(exc.codigo, exc.mensaje), status_code=exc.estado, headers=cabeceras)

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, exc: RequestValidationError) -> JSONResponse:
        campos = traducir_errores_validacion(exc.errors())
        primero = campos[0] if campos else {"campo": "", "mensaje": ""}
        mensaje = (
            f"Revise los datos: {primero['campo']}: {primero['mensaje']}" if campos else "Datos no válidos."
        )
        return JSONResponse(cuerpo_error("datos_invalidos", mensaje, campos=campos), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        mensaje = MENSAJES_HTTP.get(exc.status_code, "No se pudo atender la solicitud.")
        return JSONResponse(
            cuerpo_error(f"http_{exc.status_code}", mensaje),
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def _inesperado(request: Request, exc: Exception) -> JSONResponse:
        log.exception("Error inesperado en %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse(
            cuerpo_error("error_interno", "Ocurrió un error inesperado. Intente de nuevo."), status_code=500
        )
