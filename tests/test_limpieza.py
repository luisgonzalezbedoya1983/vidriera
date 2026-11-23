"""El catálogo nunca guarda medidas (mismos casos que la versión de JavaScript)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.modules.catalogo.limpieza import sin_medidas

CASOS = json.loads((Path(__file__).parent / "datos" / "medidas.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c["texto"][:40] or "vacío")
def test_sin_medidas(caso: dict[str, str]) -> None:
    assert sin_medidas(caso["texto"]) == caso["limpio"]
    assert sin_medidas(caso["limpio"]) == caso["limpio"]  # idempotente
