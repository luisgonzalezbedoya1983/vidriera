from __future__ import annotations

from collections.abc import Iterator

from fastapi.testclient import TestClient

from tests.conftest import cotizacion_cafelia


def test_cabeceras_de_seguridad(anonimo: TestClient) -> None:
    r = anonimo.get("/")
    assert r.status_code == 200
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp
    assert "unsafe-inline" not in csp
    assert "frame-ancestors 'none'" in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert anonimo.get("/api/sesion").headers["cache-control"] == "no-store"


def test_index_sin_scripts_ni_estilos_en_linea(anonimo: TestClient) -> None:
    html = anonimo.get("/").text
    assert "<script>" not in html
    assert "<style" not in html
    assert "style=" not in html
    assert " on" + "click=" not in html


def test_estaticos_con_tipo_correcto(anonimo: TestClient) -> None:
    assert anonimo.get("/js/app.js").headers["content-type"].startswith("text/javascript")
    assert (
        anonimo.get("/manifest.webmanifest").headers["content-type"].startswith("application/manifest+json")
    )
    assert anonimo.get("/vendor/pdf-lib.min.js").status_code == 200
    assert anonimo.get("/img/logo.png").headers["content-type"] == "image/png"
    assert anonimo.get("/sw.js").status_code == 200


def test_cuerpo_demasiado_grande(cliente: TestClient) -> None:
    grande = cotizacion_cafelia(condiciones="x" * 300_000)
    r = cliente.post("/api/cotizaciones", json=grande)
    assert r.status_code == 413
    assert r.json()["error"]["mensaje"] == "La información enviada es demasiado grande."


def test_cuerpo_grande_sin_content_length(cliente: TestClient) -> None:
    def trozos() -> Iterator[bytes]:
        yield b'{"cliente": "' + b"x" * 200_000
        yield b"x" * 200_000 + b'"}'

    r = cliente.post("/api/cotizaciones", content=trozos(), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_origen_ajeno_bloqueado(cliente: TestClient) -> None:
    r = cliente.post(
        "/api/cotizaciones", json=cotizacion_cafelia(), headers={"Origin": "https://malo.example"}
    )
    assert r.status_code == 403
    r = cliente.post("/api/cotizaciones", json=cotizacion_cafelia(), headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403
    r = cliente.post("/api/cotizaciones", json=cotizacion_cafelia(), headers={"Origin": "http://testserver"})
    assert r.status_code == 201


def test_json_invalido(cliente: TestClient) -> None:
    r = cliente.post(
        "/api/cotizaciones", content=b"{no es json", headers={"content-type": "application/json"}
    )
    assert r.status_code == 422
    assert r.json()["error"]["codigo"] == "datos_invalidos"
