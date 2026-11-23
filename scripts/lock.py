"""Genera requirements.lock y requirements-dev.lock con versiones exactas (incluidas las transitivas).

Usa el resolvedor de pip del .venv (`pip install --dry-run --report`), sin instalar nada.
Uso: make lock   (equivale a .venv/bin/python scripts/lock.py)
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PROYECTO = "cotizaciones-aluvidrios"
PIP_RESOLVER = [sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed", "--quiet"]


def resolver(objetivo: str) -> list[tuple[str, str]]:
    salida = subprocess.run(  # noqa: S603 - comando fijo, sin datos externos
        [*PIP_RESOLVER, "--report", "-", objetivo],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    reporte = json.loads(salida)
    paquetes = {
        (i["metadata"]["name"].lower().replace("_", "-"), i["metadata"]["version"])
        for i in reporte["install"]
        if i["metadata"]["name"].lower() != PROYECTO
    }
    return sorted(paquetes)


def escribir(nombre: str, paquetes: list[tuple[str, str]], descripcion: str) -> None:
    encabezado = [
        f"# {descripcion}",
        "# Generado con `make lock` (scripts/lock.py) desde pyproject.toml. No editar a mano.",
        f"# Python {platform.python_version()}",
    ]
    lineas = encabezado + [f"{n}=={v}" for n, v in paquetes]
    (RAIZ / nombre).write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"{nombre}: {len(paquetes)} paquetes")


if __name__ == "__main__":
    escribir("requirements.lock", resolver("."), "Producción (lo instala el Dockerfile)")
    escribir(
        "requirements-dev.lock", resolver(".[dev]"), "Desarrollo: producción + herramientas (`make install`)"
    )
