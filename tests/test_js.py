"""Pruebas de JavaScript (tests/js/*.test.mjs) con JavaScriptCore de macOS o Node (se omiten si no hay)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")
NODE = shutil.which("node")
ARCHIVOS = sorted((RAIZ / "tests" / "js").glob("*.test.mjs"))


@pytest.mark.skipif(not (JSC.exists() or NODE), reason="no hay JavaScriptCore ni Node")
@pytest.mark.parametrize("archivo", ARCHIVOS, ids=lambda p: p.name)
def test_js(archivo: Path) -> None:
    orden = [str(JSC), "-m", str(archivo)] if JSC.exists() else [str(NODE), str(archivo)]
    r = subprocess.run(orden, cwd=RAIZ, capture_output=True, text=True, timeout=60)  # noqa: S603
    assert r.returncode == 0, r.stdout + r.stderr
    assert "pruebas JS pasaron" in r.stdout
    assert "FALLA" not in r.stdout
