from __future__ import annotations

from fastapi.testclient import TestClient


def test_valores_por_defecto(cliente: TestClient) -> None:
    cfg = cliente.get("/api/config").json()
    assert cfg["ciudad"] == "Pereira"
    assert cfg["intro"] == "A Continuación, el detallado del servicio solicitado:"
    assert cfg["condiciones"].count("\n") == 3
    assert cfg["textos"]["cargo"] == "REPRESENTANTE LEGAL"
    assert cfg["textos"]["nombre"] == "MAURICIO GONZALEZ"
    assert cfg["textos"]["telefono"] == "3207380648"
    assert cfg["firma"] is True
    assert cfg["plantilla_pdf"] == "clasica"
    nombres = [p["nombre"] for p in cfg["plantillas_condiciones"]]
    assert nombres == ["Estándar 15 días", "Rápida 8 días"]
    assert "8 días hábiles" in cfg["plantillas_condiciones"][1]["texto"]


def test_guardar_y_leer(cliente: TestClient) -> None:
    cfg = cliente.get("/api/config").json()
    cfg["ciudad"] = "Dosquebradas"
    cfg["textos"]["tel"] = "CEL:"
    cfg["negocio"]["correo"] = "ventas@ejemplo.com"
    cfg["plantillas_condiciones"].append({"nombre": "Sin instalación", "texto": "*No incluye instalación."})
    assert cliente.put("/api/config", json=cfg).status_code == 200
    leida = cliente.get("/api/config").json()
    assert leida["ciudad"] == "Dosquebradas"
    assert leida["textos"]["tel"] == "CEL:"
    assert leida["textos"]["senor"] == "SEÑOR:"
    assert leida["negocio"]["correo"] == "ventas@ejemplo.com"
    assert len(leida["plantillas_condiciones"]) == 3


def test_validacion(cliente: TestClient) -> None:
    cfg = cliente.get("/api/config").json()
    for cambio in ({"plantilla_pdf": "rara"}, {"dias_validez": 0}, {"desconocido": 1}, {"ciudad": "x" * 81}):
        r = cliente.put("/api/config", json={**cfg, **cambio})
        assert r.status_code == 422, cambio
    malo = {**cfg, "textos": {**cfg["textos"], "no_existe": "x"}}
    assert cliente.put("/api/config", json=malo).status_code == 422


def test_esquema_de_textos(cliente: TestClient) -> None:
    campos = cliente.get("/api/config/esquema").json()
    claves = {c["clave"]: c for c in campos}
    assert claves["senor"]["por_defecto"] == "SEÑOR:"
    assert claves["senor"]["etiqueta"]
    assert claves["titulo"]["grupo"] == "profesional"
    assert claves["total"]["grupo"] == "ambas"
