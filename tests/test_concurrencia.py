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

from app.core.db import BaseDatos
from app.core.migraciones import aplicar_migraciones
from app.main import create_app
from app.modules.catalogo.service import CatalogoServicio
from app.modules.configuracion.service import ConfiguracionServicio
from app.modules.cotizaciones.schemas import CotizacionEntrada
from app.modules.cotizaciones.service import CotizacionesServicio
from tests.conftest import PASSWORD, cotizacion_cafelia, crear_settings

N = 40


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def servidor(tmp_path: Path) -> Iterator[str]:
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
    yield f"http://127.0.0.1:{puerto}"
    server.should_exit = True
    hilo.join(timeout=10)


def test_consecutivo_con_peticiones_http_simultaneas(servidor: str) -> None:
    login = httpx.post(f"{servidor}/api/login", json={"password": PASSWORD})
    cookies = dict(login.cookies)

    def crear(i: int) -> int:
        with httpx.Client(base_url=servidor, cookies=cookies, timeout=30) as c:  # una conexión por hilo
            r = c.post("/api/cotizaciones", json=cotizacion_cafelia(proyecto=f"P{i}"))
            assert r.status_code == 201, r.text
            return int(r.json()["numero"])

    with ThreadPoolExecutor(max_workers=16) as pool:
        numeros = list(pool.map(crear, range(N)))
    assert sorted(numeros) == list(range(1, N + 1))


def test_consecutivo_con_varios_motores_y_hilos(tmp_path: Path) -> None:
    """Simula varios procesos: dos engines distintos sobre el mismo archivo, muchos hilos."""
    url = f"sqlite:///{tmp_path / 'multi.db'}"
    bases = [BaseDatos(url), BaseDatos(url)]
    aplicar_migraciones(bases[0].engine)
    datos = CotizacionEntrada.model_validate(cotizacion_cafelia())

    def crear(i: int) -> int:
        with bases[i % 2].sesion(escritura=True) as s:
            srv = CotizacionesServicio(s, CatalogoServicio(s), ConfiguracionServicio(s))
            return srv.crear(datos).numero

    try:
        with ThreadPoolExecutor(max_workers=12) as pool:
            numeros = list(pool.map(crear, range(N)))
    finally:
        for b in bases:
            b.cerrar()
    assert sorted(numeros) == list(range(1, N + 1))
