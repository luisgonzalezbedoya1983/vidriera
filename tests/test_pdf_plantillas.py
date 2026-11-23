"""Las plantillas de PDF (JavaScript) se ejecutan con JavaScriptCore de macOS o con Node, si hay alguno.

- La plantilla clásica produce el mismo PDF que `makePdf` del prototipo (index.html de la raíz),
  comparando los flujos de contenido descomprimidos (solo cambia la fecha de creación del archivo).
- La profesional genera un PDF válido de una o varias páginas.
Si no hay motor de JavaScript, las pruebas se omiten.
"""

from __future__ import annotations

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
    datos = pdf.read_bytes()
    salida = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", datos, re.S):
        try:
            contenido = zlib.decompress(m.group(1))
        except zlib.error:
            contenido = m.group(1)
        salida.append(re.sub(rb"D:\d{14}Z", b"", contenido))  # fechas de creación/modificación
    return salida


def paginas(pdf: Path) -> int:
    m = re.search(rb"/Type /Pages\s*/Kids \[[^\]]*\]\s*/Count (\d+)", b"".join(flujos(pdf)))
    assert m, "no se encontró el árbol de páginas"
    return int(m.group(1))


def documento(cliente: TestClient, **cambios: Any) -> dict[str, Any]:
    items = cotizacion_cafelia()["items"]
    items.append(
        {"detalle": "Ventanería en aluminio ref 8025", "cantidad": "18 unidades\n" + MEDIDAS, "valor": 1}
    )
    c = cliente.post("/api/cotizaciones", json=cotizacion_cafelia(items=items, **cambios)).json()
    v = cliente.post(f"/api/cotizaciones/{c['id']}/versiones").json()
    return dict(v["snapshot"]["documento"])


@pytest.mark.skipif(
    not JSC.exists() or not PROTOTIPO.exists(), reason="requiere JavaScriptCore y el prototipo"
)
def test_clasica_identica_al_prototipo(cliente: TestClient, tmp_path: Path) -> None:
    doc = documento(cliente)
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


def test_profesional_y_extras(cliente: TestClient, tmp_path: Path) -> None:
    doc = documento(
        cliente,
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
