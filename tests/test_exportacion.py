from __future__ import annotations

import csv
import io

from fastapi.testclient import TestClient

from tests.conftest import cotizacion_cafelia


def test_export_json(cliente: TestClient) -> None:
    c = cliente.post(
        "/api/cotizaciones",
        json=cotizacion_cafelia(
            empresa="Diseños MT", totales_extra=[{"etiqueta": "TOTAL ESPEJO", "valor": 5}]
        ),
    ).json()
    cliente.post(f"/api/cotizaciones/{c['id']}/versiones")
    r = cliente.get("/api/export.json")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "no-store"
    datos = r.json()
    assert datos["formato"] == 1
    assert datos["configuracion"]["ciudad"] == "Pereira"
    cot = datos["cotizaciones"][0]
    assert cot["empresa"] == "Diseños MT"
    assert cot["totales_extra"] == [{"etiqueta": "TOTAL ESPEJO", "valor": 5}]
    assert cot["versiones"][0]["snapshot"]["documento"]["empresa"] == "Diseños MT"
    assert len(datos["catalogo"]) >= 6


def test_export_csv_para_excel(cliente: TestClient) -> None:
    cliente.post(
        "/api/cotizaciones",
        json=cotizacion_cafelia(
            cliente='=HYPERLINK("http://malo")',
            empresa="Diseños MT",
            totales_extra=[{"etiqueta": "TOTAL CON VIDRIO ESPEJO", "valor": 7_900_000}],
        ),
    )
    borrada = cliente.post("/api/cotizaciones", json=cotizacion_cafelia(proyecto="BORRADA")).json()
    cliente.delete(f"/api/cotizaciones/{borrada['id']}")
    r = cliente.get("/api/export.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert r.content.startswith(b"\xef\xbb\xbf")  # BOM UTF-8
    texto = r.content.decode("utf-8-sig")
    filas = list(csv.reader(io.StringIO(texto), delimiter=";"))
    assert filas[0][:5] == ["Número", "Fecha", "Cliente", "Empresa", "Cédula/NIT"]
    assert len(filas) == 2  # la eliminada no sale
    fila = dict(zip(filas[0], filas[1], strict=True))
    assert fila["Número"] == "001"
    assert fila["Cliente"].startswith("'=")  # protegido contra fórmulas
    assert fila["Empresa"] == "Diseños MT"
    assert fila["Total"] == "40800000"
    assert fila["Totales alternativos"] == "TOTAL CON VIDRIO ESPEJO: $7.900.000"
    assert "$23.443.000" in fila["Ítems"]
