from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.api import MODULOS
from app.core.passwords import Contrasenas
from app.core.version import version_app
from app.main import create_app
from app.modules.usuarios.models import Rol
from tests.conftest import ADMIN, PASSWORD, crear_empresa, crear_settings, crear_usuario, entrar


def test_login_correcto(app: FastAPI, anonimo: TestClient) -> None:
    crear_usuario(app, "carolina")
    r = anonimo.post("/api/login", json={"usuario": "  CAROLINA ", "password": PASSWORD})
    assert r.status_code == 200
    datos = r.json()
    assert datos["usuario"]["usuario"] == "carolina"
    assert datos["usuario"]["rol"] == "admin"
    assert datos["empresa"] == {"id": 1, "nombre": "Aluvidrios del Eje", "slug": "aluvidrios"}
    assert datos["debe_cambiar_password"] is False
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "max-age=2592000" in cookie  # 30 días
    sesion = anonimo.get("/api/sesion").json()
    assert sesion["usuario"]["usuario"] == "carolina"
    assert sesion["empresa"]["nombre"] == "Aluvidrios del Eje"


@pytest.mark.parametrize(
    ("usuario", "password"), [("carolina", "mala-clave-123"), ("no-existe", PASSWORD), ("carolina", "")]
)
def test_login_incorrecto_no_revela_si_el_usuario_existe(
    app: FastAPI, anonimo: TestClient, usuario: str, password: str
) -> None:
    crear_usuario(app, "carolina")
    r = anonimo.post("/api/login", json={"usuario": usuario, "password": password})
    if password == "":
        assert r.status_code == 422
        return
    assert r.status_code == 401
    assert r.json()["error"]["mensaje"] == "Usuario o contraseña incorrectos."
    assert "set-cookie" not in r.headers
    assert anonimo.get("/api/sesion").status_code == 401


def test_usuario_inexistente_tambien_verifica_un_hash(
    app: FastAPI, anonimo: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El tiempo de respuesta no revela si el usuario existe: siempre se verifica un hash argon2."""
    llamadas: list[str | None] = []
    original = Contrasenas.verificar

    def espia(self: Contrasenas, hash_guardado: str | None, password: str) -> bool:
        llamadas.append(hash_guardado)
        return original(self, hash_guardado, password)

    monkeypatch.setattr(Contrasenas, "verificar", espia)
    anonimo.post("/api/login", json={"usuario": "fantasma", "password": "lo-que-sea-123"})
    assert llamadas == [None]  # None -> se usa el hash ficticio


def test_cookie_secure_en_produccion(tmp_path: Path) -> None:
    app = create_app(crear_settings(tmp_path, cookie_secure=True))
    with TestClient(app, base_url="https://testserver") as c:
        crear_usuario(app, "carolina")
        r = c.post("/api/login", json={"usuario": "carolina", "password": PASSWORD})
        assert "secure" in r.headers["set-cookie"].lower()
        assert "strict-transport-security" in r.headers


def test_limite_de_intentos_por_ip(app: FastAPI, anonimo: TestClient) -> None:
    crear_usuario(app, "carolina")
    for i in range(5):
        r = anonimo.post("/api/login", json={"usuario": f"otro{i}", "password": "mala-clave-123"})
        assert r.status_code == 401
    r = anonimo.post("/api/login", json={"usuario": "carolina", "password": PASSWORD})
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0
    assert "Demasiados intentos" in r.json()["error"]["mensaje"]


def test_limite_de_intentos_por_usuario(tmp_path: Path) -> None:
    """10 intentos cada 15 minutos por nombre de usuario, aunque vengan de IP distintas."""
    app = create_app(crear_settings(tmp_path, trust_fly_client_ip=True))
    with TestClient(app) as c:
        crear_usuario(app, "carolina")
        for i in range(10):
            ip = {"Fly-Client-IP": f"10.0.0.{i}"}
            assert (
                c.post(
                    "/api/login", json={"usuario": "carolina", "password": "x" * 12}, headers=ip
                ).status_code
                == 401
            )
        r = c.post(
            "/api/login",
            json={"usuario": "carolina", "password": PASSWORD},
            headers={"Fly-Client-IP": "10.9.9.9"},
        )
        assert r.status_code == 429
        # otro usuario desde otra IP no queda bloqueado
        crear_usuario(app, "otra-persona")
        r = c.post(
            "/api/login",
            json={"usuario": "otra-persona", "password": PASSWORD},
            headers={"Fly-Client-IP": "10.8.8.8"},
        )
        assert r.status_code == 200


def test_fly_client_ip_se_ignora_si_no_se_confia(app: FastAPI, anonimo: TestClient) -> None:
    for i in range(5):
        anonimo.post(
            "/api/login", json={"usuario": "x", "password": "mala"}, headers={"Fly-Client-IP": f"9.9.9.{i}"}
        )
    assert anonimo.post("/api/login", json={"usuario": "x", "password": "mala"}).status_code == 429


def test_logout(cliente: TestClient) -> None:
    assert cliente.post("/api/logout").status_code == 200
    assert cliente.get("/api/sesion").status_code == 401


def test_cookie_alterada_no_sirve(anonimo: TestClient) -> None:
    anonimo.cookies.set("sesion", "eyJ1IjoxLCJzIjoxfQ.falsa.firma")
    assert anonimo.get("/api/cotizaciones").status_code == 401


def test_usuario_o_empresa_inactivos_no_entran(app: FastAPI, anonimo: TestClient) -> None:
    otra = crear_empresa(app, "Cerrada", "cerrada")
    crear_usuario(app, "de-cerrada", empresa_id=otra)
    sup = entrar(app, *_superadmin(app))
    sup.put(f"/api/admin/empresas/{otra}", json={"nombre": "Cerrada", "slug": "cerrada", "activa": False})
    r = anonimo.post("/api/login", json={"usuario": "de-cerrada", "password": PASSWORD})
    assert r.status_code == 401


def _superadmin(app: FastAPI) -> tuple[str, str]:
    crear_usuario(app, "luis", rol=Rol.SUPERADMIN)
    return "luis", PASSWORD


# ------------------------------------------------------------------ invalidación de sesiones
def test_cambiar_password_cierra_las_otras_sesiones(app: FastAPI, anonimo: TestClient) -> None:
    crear_usuario(app, "carolina")
    celular, computador = entrar(app, "carolina"), entrar(app, "carolina")
    r = celular.post("/api/cuenta/password", json={"actual": PASSWORD, "nueva": "una-clave-nueva-456"})
    assert r.status_code == 200
    assert celular.get("/api/sesion").status_code == 200  # recibió cookie nueva
    assert computador.get("/api/sesion").status_code == 401
    assert anonimo.post("/api/login", json={"usuario": "carolina", "password": PASSWORD}).status_code == 401
    entrar(app, "carolina", "una-clave-nueva-456")


def test_restablecer_y_desactivar_cierran_sesiones(app: FastAPI, cliente: TestClient) -> None:
    vid, _ = crear_usuario(app, "vendedora", rol=Rol.VENDEDOR)
    sesion = entrar(app, "vendedora")
    temporal = cliente.post(f"/api/usuarios/{vid}/restablecer").json()["password_temporal"]
    assert sesion.get("/api/sesion").status_code == 401
    sesion = entrar(app, "vendedora", temporal)
    sesion.post("/api/cuenta/password", json={"actual": temporal, "nueva": "otra-clave-larga-1"})
    assert sesion.get("/api/cotizaciones").status_code == 200
    cliente.put(f"/api/usuarios/{vid}", json={"nombre": "V", "rol": "vendedor", "activo": False})
    assert sesion.get("/api/cotizaciones").status_code == 401


def test_desactivar_empresa_cierra_sesiones(app: FastAPI, anonimo: TestClient) -> None:
    otra = crear_empresa(app, "Sur", "sur")
    crear_usuario(app, "admin-sur", empresa_id=otra)
    sesion = entrar(app, "admin-sur")
    sup = entrar(app, *_superadmin(app))
    assert (
        sup.put(
            f"/api/admin/empresas/{otra}", json={"nombre": "Sur", "slug": "sur", "activa": False}
        ).status_code
        == 200
    )
    assert sesion.get("/api/sesion").status_code == 401


# ------------------------------------------------------------------ cambio de contraseña obligatorio
def test_cambio_de_password_obligatorio(app: FastAPI, anonimo: TestClient) -> None:
    _, temporal = crear_usuario(app, "nuevo", password=None)
    c = entrar(app, "nuevo", temporal)
    assert c.get("/api/sesion").json()["debe_cambiar_password"] is True
    for metodo, ruta in [
        ("GET", "/api/cotizaciones"),
        ("GET", "/api/config"),
        ("GET", "/api/catalogo"),
        ("GET", "/api/version"),
    ]:
        r = c.request(metodo, ruta)
        assert r.status_code == 403, ruta
        assert r.json()["error"]["codigo"] == "cambio_password_requerido"
    r = c.post("/api/cuenta/password", json={"actual": temporal, "nueva": "mi-clave-segura-1"})
    assert r.status_code == 200
    assert r.json()["debe_cambiar_password"] is False
    assert c.get("/api/cotizaciones").status_code == 200


@pytest.mark.parametrize(
    ("actual", "nueva", "mensaje"),
    [
        ("mala-actual-123", "mi-clave-segura-1", "actual no es correcta"),
        (PASSWORD, "corta", "al menos 10"),
        (PASSWORD, "CAROLINA", "al menos 10"),
        (PASSWORD, "carolina-1", None),
        (PASSWORD, PASSWORD, "distinta de la actual"),
    ],
)
def test_reglas_de_la_password_nueva(
    app: FastAPI, anonimo: TestClient, actual: str, nueva: str, mensaje: str | None
) -> None:
    crear_usuario(app, "carolina")
    c = entrar(app, "carolina")
    r = c.post("/api/cuenta/password", json={"actual": actual, "nueva": nueva})
    if mensaje is None:
        assert r.status_code == 200
    else:
        assert r.status_code == 422
        assert mensaje in r.json()["error"]["mensaje"]


def test_password_igual_al_usuario(app: FastAPI, anonimo: TestClient) -> None:
    crear_usuario(app, "carolina1234")
    c = entrar(app, "carolina1234")
    r = c.post("/api/cuenta/password", json={"actual": PASSWORD, "nueva": "CAROLINA1234"})
    assert r.status_code == 422
    assert "nombre de usuario" in r.json()["error"]["mensaje"]


# ------------------------------------------------------------------ rutas protegidas
def test_todas_las_rutas_api_exigen_sesion(anonimo: TestClient) -> None:
    """Cualquier ruta de un módulo registrado (incluidos los futuros) queda protegida."""
    rutas = [r for modulo in MODULOS for r in modulo.routes if isinstance(r, APIRoute)]
    assert len(rutas) >= 30
    for ruta in rutas:
        camino = "/api" + ruta.path
        for marcador in ("{cotizacion_id}", "{version_id}", "{producto_id}", "{usuario_id}", "{empresa_id}"):
            camino = camino.replace(marcador, "1")
        camino = camino.replace("{sha256}", "a" * 64).replace("{tipo}", "logo")
        for metodo in ruta.methods or ():
            r = anonimo.request(metodo, camino, json={})
            assert r.status_code == 401, f"{metodo} {camino} respondió {r.status_code}"
    assert anonimo.get("/api/no-existe").status_code == 401


def test_healthz_sin_sesion(anonimo: TestClient) -> None:
    r = anonimo.get("/healthz")
    assert r.status_code == 200
    assert r.json()["estado"] == "ok"
    assert r.json()["version"] == version_app()


def test_version(cliente: TestClient) -> None:
    assert cliente.get("/api/version").json() == {"version": version_app()}


def test_admin_fixture(cliente: TestClient) -> None:
    assert cliente.get("/api/sesion").json()["usuario"]["usuario"] == ADMIN
