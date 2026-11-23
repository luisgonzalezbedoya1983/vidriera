from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.db import BaseDatos
from app.modules.cotizaciones.models import CotizacionVersion, VersionInmutable
from tests.conftest import cotizacion_cafelia


def test_crear_y_listar_versiones(cliente: TestClient) -> None:
    c = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    v1 = cliente.post(f"/api/cotizaciones/{c['id']}/versiones")
    v2 = cliente.post(f"/api/cotizaciones/{c['id']}/versiones")
    assert v1.status_code == 201
    assert (v1.json()["numero"], v2.json()["numero"]) == (1, 2)
    doc = v1.json()["snapshot"]["documento"]
    assert doc["numero_texto"] == "001"
    assert doc["plantilla"] == "clasica"
    assert doc["textos"]["senor"] == "SEÑOR:"
    assert doc["total"] == 40_800_000
    assert doc["valida_hasta"] == "2026-12-04"  # 14 nov 2026 + 15 días hábiles
    lista = cliente.get(f"/api/cotizaciones/{c['id']}/versiones").json()
    assert [v["numero"] for v in lista] == [2, 1]
    assert "snapshot" not in lista[0]
    assert cliente.get(f"/api/cotizaciones/{c['id']}").json()["envios"] == 2


def test_version_es_inmutable_aunque_cambie_la_cotizacion(cliente: TestClient) -> None:
    c = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    v = cliente.post(f"/api/cotizaciones/{c['id']}/versiones").json()
    actual = cliente.get(f"/api/cotizaciones/{c['id']}").json()
    cliente.put(
        f"/api/cotizaciones/{c['id']}", json=cotizacion_cafelia(cliente="Cambiado", version=actual["version"])
    )
    guardada = cliente.get(f"/api/cotizaciones/{c['id']}/versiones/{v['id']}").json()
    assert guardada["snapshot"]["documento"]["cliente"] == "Arq. Diego Hernández"
    assert guardada["snapshot"] == v["snapshot"]


def test_version_reproduce_el_mismo_pdf_aunque_cambie_la_configuracion(cliente: TestClient) -> None:
    c = cliente.post("/api/cotizaciones", json=cotizacion_cafelia(textos={"total": "GRAN TOTAL"})).json()
    v = cliente.post(f"/api/cotizaciones/{c['id']}/versiones").json()
    antes = v["snapshot"]["documento"]
    assert antes["textos"]["total"] == "GRAN TOTAL"  # sobrescritura de la cotización
    assert antes["textos"]["cargo"] == "REPRESENTANTE LEGAL"  # heredado de la configuración

    cfg = cliente.get("/api/config").json()
    cfg["textos"]["cargo"] = "GERENTE"
    cfg["textos"]["senor"] = "SEÑORES:"
    cfg["plantilla_pdf"] = "profesional"
    cfg["firma"] = False
    cfg["negocio"]["nit"] = "900.123.456-7"
    assert cliente.put("/api/config", json=cfg).status_code == 200

    despues = cliente.get(f"/api/cotizaciones/{c['id']}/versiones/{v['id']}").json()["snapshot"]["documento"]
    assert despues == antes
    nueva = cliente.post(f"/api/cotizaciones/{c['id']}/versiones").json()["snapshot"]["documento"]
    assert nueva["plantilla"] == "profesional"
    assert nueva["textos"]["cargo"] == "GERENTE"
    assert nueva["textos"]["total"] == "GRAN TOTAL"
    assert nueva["firma"] is None  # firma desactivada en la configuración


def test_no_hay_rutas_para_modificar_versiones(cliente: TestClient) -> None:
    c = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    v = cliente.post(f"/api/cotizaciones/{c['id']}/versiones").json()
    url = f"/api/cotizaciones/{c['id']}/versiones/{v['id']}"
    assert cliente.put(url, json={}).status_code in (404, 405)
    assert cliente.delete(url).status_code in (404, 405)
    assert cliente.get(url).json()["snapshot"] == v["snapshot"]


def test_el_orm_impide_modificar_versiones(app: FastAPI, cliente: TestClient) -> None:
    c = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    cliente.post(f"/api/cotizaciones/{c['id']}/versiones")
    bd: BaseDatos = app.state.bd
    with bd.sesion(escritura=True) as s:
        version = s.query(CotizacionVersion).one()
        version.total = 1
        with pytest.raises(VersionInmutable):
            s.flush()


def test_versiones_de_cotizacion_eliminada_o_ajena(cliente: TestClient) -> None:
    a = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    b = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    v = cliente.post(f"/api/cotizaciones/{a['id']}/versiones").json()
    assert cliente.get(f"/api/cotizaciones/{b['id']}/versiones/{v['id']}").status_code == 404
    cliente.delete(f"/api/cotizaciones/{a['id']}")
    assert cliente.post(f"/api/cotizaciones/{a['id']}/versiones").status_code == 404
    assert cliente.get(f"/api/cotizaciones/{a['id']}/versiones").status_code == 404
