from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import cotizacion_cafelia


def test_crear_asigna_consecutivo(cliente: TestClient) -> None:
    r1 = cliente.post("/api/cotizaciones", json=cotizacion_cafelia())
    r2 = cliente.post("/api/cotizaciones", json=cotizacion_cafelia(proyecto="OTRO"))
    assert r1.status_code == 201
    assert (r1.json()["numero"], r2.json()["numero"]) == (1, 2)
    assert r1.json()["numero_texto"] == "001"
    assert r1.json()["total"] == 23_443_000 + 17_357_000
    assert r1.json()["version"] == 1


def test_obtener_y_editar_misma_cotizacion(cliente: TestClient) -> None:
    creada = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    datos = cotizacion_cafelia(cliente="Diego H.", empresa="Diseños y Acabados RM", version=creada["version"])
    r = cliente.put(f"/api/cotizaciones/{creada['id']}", json=datos)
    assert r.status_code == 200
    editada = r.json()
    assert editada["numero"] == creada["numero"]
    assert editada["empresa"] == "Diseños y Acabados RM"
    assert editada["version"] == 2
    assert cliente.get(f"/api/cotizaciones/{creada['id']}").json()["cliente"] == "Diego H."
    assert cliente.get("/api/cotizaciones").json()["total"] == 1


def test_conflicto_de_version(cliente: TestClient) -> None:
    creada = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    url = f"/api/cotizaciones/{creada['id']}"
    assert cliente.put(url, json=cotizacion_cafelia(version=1)).status_code == 200
    r = cliente.put(url, json=cotizacion_cafelia(cliente="Desde otro celular", version=1))
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == "version_desactualizada"
    assert "otro dispositivo" in r.json()["error"]["mensaje"]


def test_put_exige_version(cliente: TestClient) -> None:
    creada = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    r = cliente.put(f"/api/cotizaciones/{creada['id']}", json=cotizacion_cafelia())
    assert r.status_code == 422
    assert r.json()["error"]["campos"][0] == {"campo": "version", "mensaje": "Este campo es obligatorio."}


def test_total_manual_y_totales_alternativos(cliente: TestClient) -> None:
    datos = cotizacion_cafelia(
        total_manual=70_000_000,
        mostrar_total=False,
        totales_extra=[
            {"etiqueta": "TOTAL VIDRIO TRANSPARENTE", "valor": 7_000_000},
            {"etiqueta": "TOTAL CON VIDRIO ESPEJO", "valor": 7_900_000},
        ],
    )
    c = cliente.post("/api/cotizaciones", json=datos).json()
    assert c["total"] == 70_000_000
    assert c["total_mostrado"] == 7_000_000
    assert [t["etiqueta"] for t in c["totales_extra"]] == [
        "TOTAL VIDRIO TRANSPARENTE",
        "TOTAL CON VIDRIO ESPEJO",
    ]
    lista = cliente.get("/api/cotizaciones").json()["items"]
    assert lista[0]["total_mostrado"] == 7_000_000


def test_ocultar_total_exige_alternativo(cliente: TestClient) -> None:
    r = cliente.post("/api/cotizaciones", json=cotizacion_cafelia(mostrar_total=False))
    assert r.status_code == 422
    assert "total alternativo" in r.json()["error"]["mensaje"]


def test_validaciones_estrictas(cliente: TestClient) -> None:
    casos = [
        cotizacion_cafelia(cliente="x" * 151),
        cotizacion_cafelia(items=[{"detalle": "a", "cantidad": "", "valor": 12.5}]),
        cotizacion_cafelia(items=[{"detalle": "a", "cantidad": "", "valor": "1000"}]),
        cotizacion_cafelia(items=[{"detalle": "a", "cantidad": "", "valor": -1}]),
        cotizacion_cafelia(items=[{"detalle": "a"}] * 101),
        cotizacion_cafelia(campo_raro=1),
        cotizacion_cafelia(textos={"no_existe": "x"}),
        cotizacion_cafelia(plantilla_pdf="rara"),
        cotizacion_cafelia(fecha="14/11/2026"),
    ]
    for datos in casos:
        r = cliente.post("/api/cotizaciones", json=datos)
        assert r.status_code == 422, datos
        assert r.json()["error"]["codigo"] == "datos_invalidos"


def test_borrado_logico(cliente: TestClient) -> None:
    c = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    assert cliente.delete(f"/api/cotizaciones/{c['id']}").status_code == 204
    assert cliente.get(f"/api/cotizaciones/{c['id']}").status_code == 404
    assert cliente.get("/api/cotizaciones").json()["total"] == 0
    assert cliente.delete(f"/api/cotizaciones/{c['id']}").status_code == 404
    # El número no se reutiliza
    assert cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()["numero"] == 2
    # Sigue en el respaldo JSON, marcada
    respaldo = cliente.get("/api/export.json").json()
    assert respaldo["cotizaciones"][0]["eliminada_en"] is not None


def test_no_existe(cliente: TestClient) -> None:
    r = cliente.get("/api/cotizaciones/999")
    assert r.status_code == 404
    assert r.json()["error"]["mensaje"] == "La cotización no existe o fue eliminada."


def test_textos_personalizados_y_plantilla(cliente: TestClient) -> None:
    c = cliente.post(
        "/api/cotizaciones",
        json=cotizacion_cafelia(textos={"senor": "SEÑORES:"}, plantilla_pdf="profesional", dias_validez=8),
    ).json()
    assert c["textos"] == {"senor": "SEÑORES:"}
    assert c["plantilla_pdf"] == "profesional"
    assert c["dias_validez"] == 8
