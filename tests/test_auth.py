from __future__ import annotations

from pathlib import Path

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.api import MODULOS
from app.core.version import version_app
from app.main import create_app
from tests.conftest import PASSWORD, crear_settings


def test_login_correcto_pone_cookie_segura(anonimo: TestClient) -> None:
    r = anonimo.post("/api/login", json={"password": PASSWORD})
    assert r.status_code == 200
    assert r.json() == {"autenticado": True}
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "max-age=2592000" in cookie  # 30 días
    assert anonimo.get("/api/sesion").status_code == 200


def test_login_incorrecto(anonimo: TestClient) -> None:
    r = anonimo.post("/api/login", json={"password": "otra"})
    assert r.status_code == 401
    assert r.json()["error"]["mensaje"] == "Contraseña incorrecta."
    assert "set-cookie" not in r.headers
    assert anonimo.get("/api/sesion").status_code == 401


def test_cookie_secure_en_produccion(tmp_path: Path) -> None:
    app = create_app(crear_settings(tmp_path, cookie_secure=True))
    with TestClient(app, base_url="https://testserver") as c:
        r = c.post("/api/login", json={"password": PASSWORD})
        assert "secure" in r.headers["set-cookie"].lower()
        assert "strict-transport-security" in r.headers


def test_limite_de_intentos(anonimo: TestClient) -> None:
    for _ in range(5):
        assert anonimo.post("/api/login", json={"password": "mala"}).status_code == 401
    r = anonimo.post("/api/login", json={"password": PASSWORD})
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0
    assert "Demasiados intentos" in r.json()["error"]["mensaje"]


def test_limite_por_ip_con_fly_client_ip(tmp_path: Path) -> None:
    app = create_app(crear_settings(tmp_path, trust_fly_client_ip=True))
    with TestClient(app) as c:
        for _ in range(5):
            c.post("/api/login", json={"password": "mala"}, headers={"Fly-Client-IP": "1.1.1.1"})
        assert (
            c.post(
                "/api/login", json={"password": PASSWORD}, headers={"Fly-Client-IP": "1.1.1.1"}
            ).status_code
            == 429
        )
        assert (
            c.post(
                "/api/login", json={"password": PASSWORD}, headers={"Fly-Client-IP": "2.2.2.2"}
            ).status_code
            == 200
        )


def test_fly_client_ip_se_ignora_si_no_se_confia(anonimo: TestClient) -> None:
    for i in range(5):
        anonimo.post("/api/login", json={"password": "mala"}, headers={"Fly-Client-IP": f"9.9.9.{i}"})
    assert anonimo.post("/api/login", json={"password": PASSWORD}).status_code == 429


def test_logout(cliente: TestClient) -> None:
    assert cliente.post("/api/logout").status_code == 200
    assert cliente.get("/api/sesion").status_code == 401


def test_cookie_alterada_no_sirve(anonimo: TestClient) -> None:
    anonimo.cookies.set("sesion", "eyJ2IjoxfQ.falsa.firma")
    assert anonimo.get("/api/cotizaciones").status_code == 401


def test_cambiar_password_cierra_sesiones(tmp_path: Path) -> None:
    app = create_app(crear_settings(tmp_path))
    with TestClient(app) as c:
        c.post("/api/login", json={"password": PASSWORD})
        token = c.cookies["sesion"]
    app2 = create_app(crear_settings(tmp_path, app_password="una-clave-nueva-456"))
    with TestClient(app2) as c2:
        c2.cookies.set("sesion", token)
        assert c2.get("/api/sesion").status_code == 401


def test_todas_las_rutas_api_exigen_sesion(anonimo: TestClient) -> None:
    """Cualquier ruta de un módulo registrado (incluidos los futuros) queda protegida."""
    rutas = [r for modulo in MODULOS for r in modulo.routes if isinstance(r, APIRoute)]
    assert len(rutas) >= 15
    for ruta in rutas:
        camino = "/api" + ruta.path
        for marcador in ("{cotizacion_id}", "{version_id}", "{producto_id}"):
            camino = camino.replace(marcador, "1")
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
