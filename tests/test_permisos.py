"""Permisos por rol (se hacen cumplir en el backend)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.usuarios.models import Rol
from tests.conftest import cotizacion_cafelia, crear_empresa, crear_usuario, entrar

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x10\x00\x00\x00\x10\x08\x02\x00\x00\x00\x90\x91h6"
    b"\x00\x00\x00\x0cIDATx\x9cc\x60\x60\x60\x00\x00\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)

# (método, ruta, cuerpo, roles permitidos)
CASOS: list[tuple[str, str, Any, set[str]]] = [
    ("GET", "/api/cotizaciones", None, {"vendedor", "admin", "superadmin"}),
    ("POST", "/api/cotizaciones", cotizacion_cafelia(), {"vendedor", "admin", "superadmin"}),
    ("GET", "/api/catalogo", None, {"vendedor", "admin", "superadmin"}),
    ("POST", "/api/catalogo", {"texto": "Producto agregado a mano"}, {"vendedor", "admin", "superadmin"}),
    ("GET", "/api/config", None, {"vendedor", "admin", "superadmin"}),
    ("GET", "/api/config/esquema", None, {"vendedor", "admin", "superadmin"}),
    ("PUT", "/api/config", "CONFIG", {"admin", "superadmin"}),
    ("GET", "/api/export.json", None, {"admin", "superadmin"}),
    ("GET", "/api/export.csv", None, {"admin", "superadmin"}),
    ("GET", "/api/export_items.csv", None, {"admin", "superadmin"}),
    ("GET", "/api/usuarios", None, {"admin", "superadmin"}),
    (
        "POST",
        "/api/usuarios",
        {"usuario": "nuevo-x", "nombre": "N", "rol": "vendedor"},
        {"admin", "superadmin"},
    ),
    ("GET", "/api/empresa/archivos", None, {"vendedor", "admin", "superadmin"}),
    ("PUT", "/api/empresa/logo", "PNG", {"admin", "superadmin"}),
    ("DELETE", "/api/empresa/firma", None, {"admin", "superadmin"}),
    ("GET", "/api/admin/empresas", None, {"superadmin"}),
    (
        "POST",
        "/api/admin/empresas",
        {"nombre": "Nueva", "slug": "nueva", "admin": {"usuario": "jefe-n", "nombre": "J"}},
        {"superadmin"},
    ),
]


@pytest.fixture
def sesiones(app: FastAPI, anonimo: TestClient) -> dict[str, TestClient]:
    propia = crear_empresa(app, "Pruebas", "pruebas")
    crear_usuario(app, "v1", rol=Rol.VENDEDOR)
    crear_usuario(app, "a1", rol=Rol.ADMIN)
    crear_usuario(app, "s1", empresa_id=propia, rol=Rol.SUPERADMIN)
    return {"vendedor": entrar(app, "v1"), "admin": entrar(app, "a1"), "superadmin": entrar(app, "s1")}


@pytest.mark.parametrize("rol", ["vendedor", "admin", "superadmin"])
@pytest.mark.parametrize(("metodo", "ruta", "cuerpo", "permitidos"), CASOS)
def test_matriz_de_permisos(
    sesiones: dict[str, TestClient], rol: str, metodo: str, ruta: str, cuerpo: Any, permitidos: set[str]
) -> None:
    c = sesiones[rol]
    if cuerpo == "CONFIG":
        r = c.request(metodo, ruta, json=sesiones["admin"].get("/api/config").json())
    elif cuerpo == "PNG":
        r = c.request(metodo, ruta, content=PNG, headers={"Content-Type": "image/png"})
    elif cuerpo is None:
        r = c.request(metodo, ruta)
    else:
        r = c.request(metodo, ruta, json=cuerpo)
    if rol in permitidos:
        assert r.status_code in (200, 201, 204), f"{rol} {metodo} {ruta}: {r.status_code} {r.text[:200]}"
    else:
        assert r.status_code == 403, f"{rol} {metodo} {ruta}: {r.status_code}"
        assert r.json()["error"]["mensaje"] == "No tiene permiso para esta acción."


def test_vendedor_no_elimina_del_catalogo(sesiones: dict[str, TestClient]) -> None:
    p = sesiones["vendedor"].post("/api/catalogo", json={"texto": "Vidrio templado 10 mm"}).json()
    assert (
        sesiones["vendedor"]
        .put(f"/api/catalogo/{p['id']}", json={"texto": p["texto"], "favorito": True})
        .status_code
        == 200
    )
    assert sesiones["vendedor"].delete(f"/api/catalogo/{p['id']}").status_code == 403
    assert sesiones["admin"].delete(f"/api/catalogo/{p['id']}").status_code == 204
