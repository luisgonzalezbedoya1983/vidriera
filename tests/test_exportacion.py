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
    assert datos["formato"] == 2
    assert datos["configuracion"]["ciudad"] == "Pereira"
    cot = datos["cotizaciones"][0]
    assert cot["empresa"] == "Diseños MT"
    assert cot["totales_extra"] == [{"etiqueta": "TOTAL ESPEJO", "valor": 5, "antes_del_total": False}]
    assert cot["items"][1]["cantidad"] == 2
    assert cot["items"][1]["valor_unitario"] == 8_678_500
    assert cot["items"][1]["subtotal"] == 17_357_000
    assert cot["versiones"][0]["snapshot"]["documento"]["empresa"] == "Diseños MT"
    assert len(datos["catalogo"]) >= 6


def test_export_csv_para_excel(cliente: TestClient) -> None:
    cliente.post(
        "/api/cotizaciones",
        json=cotizacion_cafelia(
            cliente='=HYPERLINK("http://malo")',
            empresa="Diseños MT",
            totales_extra=[
                {"etiqueta": "IVA 19%", "valor": 19, "antes_del_total": True},
                {"etiqueta": "TOTAL CON VIDRIO ESPEJO", "valor": 7_900_000},
            ],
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
    assert fila["Subtotal, descuento e IVA"] == "IVA 19%: $19"
    assert "2 × $8.678.500 = $17.357.000" in fila["Ítems"]


def test_export_csv_por_item(cliente: TestClient) -> None:
    items = [
        {"detalle": "=Ventana\n1.20x1.50", "cantidad": 3, "valor_unitario": 1000},
        {"detalle": "Sin valor"},
    ]
    cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items))
    r = cliente.get("/api/export_items.csv")
    assert r.content.startswith(b"\xef\xbb\xbf")
    filas = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
    assert [(f["Ítem"], f["Cantidad"], f["Valor unitario"], f["Subtotal"]) for f in filas] == [
        ("1", "3", "1000", "3000"),
        ("2", "1", "", ""),
    ]
    assert filas[0]["Detalle"].startswith("'=")
