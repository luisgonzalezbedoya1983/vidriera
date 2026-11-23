"""Punto de entrada: `uvicorn --factory app.main:create_app`."""

from __future__ import annotations

import logging
import mimetypes
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api import crear_router_api
from app.core.config import Settings
from app.core.db import BaseDatos
from app.core.errores import cuerpo_error, registrar_manejadores
from app.core.limitador import LimitadorIntentos
from app.core.logging import configurar_logging
from app.core.middleware import CabecerasSeguridad, LimiteCuerpo, VerificarOrigen
from app.core.migraciones import aplicar_migraciones
from app.core.passwords import Contrasenas
from app.core.seguridad import GestorSesiones
from app.core.version import version_app
from app.modules.lecturas.extractores import crear_extractor

log = logging.getLogger(__name__)

# Tipos MIME que algunos sistemas no traen (los módulos ES exigen text/javascript).
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("font/woff2", ".woff2")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()  # lee variables de entorno
    configurar_logging(settings.log_level)
    bd = BaseDatos(settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.run_migrations:
            aplicar_migraciones(bd.engine)
        log.info("Aplicación lista")
        yield
        bd.cerrar()

    app = FastAPI(
        title="Cotizaciones Aluvidrios del Eje",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.bd = bd
    app.state.sesiones = GestorSesiones(
        settings.session_secret.get_secret_value(), settings.session_max_age_segundos
    )
    app.state.contrasenas = Contrasenas(
        settings.argon2_tiempo, settings.argon2_memoria_kib, settings.argon2_paralelismo
    )
    app.state.limitador_login = LimitadorIntentos(
        settings.login_max_intentos, settings.login_ventana_segundos
    )
    app.state.extractor = crear_extractor(settings)
    app.state.limitador_login_usuario = LimitadorIntentos(
        settings.login_max_intentos_usuario, settings.login_ventana_usuario_segundos
    )

    registrar_manejadores(app)
    # El último agregado es el más externo.
    app.add_middleware(VerificarOrigen)
    archivos = settings.max_archivo_bytes + 1024
    app.add_middleware(
        LimiteCuerpo,
        maximo=settings.max_body_bytes,
        excepciones={
            "/api/empresa/logo": archivos,
            "/api/empresa/firma": archivos,
            "/api/lecturas": settings.lectura_max_bytes + 64 * 1024,  # multipart: archivo + encabezados
        },
    )
    app.add_middleware(CabecerasSeguridad, hsts=settings.cookie_secure)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> JSONResponse:
        try:
            with bd.sesion() as sesion:
                sesion.execute(text("SELECT 1"))
        except Exception:
            log.exception("Healthcheck: la base de datos no responde")
            return JSONResponse(
                cuerpo_error("bd_no_disponible", "Base de datos no disponible."), status_code=503
            )
        return JSONResponse({"estado": "ok", "version": version_app()})

    app.include_router(crear_router_api())
    app.mount("/", StaticFiles(directory=settings.public_dir, html=True), name="public")
    return app
