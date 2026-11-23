"""Middlewares ASGI puros: cabeceras de seguridad, límite de cuerpo y verificación de origen."""

from __future__ import annotations

from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errores import MENSAJES_HTTP, cuerpo_error

# La fuente Archivo se sirve desde /fonts (sin Google Fonts): CSP estricta y la PWA funciona sin red.
CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' data: blob:",
        "font-src 'self'",
        "connect-src 'self'",
        "manifest-src 'self'",
        "worker-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)

METODOS_SEGUROS = frozenset({"GET", "HEAD", "OPTIONS"})


class CabecerasSeguridad:
    def __init__(self, app: ASGIApp, *, hsts: bool) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        ruta: str = scope.get("path", "")

        async def enviar(mensaje: Message) -> None:
            if mensaje["type"] == "http.response.start":
                h = MutableHeaders(scope=mensaje)
                h.setdefault("Content-Security-Policy", CSP)
                h.setdefault("X-Content-Type-Options", "nosniff")
                h.setdefault("X-Frame-Options", "DENY")
                h.setdefault("Referrer-Policy", "no-referrer")
                h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
                h.setdefault("Cross-Origin-Resource-Policy", "same-origin")
                h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
                if self.hsts:
                    h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
                if ruta.startswith("/api/") or ruta == "/healthz":
                    # /api no se guarda en caché, salvo que la ruta diga otra cosa (logo y firma: privada).
                    h.setdefault("Cache-Control", "no-store")
                else:
                    # Estáticos: siempre se revalidan con ETag (barato y nunca quedan viejos).
                    h.setdefault("Cache-Control", "no-cache")
            await send(mensaje)

        await self.app(scope, receive, enviar)


class LimiteCuerpo:
    """Rechaza cuerpos más grandes que `maximo` bytes (con o sin Content-Length)."""

    def __init__(self, app: ASGIApp, *, maximo: int, excepciones: dict[str, int] | None = None) -> None:
        self.app = app
        self.maximo = maximo
        self.excepciones = excepciones or {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        maximo = self.excepciones.get(scope.get("path", ""), self.maximo)
        largo = Headers(scope=scope).get("content-length")
        if largo is not None:
            try:
                excede = int(largo) > maximo
            except ValueError:
                excede = True
            if excede:
                respuesta = JSONResponse(cuerpo_error("http_413", MENSAJES_HTTP[413]), status_code=413)
                await respuesta(scope, receive, send)
                return

        recibido = 0

        async def recibir() -> Message:
            nonlocal recibido
            mensaje = await receive()
            if mensaje["type"] == "http.request":
                recibido += len(mensaje.get("body", b""))
                if recibido > maximo:
                    # FastAPI vuelve a lanzar HTTPException al leer el cuerpo: lo atiende el manejador común.
                    raise HTTPException(status_code=413)
            return mensaje

        await self.app(scope, recibir, send)


class VerificarOrigen:
    """Defensa CSRF adicional a SameSite=Lax: las peticiones que modifican datos en /api
    deben venir del mismo sitio."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope.get("method", "GET") not in METODOS_SEGUROS
            and scope.get("path", "").startswith("/api/")
        ):
            h = Headers(scope=scope)
            origen = h.get("origin")
            sitio = h.get("sec-fetch-site")
            host = h.get("host", "")
            ajeno = sitio == "cross-site" or (
                origen is not None and (origen == "null" or urlsplit(origen).netloc.lower() != host.lower())
            )
            if ajeno:
                respuesta = JSONResponse(
                    cuerpo_error("origen_no_permitido", "Solicitud bloqueada: origen no permitido."),
                    status_code=403,
                )
                await respuesta(scope, receive, send)
                return
        await self.app(scope, receive, send)
