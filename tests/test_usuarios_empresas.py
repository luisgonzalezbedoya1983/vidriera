"""Usuarios de la empresa (admin), administración de empresas (superadmin) y CLI."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.cli import ejecutar
from app.modules.usuarios.models import Rol
from tests.conftest import (
    ADMIN,
    PASSWORD,
    cotizacion_cafelia,
    crear_empresa,
    crear_settings,
    crear_usuario,
    entrar,
)


# ------------------------------------------------------------------ usuarios (admin de la empresa)
def test_crear_usuario_con_password_temporal_una_sola_vez(app: FastAPI, cliente: TestClient) -> None:
    r = cliente.post(
        "/api/usuarios", json={"usuario": "  Ana.Gomez ", "nombre": "Ana Gómez", "rol": "vendedor"}
    )
    assert r.status_code == 201
    datos = r.json()
    assert datos["usuario"]["usuario"] == "ana.gomez"
    assert datos["usuario"]["debe_cambiar_password"] is True
    temporal = datos["password_temporal"]
    assert len(temporal) >= 10
    lista = cliente.get("/api/usuarios").json()
    assert "password" not in str(lista).lower().replace("debe_cambiar_password", "")
    c = entrar(app, "ana.gomez", temporal)
    assert c.get("/api/sesion").json()["debe_cambiar_password"] is True


def test_usuario_duplicado_y_validacion(cliente: TestClient) -> None:
    assert cliente.post("/api/usuarios", json={"usuario": ADMIN, "nombre": "X"}).status_code == 409
    for malo in ("ab", "con espacio", "ñandú", "x" * 61):
        assert cliente.post("/api/usuarios", json={"usuario": malo, "nombre": "X"}).status_code == 422
    assert (
        cliente.post(
            "/api/usuarios", json={"usuario": "jefe", "nombre": "X", "rol": "superadmin"}
        ).status_code
        == 422
    )


def test_editar_y_reglas_del_ultimo_admin(app: FastAPI, cliente: TestClient) -> None:
    yo = cliente.get("/api/sesion").json()["usuario"]["id"]
    r = cliente.put(f"/api/usuarios/{yo}", json={"nombre": "Yo", "rol": "vendedor", "activo": True})
    assert r.status_code == 409
    assert "al menos un administrador" in r.json()["error"]["mensaje"]
    otro = cliente.post("/api/usuarios", json={"usuario": "segundo", "nombre": "S", "rol": "admin"}).json()[
        "usuario"
    ]
    assert (
        cliente.put(f"/api/usuarios/{yo}", json={"nombre": "Yo", "rol": "admin", "activo": False}).status_code
        == 409
    )
    # con otro admin activo, sí puede pasarse a vendedor
    assert (
        cliente.put(
            f"/api/usuarios/{yo}", json={"nombre": "Yo", "rol": "vendedor", "activo": True}
        ).status_code
        == 200
    )
    assert cliente.get("/api/usuarios").status_code == 403  # ya no es admin
    assert otro["rol"] == "admin"


def test_admin_no_toca_superadmin(app: FastAPI, cliente: TestClient) -> None:
    sid, _ = crear_usuario(app, "luis", rol=Rol.SUPERADMIN)
    assert cliente.post(f"/api/usuarios/{sid}/restablecer").status_code == 403
    assert (
        cliente.put(f"/api/usuarios/{sid}", json={"nombre": "L", "rol": "admin", "activo": True}).status_code
        == 403
    )
    assert (
        cliente.put("/api/usuarios/999", json={"nombre": "L", "rol": "admin", "activo": True}).status_code
        == 404
    )


# ------------------------------------------------------------------ empresas (superadmin)
def _superadmin(app: FastAPI) -> TestClient:
    propia = crear_empresa(app, "Pruebas Luis", "pruebas")
    crear_usuario(app, "luis", empresa_id=propia, rol=Rol.SUPERADMIN)
    return entrar(app, "luis")


def test_superadmin_crea_empresa_con_primer_admin(app: FastAPI, anonimo: TestClient) -> None:
    sup = _superadmin(app)
    r = sup.post(
        "/api/admin/empresas",
        json={
            "nombre": "Vidrios Andinos",
            "slug": "Andinos",
            "admin": {"usuario": "jefa", "nombre": "La Jefa"},
        },
    )
    assert r.status_code == 201
    datos = r.json()
    assert datos["empresa"]["slug"] == "andinos"
    assert datos["admin"]["rol"] == "admin"
    jefa = entrar(app, "jefa", datos["password_temporal"])
    jefa.post(
        "/api/cuenta/password", json={"actual": datos["password_temporal"], "nueva": "clave-de-la-jefa-1"}
    )
    # empresa nueva: configuración genérica, catálogo vacío, consecutivo desde 001
    cfg = jefa.get("/api/config").json()
    assert cfg["ciudad"] == ""
    assert cfg["textos"]["cargo"] == "REPRESENTANTE LEGAL"
    assert cfg["textos"]["nombre"] == ""
    assert cfg["firma"] is False
    assert cfg["negocio"]["nombre"] == "Vidrios Andinos"
    assert "MAURICIO" not in str(cfg)
    assert "Pereira" not in str(cfg)
    assert jefa.get("/api/catalogo", params={"limit": 200}).json()["total"] == 0
    assert jefa.post("/api/cotizaciones", json=cotizacion_cafelia()).json()["numero"] == 1
    lista = {e["slug"]: e for e in sup.get("/api/admin/empresas").json()}
    assert lista["andinos"]["usuarios"] == 1
    assert (
        sup.post(
            "/api/admin/empresas",
            json={"nombre": "Otra", "slug": "andinos", "admin": {"usuario": "jefe2", "nombre": "J"}},
        ).status_code
        == 409
    )


def test_superadmin_edita_desactiva_y_restablece(app: FastAPI, anonimo: TestClient) -> None:
    sup = _superadmin(app)
    otra = crear_empresa(app, "Sur", "sur")
    uid, _ = crear_usuario(app, "admin-sur", empresa_id=otra)
    temporal = sup.post(f"/api/admin/empresas/{otra}/usuarios/{uid}/restablecer").json()["password_temporal"]
    entrar(app, "admin-sur", temporal)
    nuevo = sup.post(
        f"/api/admin/empresas/{otra}/usuarios", json={"usuario": "segundo-sur", "nombre": "S", "rol": "admin"}
    )
    assert nuevo.status_code == 201
    assert [u["usuario"] for u in sup.get(f"/api/admin/empresas/{otra}/usuarios").json()] == [
        "admin-sur",
        "segundo-sur",
    ]
    assert (
        sup.put(
            f"/api/admin/empresas/{otra}", json={"nombre": "Sur S.A.S.", "slug": "sur", "activa": False}
        ).status_code
        == 200
    )
    propia = sup.get("/api/sesion").json()["empresa"]["id"]
    r = sup.put(
        f"/api/admin/empresas/{propia}", json={"nombre": "Pruebas Luis", "slug": "pruebas", "activa": False}
    )
    assert r.status_code == 409
    assert (
        sup.put("/api/admin/empresas/999", json={"nombre": "Xy", "slug": "x", "activa": True}).status_code
        == 404
    )
    assert sup.get("/api/admin/empresas/999/usuarios").status_code == 404
    # usuario restablecido fuera de esa empresa: 404
    assert sup.post(f"/api/admin/empresas/1/usuarios/{uid}/restablecer").status_code == 404


# ------------------------------------------------------------------ CLI
def test_cli_completa(tmp_path: Path) -> None:
    settings = crear_settings(tmp_path)

    def cli(*args: str, entrada: str = "") -> tuple[int, str]:
        import contextlib

        salida = io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(salida):
            codigo = ejecutar(list(args), settings=settings, entrada=io.StringIO(entrada))
        return codigo, salida.getvalue()

    codigo, texto = cli("crear-empresa", "--nombre", "Pruebas Luis", "--slug", "pruebas")
    assert codigo == 0, texto
    assert "slug pruebas" in texto
    assert cli("crear-empresa", "--nombre", "X", "--slug", "pruebas")[0] == 1
    assert cli("crear-empresa", "--nombre", "X", "--slug", "Mal Slug!")[0] == 1

    codigo, texto = cli(
        "crear-usuario",
        "--empresa",
        "pruebas",
        "--usuario",
        "Luis",
        "--nombre",
        "Luis",
        "--rol",
        "superadmin",
    )
    assert codigo == 0, texto
    temporal = texto.split("una sola vez): ")[1].split()[0]
    codigo, texto = cli(
        "crear-usuario",
        "--empresa",
        "aluvidrios",
        "--usuario",
        "mauricio",
        "--nombre",
        "Mauricio",
        "--rol",
        "admin",
        "--password-stdin",
        entrada="clave-de-mauricio-1\n",
    )
    assert codigo == 0, texto
    assert "temporal" not in texto
    assert (
        cli("crear-usuario", "--empresa", "no-existe", "--usuario", "x1x", "--nombre", "X", "--rol", "admin")[
            0
        ]
        == 1
    )
    codigo, texto = cli(
        "crear-usuario",
        "--empresa",
        "aluvidrios",
        "--usuario",
        "corta",
        "--nombre",
        "X",
        "--rol",
        "admin",
        "--password-stdin",
        entrada="corta\n",
    )
    assert codigo == 1
    assert "al menos 10" in texto

    codigo, texto = cli("listar")
    assert "Aluvidrios del Eje" in texto
    assert "luis · Luis · superadmin, activo, debe cambiar contraseña" in texto
    assert "mauricio · Mauricio · admin, activo" in texto

    codigo, texto = cli("restablecer-password", "--usuario", "mauricio")
    assert codigo == 0
    nueva = texto.split("una sola vez): ")[1].strip()
    assert cli("restablecer-password", "--usuario", "nadie")[0] == 1

    # Las contraseñas generadas por la CLI sirven para entrar
    from app.main import create_app

    app = create_app(settings)
    with TestClient(app):
        assert entrar(app, "luis", temporal).get("/api/sesion").json()["usuario"]["rol"] == "superadmin"
        assert entrar(app, "mauricio", nueva).get("/api/sesion").json()["debe_cambiar_password"] is True


def test_password_de_fixture(app: FastAPI, anonimo: TestClient) -> None:
    crear_usuario(app, "fijo")
    assert entrar(app, "fijo", PASSWORD).get("/api/sesion").status_code == 200
