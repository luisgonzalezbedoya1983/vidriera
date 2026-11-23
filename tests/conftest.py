from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app

PASSWORD = "clave-de-prueba-123"
SECRETO = "x" * 48


def crear_settings(tmp_path: Path, **extra: Any) -> Settings:
    valores: dict[str, Any] = {
        "app_password": SecretStr(PASSWORD),
        "session_secret": SecretStr(SECRETO),
        "database_url": f"sqlite:///{tmp_path / 'prueba.db'}",
        "cookie_secure": False,
        "log_level": "WARNING",
    }
    valores.update(extra)
    return Settings(_env_file=None, **valores)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return crear_settings(tmp_path)


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def anonimo(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as cliente:
        yield cliente


@pytest.fixture
def cliente(anonimo: TestClient) -> TestClient:
    r = anonimo.post("/api/login", json={"password": PASSWORD})
    assert r.status_code == 200
    return anonimo


def cotizacion_cafelia(**cambios: Any) -> dict[str, Any]:
    datos: dict[str, Any] = {
        "cliente": "Arq. Diego Hernández",
        "cedula": "",
        "proyecto": "CAFELIA",
        "ciudad": "Pereira",
        "fecha": "2026-11-14",
        "intro": "A Continuación, el detallado del servicio solicitado:",
        "condiciones": "*Cotización valida por 15 días hábiles.",
        "items": [
            {
                "detalle": "Cuerpos fijos en ref 1101 tubular ½ x ½ con adaptador y pisa vidrio plano "
                "color negro, vidrio laminado 3+3 incoloro, con alfajías y sellos.",
                "cantidad": "6.85x3.40=1\n6.00x.80=1",
                "valor": 23_443_000,
            },
            {
                "detalle": "Puerta ventana ref 7038 cuadrado monumental color negro",
                "cantidad": "3.40x3.00=1",
                "valor": 17_357_000,
            },
        ],
    }
    datos.update(cambios)
    return datos
