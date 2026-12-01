"""Las plantillas de PDF (JavaScript) se ejecutan con JavaScriptCore de macOS o con Node, si hay alguno.

- Documentos de esquema 1 y 2 (versiones enviadas antes de la 0.5.0): 3 columnas. La clásica produce el mismo
  PDF que `makePdf` del prototipo (index.html de la raíz), comparando los flujos de contenido descomprimidos
  (solo cambia la fecha de creación), y las dos plantillas dan lo mismo que en la 0.4.0.
- Documentos de esquema 3: 4 columnas en las dos plantillas, sin textos montados ni fuera del borde.
Si no hay motor de JavaScript, las pruebas se omiten.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import zlib
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import cotizacion_cafelia

RAIZ = Path(__file__).resolve().parents[1]
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")
NODE = shutil.which("node")
PROTOTIPO = RAIZ / "index.html"

pytestmark = pytest.mark.skipif(not (JSC.exists() or NODE), reason="no hay JavaScriptCore ni Node")

MEDIDAS = "\n".join(f"{1 + (i % 5) / 10:.2f}x{1 + (i % 3) / 5:.2f}=1" for i in range(18))


def _ejecutar(args: list[str]) -> str:
    salida = subprocess.run(args, cwd=RAIZ, capture_output=True, text=True, timeout=120, check=True)  # noqa: S603
    return salida.stdout


def generar(documento: dict[str, Any], tmp: Path, nombre: str) -> Path:
    entrada, pdf = tmp / f"{nombre}.json", tmp / f"{nombre}.pdf"
    entrada.write_text(json.dumps(documento), encoding="utf-8")
    script = "scripts/pdf/generar.mjs"
    if JSC.exists():
        _ejecutar([str(JSC), "-m", script, "--", str(entrada), str(pdf)])
    else:
        _ejecutar([str(NODE), script, str(entrada), str(pdf)])
    return pdf


def flujos(pdf: Path) -> list[bytes]:
    """Flujos descomprimidos, sin la fecha de creación ni la tabla XRef (solo posiciones en el archivo, que
    cambian con lo que mida la fecha comprimida)."""
    datos = pdf.read_bytes()
    salida = []
    for m in re.finditer(rb"stream\r?\n(.*?)\nendstream", datos, re.S):
        if b"/XRef" in datos[datos.rfind(b" obj", 0, m.start()) : m.start()]:
            continue
        try:
            # decompressobj: los datos comprimidos pueden terminar en un byte igual a un salto de línea
            contenido = zlib.decompressobj().decompress(m.group(1))
        except zlib.error:
            contenido = m.group(1)
        salida.append(re.sub(rb"D:\d{14}Z", b"", contenido))  # fechas de creación/modificación
    return salida


def paginas(pdf: Path) -> int:
    m = re.search(rb"/Type /Pages\s*/Kids \[[^\]]*\]\s*/Count (\d+)", b"".join(flujos(pdf)))
    assert m, "no se encontró el árbol de páginas"
    return int(m.group(1))


def documento(cliente: TestClient, items: list[dict[str, Any]], **cambios: Any) -> dict[str, Any]:
    r = cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items, **cambios))
    assert r.status_code == 201, r.text
    v = cliente.post(f"/api/cotizaciones/{r.json()['id']}/versiones").json()
    return dict(v["snapshot"]["documento"])


def a_esquema_2(doc: dict[str, Any]) -> dict[str, Any]:
    """El mismo documento como lo guardaba la 0.4.0: cantidad en texto y valor = total de la línea."""
    textos = {k: v for k, v in doc["textos"].items() if k != "col_unitario"}
    items = [
        {
            "detalle": "Ventana en aluminio ref 744 color negro con adaptador y pisa vidrio plano",
            "cantidad": "6.85x3.40=1\n6.00x.80=1",
            "valor": 23_443_000,
        },
        {"detalle": "Puerta ventana ref 7038 cuadrado monumental", "cantidad": "2", "valor": 17_357_000},
        {"detalle": "Ventanería en aluminio ref 8025", "cantidad": "18 unidades\n" + MEDIDAS, "valor": 1},
        {"detalle": "Sin valor", "cantidad": "", "valor": None},
        {"detalle": "", "cantidad": "", "valor": None},
    ]
    return {**doc, "esquema": 2, "textos": textos, "items": items, "total": 40_800_001, "totales_extra": []}


# ------------------------------------------------------------------ documentos de 3 columnas (esquema 1 y 2)
@pytest.mark.skipif(
    not JSC.exists() or not PROTOTIPO.exists(), reason="requiere JavaScriptCore y el prototipo"
)
def test_clasica_identica_al_prototipo(cliente: TestClient, tmp_path: Path) -> None:
    doc = a_esquema_2(documento(cliente, [{"detalle": "a"}]))
    nuestro = generar(doc, tmp_path, "nuestro")

    # makePdf original del prototipo, sin modificar, con los mismos datos
    lineas = PROTOTIPO.read_text(encoding="utf-8").split("\n")
    assert lineas[306].startswith("const bytes=")
    harness = "\n".join(
        [
            "var self=globalThis; load('public/vendor/pdf-lib.min.js');",
            lineas[173],
            *lineas[175:189],
            "let cfg={...DEF};",
            *lineas[306:361],
            "(async()=>{const x=JSON.parse(readFile(arguments[0]));"
            "writeFile(arguments[1],await makePdf(x))})()"
            ".catch(e=>print('ERR',e));",
        ]
    )
    (tmp_path / "proto.js").write_text(harness, encoding="utf-8")
    x = {
        "num": doc["numero"],
        "proyecto": doc["proyecto"],
        "cliente": doc["cliente"],
        "cedula": doc["cedula"],
        "ciudad": doc["ciudad"],
        "fecha": doc["fecha"],
        "intro": doc["intro"],
        "cond": doc["condiciones"],
        "totalManual": "",
        "items": [
            {"d": i["detalle"], "c": i["cantidad"], "t": "" if i["valor"] is None else str(i["valor"])}
            for i in doc["items"]
        ],
    }
    (tmp_path / "proto.json").write_text(json.dumps(x), encoding="utf-8")
    original = tmp_path / "original.pdf"
    _ejecutar([str(JSC), str(tmp_path / "proto.js"), "--", str(tmp_path / "proto.json"), str(original)])

    assert flujos(nuestro) == flujos(original)
    assert paginas(nuestro) == 2


# sha256 de los flujos que produce el código de la 0.4.0 (commit cfb5ad9) con tests/datos/documento_v2.json
# y la firma genérica de app/modules/empresas/semillas/firma.png
HUELLAS_V2 = {
    "clasica": "9983949c80301cdcdae411ece0f1248818668ccd06ef20772619823c4dbe74e0",
    "profesional": "2194a64089087d689e3bf3761254e05c46596c54f67ced81366f98ceb92e59a6",
}


@pytest.mark.skipif(not JSC.exists(), reason="la huella se calculó con JavaScriptCore")
@pytest.mark.parametrize("plantilla", sorted(HUELLAS_V2))
def test_documentos_viejos_salen_identicos_a_la_0_4_0(plantilla: str, tmp_path: Path) -> None:
    doc = json.loads((RAIZ / "tests/datos/documento_v2.json").read_text(encoding="utf-8"))
    for esquema in (1, 2):
        pdf = generar({**doc, "plantilla": plantilla, "esquema": esquema}, tmp_path, f"v{esquema}")
        assert hashlib.sha256(b"\0".join(flujos(pdf))).hexdigest() == HUELLAS_V2[plantilla]


# ---------------------------------------------------------------------------- 4 columnas (esquema 3)
# Anchos de Helvetica (AFM, milésimas) para revisar que los montos no se monten ni se salgan.
ANCHO = {**dict.fromkeys("0123456789$", 556), ".": 278}
COLUMNAS = {  # borde izquierdo de Cantidad, Valor unitario y Total, y borde derecho de la tabla
    "clasica": (290, 350, 453, 556),
    "profesional": (316, 372, 468, 564),
}


def textos_pdf(pdf: Path) -> list[list[tuple[float, float, float, str]]]:
    """Por página: (x, y desde arriba, tamaño, texto) en el orden en que se dibujan."""
    salida = []
    for flujo in flujos(pdf):
        piezas = re.findall(rb"/\S+ ([\d.]+) Tf\n.*?1 0 0 1 (\S+) (\S+) Tm\n<([0-9A-F]*)> Tj", flujo, re.S)
        if piezas:
            salida.append(
                [
                    (float(x), 792 - float(y), float(t), bytes.fromhex(h.decode()).decode("cp1252"))
                    for t, x, y, h in piezas
                ]
            )
    return salida


def plano(pdf: Path) -> list[str]:
    return [t for pagina in textos_pdf(pdf) for *_, t in pagina]


def assert_montos_en_su_columna(pdf: Path, plantilla: str) -> int:
    """Cada monto cabe dentro de una sola columna (Valor unitario o Total). Devuelve cuántos revisó."""
    _, c_unit, c_total, derecha = COLUMNAS[plantilla]
    revisados = 0
    for pagina in textos_pdf(pdf):
        for x, _y, tamano, texto in pagina:
            if not re.fullmatch(r"\$[\d.]+", texto):
                continue
            fin = x + sum(ANCHO[c] for c in texto) * tamano / 1000
            izq, der = (c_total, derecha) if x >= c_total else (c_unit, c_total)
            assert izq <= x < fin <= der, (texto, x, fin)
            revisados += 1
    return revisados


@pytest.mark.parametrize("plantilla", ["clasica", "profesional"])
def test_cuatro_columnas(cliente: TestClient, tmp_path: Path, plantilla: str) -> None:
    items = [
        {"detalle": "Ventana proyectante ref 744\n1.20x1.50=3", "cantidad": 3, "valor_unitario": 123_456_789},
        {"detalle": "Espejo sin valor", "cantidad": 41},
        {"detalle": "", "cantidad": 99},
    ]
    doc = documento(cliente, items, plantilla_pdf=plantilla, textos={"col_unitario": "Vr. unitario"})
    assert doc["plantilla"] == plantilla
    pdf = generar(doc, tmp_path, plantilla)
    textos = plano(pdf)
    enc = [textos.index(t) for t in ("Detalle", "Cantidad", "Vr. unitario", "Total")]
    assert enc == sorted(enc)
    fila = textos[enc[-1] + 1 :]
    esperado = ["Ventana proyectante ref 744", "3", "$123.456.789", "$370.370.367", "1.20x1.50=3"]
    assert [t for t in fila if t in esperado] == [*esperado, "$370.370.367"]  # al final, el TOTAL
    assert "41" in textos
    assert "99" not in textos  # sin detalle ni valor no es un ítem
    assert assert_montos_en_su_columna(pdf, plantilla) == 3


@pytest.mark.parametrize("plantilla", ["clasica", "profesional"])
def test_filas_antes_y_despues_del_total(cliente: TestClient, tmp_path: Path, plantilla: str) -> None:
    filas = [
        {"etiqueta": "ALTERNATIVO UNO", "valor": 900},
        {"etiqueta": "SUBTOTAL", "valor": 100, "antes_del_total": True},
        {"etiqueta": "DESCUENTO", "valor": 10, "antes_del_total": True},
        {"etiqueta": "ALTERNATIVO DOS", "valor": 800},
        {"etiqueta": "IVA 19%", "valor": 17, "antes_del_total": True},
    ]
    items = [{"detalle": "Espejo", "cantidad": 2, "valor_unitario": 50}]
    doc = documento(cliente, items, plantilla_pdf=plantilla, total_manual=107, totales_extra=filas)
    textos = plano(generar(doc, tmp_path, plantilla))
    orden = ["SUBTOTAL", "$100", "DESCUENTO", "$10", "IVA 19%", "$17", "TOTAL", "$107"]
    orden += ["ALTERNATIVO UNO", "$900", "ALTERNATIVO DOS", "$800"]
    desde = textos.index("SUBTOTAL")
    assert textos[desde : desde + len(orden)] == orden
    sin_total = plano(generar({**doc, "mostrar_total": False}, tmp_path, "sin_total"))
    assert "TOTAL" not in sin_total
    assert "$107" not in sin_total


@pytest.mark.parametrize("plantilla", ["clasica", "profesional"])
def test_valores_enormes_y_varias_paginas(cliente: TestClient, tmp_path: Path, plantilla: str) -> None:
    items = [
        {
            "detalle": f"Ventanería número {n} en aluminio ref 8025\n{MEDIDAS}",
            "cantidad": 100_000 if n == 1 else 1,
            "valor_unitario": 9_999_999 if n == 1 else 999_999_999_999,
        }
        for n in range(1, 13)
    ]
    filas = [{"etiqueta": "TOTAL CON VIDRIO ESPEJO TEMPLADO DE SEGURIDAD Y MARCO", "valor": 999_999_999_999}]
    textos = {
        "col_unitario": "Valor unitario de cada pieza instalada en obra",
        "col_cantidad": "Cant. solicitada",
    }
    doc = documento(cliente, items, plantilla_pdf=plantilla, totales_extra=filas, textos=textos)
    pdf = generar(doc, tmp_path, plantilla)
    assert paginas(pdf) >= 4
    assert assert_montos_en_su_columna(pdf, plantilla) == 12 * 2 + 2
    for pagina in textos_pdf(pdf):
        assert all(0 < y < 770 for _, y, _, _ in pagina)
    todo = plano(pdf)
    for linea in MEDIDAS.splitlines():
        assert todo.count(linea) >= 12  # ninguna medida se pierde al partir páginas


def test_profesional_y_clasica_con_todo(cliente: TestClient, tmp_path: Path) -> None:
    doc = documento(
        cliente,
        cotizacion_cafelia()["items"],
        empresa="Diseños y Acabados RM",
        plantilla_pdf="profesional",
        mostrar_total=False,
        totales_extra=[{"etiqueta": "TOTAL CON VIDRIO ESPEJO TEMPLADO DE SEGURIDAD", "valor": 7_900_000}],
    )
    pdf = generar(doc, tmp_path, "profesional")
    assert pdf.read_bytes().startswith(b"%PDF-")
    assert paginas(pdf) >= 1
    clasica = generar({**doc, "plantilla": "clasica"}, tmp_path, "clasica")
    assert clasica.read_bytes().startswith(b"%PDF-")
