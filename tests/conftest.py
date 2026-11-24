from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.core.db import BaseDatos
from app.main import create_app
from app.modules.empresas.service import EmpresasServicio
from app.modules.usuarios.models import Rol
from app.modules.usuarios.service import UsuariosServicio

PASSWORD = "clave-de-prueba-123"
SECRETO = "x" * 48
ADMIN = "admin-aluvidrios"  # admin de la empresa 1 (Aluvidrios, creada por la migración 0003)


def crear_settings(tmp_path: Path, **extra: Any) -> Settings:
    valores: dict[str, Any] = {
        "session_secret": SecretStr(SECRETO),
        "database_url": f"sqlite:///{tmp_path / 'prueba.db'}",
        "cookie_secure": False,
        "log_level": "WARNING",
        # Argon2 liviano para que las pruebas sean rápidas (producción usa el perfil del RFC 9106).
        "argon2_tiempo": 1,
        "argon2_memoria_kib": 64,
        "argon2_paralelismo": 1,
        "lectura_extractor": "falso",  # nunca se llama a la API real en las pruebas
    }
    valores.update(extra)
    return Settings(_env_file=None, **valores)


def crear_empresa(app: FastAPI, nombre: str, slug: str) -> int:
    bd: BaseDatos = app.state.bd
    with bd.sesion(escritura=True) as db:
        return EmpresasServicio(db).crear_empresa(nombre, slug).id


def crear_usuario(
    app: FastAPI,
    usuario: str,
    *,
    empresa_id: int = 1,
    rol: Rol = Rol.ADMIN,
    password: str | None = PASSWORD,
) -> tuple[int, str]:
    """Crea un usuario directamente (sin API). Devuelve (id, contraseña); con password=None queda temporal."""
    bd: BaseDatos = app.state.bd
    with bd.sesion(escritura=True) as db:
        u, temporal = UsuariosServicio(db, empresa_id, app.state.contrasenas).crear(
            usuario, usuario.title(), rol, password=password
        )
        return u.id, password or temporal or ""


def entrar(app: FastAPI, usuario: str, password: str = PASSWORD) -> TestClient:
    """Cliente nuevo (cookies propias) con la sesión iniciada."""
    c = TestClient(app)
    r = c.post("/api/login", json={"usuario": usuario, "password": password})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return crear_settings(tmp_path)


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def anonimo(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as cliente:  # arranca la app (migraciones)
        yield cliente


@pytest.fixture
def cliente(app: FastAPI, anonimo: TestClient) -> TestClient:
    """Admin de Aluvidrios (empresa 1) con la sesión iniciada."""
    crear_usuario(app, ADMIN)
    r = anonimo.post("/api/login", json={"usuario": ADMIN, "password": PASSWORD})
    assert r.status_code == 200
    return anonimo


@pytest.fixture
def otra_empresa(app: FastAPI, anonimo: TestClient) -> TestClient:
    """Admin de una segunda empresa ("Vidrios del Sur") con la sesión iniciada."""
    empresa_id = crear_empresa(app, "Vidrios del Sur", "sur")
    crear_usuario(app, "admin-sur", empresa_id=empresa_id)
    return entrar(app, "admin-sur")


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
                "color negro, vidrio laminado 3+3 incoloro, con alfajías y sellos.\n6.85x3.40=1\n6.00x.80=1",
                "cantidad": 1,
                "valor_unitario": 23_443_000,
            },
            {
                "detalle": "Puerta ventana ref 7038 cuadrado monumental color negro",
                "cantidad": 2,
                "valor_unitario": 8_678_500,
            },
        ],
    }
    datos.update(cambios)
    return datos
