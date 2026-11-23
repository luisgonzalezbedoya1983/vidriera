from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import cotizacion_cafelia

DETALLE = "Ventana corrediza en aluminio ref 744 color blanco, vidrio transparente 4 mm"


def items(
    *detalles: str, valor: int | None = 1_000_000, cantidad: str = "1.20x1.50=1"
) -> list[dict[str, Any]]:
    return [{"detalle": d, "cantidad": cantidad, "valor": valor} for d in detalles]


def buscar(c: TestClient, q: str, **params: Any) -> list[dict[str, Any]]:
    return list(c.get("/api/catalogo", params={"q": q, "limit": 50, **params}).json()["items"])


def test_semilla_inicial(cliente: TestClient) -> None:
    todos = cliente.get("/api/catalogo", params={"limit": 50}).json()
    assert todos["total"] == 6
    textos = [p["texto"] for p in todos["items"]]
    assert (
        "Ventana en escuadra en aluminio ref 744 color blanco 4 cuerpos, vidrio transparente 4 mm" in textos
    )
    assert all("267x" not in t and "x 139" not in t for t in textos)  # sin medidas metidas en el texto


def test_aprende_al_guardar_sin_guardar_medidas(cliente: TestClient) -> None:
    cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items(DETALLE, valor=1_700_000)))
    encontrados = buscar(cliente, "corrediza")
    assert len(encontrados) == 1
    p = encontrados[0]
    assert p["texto"] == DETALLE
    assert p["veces_usado"] == 1
    assert p["ultimo_valor"] == 1_700_000
    assert p["origen"] == "cotizacion"
    assert p["ultimo_uso"] is not None
    assert "1.20x1.50" not in str(cliente.get("/api/catalogo", params={"limit": 100}).json())


def test_deduplica_por_texto_normalizado(cliente: TestClient) -> None:
    cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items(DETALLE)))
    variante = "  VENTANA corrediza en aluminio   ref 744 color blanco, vidrio transparente 4 mm "
    cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items(variante, valor=2_000_000)))
    encontrados = buscar(cliente, "corrediza")
    assert len(encontrados) == 1
    assert encontrados[0]["veces_usado"] == 2
    assert encontrados[0]["ultimo_valor"] == 2_000_000


def test_guardar_de_nuevo_no_infla_el_contador(cliente: TestClient) -> None:
    c = cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items(DETALLE))).json()
    for _ in range(3):
        actual = cliente.get(f"/api/cotizaciones/{c['id']}").json()
        cliente.put(
            f"/api/cotizaciones/{c['id']}",
            json=cotizacion_cafelia(items=items(DETALLE, valor=1_500_000), version=actual["version"]),
        )
    p = buscar(cliente, "corrediza")[0]
    assert p["veces_usado"] == 1
    assert p["ultimo_valor"] == 1_500_000


def test_eliminado_no_vuelve(cliente: TestClient) -> None:
    cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items(DETALLE)))
    pid = buscar(cliente, "corrediza")[0]["id"]
    assert cliente.delete(f"/api/catalogo/{pid}").status_code == 204
    cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items(DETALLE)))
    assert buscar(cliente, "corrediza") == []
    assert buscar(cliente, "corrediza", incluir_ocultos=True) == []
    assert cliente.put(f"/api/catalogo/{pid}", json={"texto": DETALLE}).status_code == 404
    # Agregarlo a mano lo recupera
    r = cliente.post("/api/catalogo", json={"texto": DETALLE})
    assert r.status_code == 200
    assert r.json()["id"] == pid


def test_oculto_no_se_sugiere_ni_se_desoculta(cliente: TestClient) -> None:
    cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items(DETALLE)))
    p = buscar(cliente, "corrediza")[0]
    r = cliente.put(f"/api/catalogo/{p['id']}", json={"texto": p["texto"], "oculto": True})
    assert r.status_code == 200
    cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items(DETALLE)))
    assert buscar(cliente, "corrediza") == []
    ocultos = buscar(cliente, "corrediza", incluir_ocultos=True)
    assert ocultos[0]["oculto"] is True
    assert ocultos[0]["veces_usado"] == 2


def test_busqueda_sin_tildes_y_orden(cliente: TestClient) -> None:
    assert [p["texto"][:9] for p in buscar(cliente, "ventaneria")] == ["Ventanerí"]
    assert len(buscar(cliente, "ALFAJIAS")) == 1
    assert len(buscar(cliente, "acrílico mesón")) == 1
    # favorito primero, luego más usado
    cliente.post(
        "/api/cotizaciones", json=cotizacion_cafelia(items=items("Ventana proyectante ref 744 negra"))
    )
    cliente.post(
        "/api/cotizaciones", json=cotizacion_cafelia(items=items("Ventana proyectante ref 744 negra"))
    )
    primero = buscar(cliente, "ventana")[0]
    assert primero["texto"] == "Ventana proyectante ref 744 negra"
    otro = buscar(cliente, "escuadra")[0]
    cliente.put(f"/api/catalogo/{otro['id']}", json={"texto": otro["texto"], "favorito": True})
    assert buscar(cliente, "ventana")[0]["id"] == otro["id"]


def test_limite_por_defecto_es_6(cliente: TestClient) -> None:
    for i in range(8):
        cliente.post("/api/catalogo", json={"texto": f"Vidrio templado {i} mm"})
    r = cliente.get("/api/catalogo", params={"q": "vidrio templado"}).json()
    assert r["total"] == 8
    assert len(r["items"]) == 6


def test_crear_editar_y_choques(cliente: TestClient) -> None:
    r = cliente.post("/api/catalogo", json={"texto": "Espejo biselado 4 mm", "ultimo_valor": 250_000})
    assert r.status_code == 201
    assert r.json()["origen"] == "manual"
    assert cliente.post("/api/catalogo", json={"texto": "ESPEJO  biselado 4 mm"}).status_code == 409
    pid = r.json()["id"]
    r = cliente.put(f"/api/catalogo/{pid}", json={"texto": "Espejo biselado 5 mm", "favorito": True})
    assert r.status_code == 200
    assert r.json()["favorito"] is True
    otro = cliente.post("/api/catalogo", json={"texto": "Espejo flotado 4 mm"}).json()
    choque = cliente.put(f"/api/catalogo/{otro['id']}", json={"texto": "espejo biselado 5 MM"})
    assert choque.status_code == 409
    assert cliente.post("/api/catalogo", json={"texto": "  a "}).status_code == 422
