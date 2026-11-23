"""El consecutivo no se repite con peticiones simultáneas (archivo SQLite real, varias conexiones)."""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi import FastAPI

from app.core.db import BaseDatos
from app.core.migraciones import aplicar_migraciones
from app.main import create_app
from app.modules.auth.contexto import ContextoActual
from app.modules.catalogo.service import CatalogoServicio
from app.modules.configuracion.service import ConfiguracionServicio
from app.modules.cotizaciones.schemas import CotizacionEntrada
from app.modules.cotizaciones.service import CotizacionesServicio
from app.modules.empresas.service import ArchivosServicio, EmpresasServicio
from app.modules.lecturas.vinculos import VinculoLecturas
from app.modules.usuarios.models import Rol
from tests.conftest import PASSWORD, cotizacion_cafelia, crear_empresa, crear_settings, crear_usuario

N = 25


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def servidor(tmp_path: Path) -> Iterator[tuple[str, FastAPI]]:
    app = create_app(crear_settings(tmp_path))
    puerto = _puerto_libre()
    config = uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="warning", lifespan="on")
    server = uvicorn.Server(config)
    hilo = threading.Thread(target=server.run, daemon=True)
    hilo.start()
    limite = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > limite:
            raise RuntimeError("El servidor de prueba no arrancó")
        time.sleep(0.02)
    yield f"http://127.0.0.1:{puerto}", app
    server.should_exit = True
    hilo.join(timeout=10)


def test_consecutivo_por_empresa_con_peticiones_http_simultaneas(servidor: tuple[str, FastAPI]) -> None:
    """Dos empresas creando cotizaciones al mismo tiempo: cada una obtiene 1..N sin duplicados."""
    url, app = servidor
    otra = crear_empresa(app, "Vidrios del Sur", "sur")
    crear_usuario(app, "admin-a")
    crear_usuario(app, "admin-b", empresa_id=otra)
    cookies = {
        u: dict(httpx.post(f"{url}/api/login", json={"usuario": u, "password": PASSWORD}).cookies)
        for u in ("admin-a", "admin-b")
    }

    def crear(i: int) -> tuple[str, int]:
        usuario = "admin-a" if i % 2 else "admin-b"
        with httpx.Client(base_url=url, cookies=cookies[usuario], timeout=30) as c:  # una conexión por hilo
            r = c.post("/api/cotizaciones", json=cotizacion_cafelia(proyecto=f"P{i}"))
            assert r.status_code == 201, r.text
            return usuario, int(r.json()["numero"])

    with ThreadPoolExecutor(max_workers=16) as pool:
        resultados = list(pool.map(crear, range(2 * N)))
    for usuario in ("admin-a", "admin-b"):
        assert sorted(n for u, n in resultados if u == usuario) == list(range(1, N + 1))


def test_consecutivo_con_varios_motores_y_hilos(tmp_path: Path) -> None:
    """Simula varios procesos: dos engines distintos sobre el mismo archivo, muchos hilos, dos empresas."""
    url = f"sqlite:///{tmp_path / 'multi.db'}"
    bases = [BaseDatos(url), BaseDatos(url)]
    aplicar_migraciones(bases[0].engine)
    with bases[0].sesion(escritura=True) as s:
        otra = EmpresasServicio(s).crear_empresa("Otra", "otra").id
    datos = CotizacionEntrada.model_validate(cotizacion_cafelia())

    def crear(i: int) -> tuple[int, int]:
        empresa_id = 1 if i % 2 else otra
        ctx = ContextoActual(1, "x", "x", Rol.ADMIN, empresa_id, "E", "e", debe_cambiar_password=False)
        with bases[i % 2].sesion(escritura=True) as s:
            srv = CotizacionesServicio(
                s,
                ctx,
                CatalogoServicio(s, empresa_id),
                ConfiguracionServicio(s, empresa_id),
                ArchivosServicio(s, empresa_id, 512 * 1024),
                VinculoLecturas(s, empresa_id),
            )
            return empresa_id, srv.crear(datos).numero

    try:
        with ThreadPoolExecutor(max_workers=12) as pool:
            resultados = list(pool.map(crear, range(2 * N)))
    finally:
        for b in bases:
            b.cerrar()
    for empresa_id in (1, otra):
        assert sorted(n for e, n in resultados if e == empresa_id) == list(range(1, N + 1))
