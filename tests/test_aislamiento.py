"""Aislamiento entre empresas: B nunca puede leer, editar, borrar ni versionar nada de A.

La prueba recorre TODAS las rutas registradas que reciben un id. Si se agrega una ruta nueva con id,
la prueba falla hasta que se le asigne un cuerpo válido aquí (para que no se escape sin probar).
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.api import MODULOS
from app.modules.usuarios.models import Rol
from tests.conftest import cotizacion_cafelia, crear_usuario, entrar

DETALLE_A = "Ventana corrediza secreta de Aluvidrios ref 999"
DETALLE_B = "Espejo biselado de la empresa del sur"
PNG_1x1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x10\x00\x00\x00\x10\x08\x02\x00\x00\x00\x90\x91h6"
    b"\x00\x00\x00\x0cIDATx\x9cc\x60\x60\x60\x00\x00\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _cuerpos(datos_a: dict[str, Any]) -> dict[tuple[str, str], Any]:
    """Cuerpo válido para cada ruta con id (para que el 404 no lo tape una validación 422)."""
    cot = cotizacion_cafelia(version=datos_a["version"])
    return {
        ("GET", "/cotizaciones/{cotizacion_id}"): None,
        ("PUT", "/cotizaciones/{cotizacion_id}"): cot,
        ("DELETE", "/cotizaciones/{cotizacion_id}"): None,
        ("POST", "/cotizaciones/{cotizacion_id}/versiones"): None,
        ("GET", "/cotizaciones/{cotizacion_id}/versiones"): None,
        ("GET", "/cotizaciones/{cotizacion_id}/versiones/{version_id}"): None,
        ("PUT", "/catalogo/{producto_id}"): {"texto": "Texto cambiado por otra empresa"},
        ("DELETE", "/catalogo/{producto_id}"): None,
        ("PUT", "/usuarios/{usuario_id}"): {"nombre": "Hackeado", "rol": "vendedor", "activo": False},
        ("POST", "/usuarios/{usuario_id}/restablecer"): None,
        ("GET", "/empresa/archivos/{sha256}"): None,
        ("GET", "/lecturas/{lectura_id}"): None,
        ("POST", "/lecturas/{lectura_id}/catalogo"): {
            "items": [{"detalle": "Producto leído por otra empresa"}]
        },
    }


@pytest.fixture
def escenario(app: FastAPI, cliente: TestClient, otra_empresa: TestClient) -> dict[str, Any]:
    """A = Aluvidrios (cliente), B = otra empresa. A tiene de todo."""
    a = cliente
    cot = a.post(
        "/api/cotizaciones",
        json=cotizacion_cafelia(items=[{"detalle": DETALLE_A, "cantidad": 1, "valor_unitario": 5}]),
    ).json()
    version = a.post(f"/api/cotizaciones/{cot['id']}/versiones").json()
    producto = a.get("/api/catalogo", params={"q": "secreta"}).json()["items"][0]
    usuario_id, _ = crear_usuario(app, "vendedor-a", rol=Rol.VENDEDOR)
    sha = version["snapshot"]["documento"]["logo"]["sha256"]
    lectura = a.post("/api/lecturas", files={"archivo": ("foto.png", PNG_1x1, "image/png")}).json()
    cot = a.get(f"/api/cotizaciones/{cot['id']}").json()
    otra_empresa.post(
        "/api/cotizaciones",
        json=cotizacion_cafelia(items=[{"detalle": DETALLE_B, "cantidad": 1, "valor_unitario": 7}]),
    )
    return {
        "ids": {
            "{cotizacion_id}": cot["id"],
            "{version_id}": version["id"],
            "{producto_id}": producto["id"],
            "{usuario_id}": usuario_id,
            "{sha256}": sha,
            "{lectura_id}": lectura["id"],
        },
        "cot": cot,
        "a": a,
        "b": otra_empresa,
    }


def _rutas_con_id() -> list[tuple[str, str]]:
    rutas: list[tuple[str, str]] = []
    for modulo in MODULOS:
        for r in modulo.routes:
            if isinstance(r, APIRoute) and "{" in r.path and not r.path.startswith("/admin/"):
                if "{tipo}" in r.path:  # logo/firma vigentes: no reciben id, se prueban aparte
                    continue
                rutas.extend((m, r.path) for m in sorted(r.methods or ()))
    return rutas


def test_todas_las_rutas_con_id_estan_cubiertas(escenario: dict[str, Any]) -> None:
    faltan = set(_rutas_con_id()) - set(_cuerpos(escenario["cot"]))
    assert not faltan, f"Agregue estas rutas a la prueba de aislamiento: {sorted(faltan)}"


@pytest.mark.parametrize(("metodo", "ruta"), _rutas_con_id())
def test_otra_empresa_recibe_404(escenario: dict[str, Any], metodo: str, ruta: str) -> None:
    camino = "/api" + ruta
    for marcador, valor in escenario["ids"].items():
        camino = camino.replace(marcador, str(valor))
    cuerpo = _cuerpos(escenario["cot"])[(metodo, ruta)]
    r = (
        escenario["b"].request(metodo, camino, json=cuerpo)
        if cuerpo is not None
        else escenario["b"].request(metodo, camino)
    )
    assert r.status_code == 404, f"{metodo} {camino}: {r.status_code} {r.text[:200]}"
    # Nada cambió en A
    a = escenario["a"]
    cot = a.get(f"/api/cotizaciones/{escenario['ids']['{cotizacion_id}']}").json()
    assert cot["version"] == escenario["cot"]["version"]
    assert cot["envios"] == 1
    assert a.get("/api/catalogo", params={"q": "secreta"}).json()["total"] == 1
    usuarios = {u["usuario"]: u for u in a.get("/api/usuarios").json()}
    assert usuarios["vendedor-a"]["activo"] is True
    assert usuarios["vendedor-a"]["nombre"] == "Vendedor-A"


def test_busqueda_y_listas_no_mezclan_empresas(escenario: dict[str, Any]) -> None:
    a, b = escenario["a"], escenario["b"]
    assert [x["numero"] for x in a.get("/api/cotizaciones").json()["items"]] == [1]
    assert [x["numero"] for x in b.get("/api/cotizaciones").json()["items"]] == [1]  # consecutivo propio
    assert b.get("/api/cotizaciones", params={"q": "secreta"}).json()["total"] == 0
    assert b.get("/api/cotizaciones", params={"q": "hernandez"}).json()["total"] == 1  # solo la suya
    assert a.get("/api/cotizaciones", params={"q": "sur"}).json()["total"] == 0


def test_catalogo_y_sugerencias_no_mezclan_empresas(escenario: dict[str, Any]) -> None:
    a, b = escenario["a"], escenario["b"]
    textos_b = [
        p["texto"]
        for p in b.get("/api/catalogo", params={"limit": 200, "incluir_ocultos": True}).json()["items"]
    ]
    assert textos_b == [DETALLE_B]  # empresa nueva: catálogo vacío + lo que ella aprendió
    assert b.get("/api/catalogo", params={"q": "ventana"}).json()["total"] == 0
    assert a.get("/api/catalogo", params={"q": "biselado"}).json()["total"] == 0
    # El mismo texto puede existir en las dos empresas (único por empresa)
    assert b.post("/api/catalogo", json={"texto": DETALLE_A}).status_code == 201


def test_exportacion_no_mezcla_empresas(escenario: dict[str, Any]) -> None:
    a, b = escenario["a"], escenario["b"]
    for cliente, propio, ajeno in ((a, DETALLE_A, DETALLE_B), (b, DETALLE_B, DETALLE_A)):
        texto_json = cliente.get("/api/export.json").text
        datos = json.loads(texto_json)
        assert len(datos["cotizaciones"]) == 1
        assert propio in texto_json
        assert ajeno not in texto_json
        por_item = cliente.get("/api/export_items.csv").text
        assert propio in por_item
        assert ajeno not in por_item
        csv_texto = cliente.get("/api/export.csv").content.decode("utf-8-sig")
        filas = list(csv.reader(io.StringIO(csv_texto), delimiter=";"))
        assert len(filas) == 2
        assert propio in csv_texto
        assert ajeno not in csv_texto


def test_configuracion_y_archivos_por_empresa(escenario: dict[str, Any]) -> None:
    a, b = escenario["a"], escenario["b"]
    cfg_b = b.get("/api/config").json()
    assert cfg_b["ciudad"] == ""
    assert cfg_b["textos"]["nombre"] == ""
    assert cfg_b["firma"] is False
    assert cfg_b["negocio"]["nombre"] == "Vidrios del Sur"
    cfg_b["ciudad"] = "Cali"
    b.put("/api/config", json=cfg_b)
    assert a.get("/api/config").json()["ciudad"] == "Pereira"
    # B no tiene logo ni firma; los de A no se le entregan
    assert b.get("/api/empresa/logo").status_code == 404
    assert b.get("/api/empresa/firma").status_code == 404
    assert a.get("/api/empresa/firma").status_code == 200
    b.put("/api/empresa/logo", content=PNG_1x1, headers={"Content-Type": "image/png"})
    assert a.get("/api/empresa/logo").content != PNG_1x1


def test_versiones_de_b_no_llevan_archivos_de_a(escenario: dict[str, Any]) -> None:
    b = escenario["b"]
    cot = b.get("/api/cotizaciones").json()["items"][0]
    doc = b.post(f"/api/cotizaciones/{cot['id']}/versiones").json()["snapshot"]["documento"]
    assert doc["logo"] is None
    assert doc["firma"] is None
    assert doc["negocio"]["nombre"] == "Vidrios del Sur"
    assert doc["textos"]["nombre"] == ""


def test_superadmin_solo_ve_datos_de_su_empresa(app: FastAPI, escenario: dict[str, Any]) -> None:
    from tests.conftest import crear_empresa

    propia = crear_empresa(app, "Pruebas Luis", "pruebas")
    crear_usuario(app, "luis", empresa_id=propia, rol=Rol.SUPERADMIN)
    sup = entrar(app, "luis")
    assert sup.get("/api/cotizaciones").json()["total"] == 0
    assert sup.get(f"/api/cotizaciones/{escenario['ids']['{cotizacion_id}']}").status_code == 404
    assert sup.get("/api/catalogo", params={"q": "secreta"}).json()["total"] == 0
    # pero sí administra la plataforma
    assert len(sup.get("/api/admin/empresas").json()) == 3
