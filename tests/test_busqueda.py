from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import cotizacion_cafelia


@pytest.fixture
def con_datos(cliente: TestClient) -> TestClient:
    cliente.post("/api/cotizaciones", json=cotizacion_cafelia(cedula="1088123456"))
    cliente.post(
        "/api/cotizaciones",
        json=cotizacion_cafelia(
            cliente="Marta Ríos", empresa="Diseños y Acabados RM", proyecto="", fecha="2026-11-12"
        ),
    )
    return cliente


def numeros(c: TestClient, q: str) -> list[int]:
    return sorted(x["numero"] for x in c.get("/api/cotizaciones", params={"q": q}).json()["items"])


@pytest.mark.parametrize(
    ("q", "esperado"),
    [
        ("hernández", [1]),
        ("hernandez", [1]),
        ("HERNANDEZ", [1]),
        ("  diego   HERNÁNDEZ ", [1]),
        ("1088", [1]),
        ("cafelia", [1]),
        ("002", [2]),
        ("14 nov", [1]),
        ("2026-11-12", [2]),
        ("12/11/2026", [2]),
        ("disenos", [2]),
        ("acabados rm", [2]),
        ("rios", [2]),
        ("nov 2026", [1, 2]),
        ("pereira", []),
        ("%", []),
        ("_", []),
    ],
)
def test_busqueda(con_datos: TestClient, q: str, esperado: list[int]) -> None:
    assert numeros(con_datos, q) == esperado


def test_orden_por_ultima_modificacion(con_datos: TestClient) -> None:
    c1 = con_datos.get("/api/cotizaciones/1").json()
    con_datos.put("/api/cotizaciones/1", json=cotizacion_cafelia(version=c1["version"]))
    assert [x["numero"] for x in con_datos.get("/api/cotizaciones").json()["items"]] == [1, 2]


def test_paginacion(con_datos: TestClient) -> None:
    r = con_datos.get("/api/cotizaciones", params={"limit": 1, "offset": 1}).json()
    assert r["total"] == 2
    assert len(r["items"]) == 1
