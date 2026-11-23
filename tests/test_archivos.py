"""Logo y firma por empresa: subida, validación, acceso y reproducción de versiones viejas."""

from __future__ import annotations

import hashlib
import io

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.core.errores import DatosInvalidos
from app.modules.empresas.imagenes import validar_imagen
from app.modules.usuarios.models import Rol
from tests.conftest import cotizacion_cafelia, crear_usuario, entrar


def imagen(formato: str, ancho: int = 200, alto: int = 100, color: str = "blue") -> bytes:
    salida = io.BytesIO()
    Image.new("RGB", (ancho, alto), color).save(salida, format=formato)
    return salida.getvalue()


@pytest.mark.parametrize(("formato", "mime"), [("PNG", "image/png"), ("JPEG", "image/jpeg")])
def test_validar_imagen_lee_dimensiones(formato: str, mime: str) -> None:
    info = validar_imagen(imagen(formato, 321, 123), 512 * 1024)
    assert (info.mime, info.ancho, info.alto) == (mime, 321, 123)


@pytest.mark.parametrize(
    ("datos", "mensaje"),
    [
        (b"", "vacío"),
        (b"GIF89a" + b"\x00" * 20, "PNG o JPEG"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "PNG o JPEG"),
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 4, "PNG o JPEG"),
        (b"\xff\xd8\xff\xe0\x00\x10JFIF", "PNG o JPEG"),
    ],
)
def test_validar_imagen_rechaza(datos: bytes, mensaje: str) -> None:
    with pytest.raises(DatosInvalidos, match=mensaje):
        validar_imagen(datos, 512 * 1024)


def test_validar_imagen_dimensiones_y_tamano() -> None:
    with pytest.raises(DatosInvalidos, match="Dimensiones"):
        validar_imagen(imagen("PNG", 8, 8), 512 * 1024)
    with pytest.raises(DatosInvalidos, match="KB"):
        validar_imagen(b"\x89PNG\r\n\x1a\n" + b"\x00" * 2000, 1024)


def test_firma_ya_no_es_publica(anonimo: TestClient) -> None:
    assert anonimo.get("/img/firma.png").status_code == 404
    assert anonimo.get("/img/logo.png").status_code == 200  # el logo de la app sí (marca)
    assert anonimo.get("/api/empresa/firma").status_code == 401


def test_subir_ver_y_quitar(cliente: TestClient) -> None:
    sembrado = cliente.get("/api/empresa/logo")  # cargado por la migración
    assert sembrado.status_code == 200
    assert sembrado.headers["content-type"] == "image/png"
    assert sembrado.headers["cache-control"] == "private, no-cache"
    etag = sembrado.headers["etag"]
    assert cliente.get("/api/empresa/logo", headers={"If-None-Match": etag}).status_code == 304

    nuevo = imagen("JPEG", 400, 250)
    r = cliente.put("/api/empresa/logo", content=nuevo, headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 200
    assert r.json()["mime"] == "image/jpeg"
    assert r.json()["ancho"] == 400
    assert cliente.get("/api/empresa/logo").content == nuevo
    vigentes = {a["tipo"]: a for a in cliente.get("/api/empresa/archivos").json()}
    assert vigentes["logo"]["sha256"] == hashlib.sha256(nuevo).hexdigest()

    assert cliente.delete("/api/empresa/logo").status_code == 204
    assert cliente.get("/api/empresa/logo").status_code == 404
    assert cliente.get("/api/empresa/inventado").status_code == 422


def test_subida_invalida(cliente: TestClient) -> None:
    r = cliente.put("/api/empresa/logo", content=b"GIF89a....", headers={"Content-Type": "image/png"})
    assert r.status_code == 422
    r = cliente.put("/api/empresa/firma", content=imagen("PNG"), headers={"Content-Type": "image/gif"})
    assert r.status_code == 422
    grande = imagen("PNG", 1200, 1200) + b"\x00" * (600 * 1024)
    r = cliente.put("/api/empresa/firma", content=grande, headers={"Content-Type": "image/png"})
    assert r.status_code == 413
    # el límite general (256 KB) no aplica a logo/firma, que admiten hasta 512 KB
    mediano = imagen("PNG", 16, 16) + b"\x00" * (300 * 1024)
    assert (
        cliente.put("/api/empresa/firma", content=mediano, headers={"Content-Type": "image/png"}).status_code
        == 200
    )


def test_acceso_cruzado_por_sha(cliente: TestClient, otra_empresa: TestClient) -> None:
    sha = cliente.get("/api/empresa/archivos").json()[0]["sha256"]
    assert cliente.get(f"/api/empresa/archivos/{sha}").status_code == 200
    assert otra_empresa.get(f"/api/empresa/archivos/{sha}").status_code == 404
    assert otra_empresa.get("/api/empresa/archivos/corto").status_code == 404


def test_version_vieja_conserva_logo_y_firma(cliente: TestClient) -> None:
    """Cambiar o quitar el logo después no altera el PDF de una versión ya enviada."""
    c = cliente.post("/api/cotizaciones", json=cotizacion_cafelia()).json()
    v1 = cliente.post(f"/api/cotizaciones/{c['id']}/versiones").json()
    doc1 = v1["snapshot"]["documento"]
    logo_viejo = cliente.get(f"/api/empresa/archivos/{doc1['logo']['sha256']}").content
    firma_vieja = cliente.get(f"/api/empresa/archivos/{doc1['firma']['sha256']}").content
    assert doc1["logo"]["mime"] == "image/png"

    nuevo = imagen("PNG", 300, 120, "red")
    cliente.put("/api/empresa/logo", content=nuevo, headers={"Content-Type": "image/png"})
    cliente.delete("/api/empresa/firma")

    guardada = cliente.get(f"/api/cotizaciones/{c['id']}/versiones/{v1['id']}").json()["snapshot"][
        "documento"
    ]
    assert guardada == doc1
    assert cliente.get(f"/api/empresa/archivos/{doc1['logo']['sha256']}").content == logo_viejo
    assert cliente.get(f"/api/empresa/archivos/{doc1['firma']['sha256']}").content == firma_vieja
    r = cliente.get(f"/api/empresa/archivos/{doc1['logo']['sha256']}")
    assert "immutable" in r.headers["cache-control"]

    doc2 = cliente.post(f"/api/cotizaciones/{c['id']}/versiones").json()["snapshot"]["documento"]
    assert doc2["logo"]["sha256"] == hashlib.sha256(nuevo).hexdigest()
    assert doc2["firma"] is None
    # volver a subir el logo viejo lo reactiva sin duplicarlo
    cliente.put("/api/empresa/logo", content=logo_viejo, headers={"Content-Type": "image/png"})
    assert cliente.get("/api/empresa/logo").content == logo_viejo


def test_vendedor_ve_pero_no_cambia(app: FastAPI, cliente: TestClient) -> None:
    crear_usuario(app, "vendedor1", rol=Rol.VENDEDOR)
    v = entrar(app, "vendedor1")
    assert v.get("/api/empresa/logo").status_code == 200
    assert (
        v.put("/api/empresa/logo", content=imagen("PNG"), headers={"Content-Type": "image/png"}).status_code
        == 403
    )
