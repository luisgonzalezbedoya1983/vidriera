from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

from app.core.config import RAIZ_PROYECTO
from app.core.db import crear_engine
from app.core.migraciones import aplicar_migraciones, bajar_migraciones
from app.modelos import metadata


def test_migraciones_coinciden_con_los_modelos(tmp_path: Path) -> None:
    engine = crear_engine(f"sqlite:///{tmp_path / 'm.db'}")
    aplicar_migraciones(engine)
    with engine.connect() as conexion:
        contexto = MigrationContext.configure(conexion, opts={"compare_type": True})
        diferencias = compare_metadata(contexto, metadata)
    engine.dispose()
    assert diferencias == []


def test_bajar_y_subir(tmp_path: Path) -> None:
    engine = crear_engine(f"sqlite:///{tmp_path / 'm.db'}")
    aplicar_migraciones(engine)
    bajar_migraciones(engine, "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    aplicar_migraciones(engine)
    assert "catalogo_productos" in inspect(engine).get_table_names()
    engine.dispose()


def test_pragmas_sqlite(tmp_path: Path) -> None:
    engine = crear_engine(f"sqlite:///{tmp_path / 'p.db'}")
    with engine.connect() as c:
        assert c.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert c.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert c.exec_driver_sql("PRAGMA busy_timeout").scalar() == 15000
    engine.dispose()


# ---------------------------------------------------------------------------- 0002 -> 0003 con datos
CONFIG_0002 = {
    "ciudad": "Pereira",
    "intro": "Texto de entrada propio",
    "condiciones": "*Condición propia",
    "firma": True,
    "plantilla_pdf": "profesional",
    "dias_validez": 10,
    "negocio": {
        "nombre": "Aluvidrios del Eje SAS",
        "nit": "900.1",
        "direccion": "Calle 1",
        "telefono": "320",
        "correo": "a@b.co",
    },
    "textos": {"nombre": "MAURICIO GONZALEZ", "telefono": "3207380648"},
    "plantillas_condiciones": [{"nombre": "Propia", "texto": "*x", "dias_validez": 5}],
}


def _base_en_0002(ruta: Path) -> Engine:
    engine = crear_engine(f"sqlite:///{ruta}")
    aplicar_migraciones(engine, "0002")
    ahora = "2026-11-20 12:00:00.000000"
    with engine.begin() as c:
        for n in (1, 2, 3):
            c.execute(
                text(
                    "INSERT INTO cotizaciones (id, numero, cliente, empresa, cedula, proyecto, ciudad, fecha, intro,"
                    " condiciones, total_manual, mostrar_total, plantilla_pdf, dias_validez, textos_personalizados,"
                    " envios, version, busqueda, eliminada_en, creada, actualizada) VALUES (:id, :id, :cli, '', '',"
                    " 'CAFELIA', 'Pereira', '2026-11-14', 'i', 'c', NULL, 1, NULL, NULL, '{}', :env, 1, :bus,"
                    " :elim, :t, :t)"
                ),
                {
                    "id": n,
                    "cli": f"Cliente {n}",
                    "env": 1 if n == 1 else 0,
                    "bus": f"cliente {n} 00{n}",
                    "elim": ahora if n == 3 else None,
                    "t": ahora,
                },
            )
            c.execute(
                text(
                    "INSERT INTO cotizacion_items (cotizacion_id, orden, detalle, cantidad, valor) VALUES (:id, 0, 'Ventana', '1', 100)"
                ),
                {"id": n},
            )
        c.execute(
            text(
                "INSERT INTO cotizacion_totales (cotizacion_id, orden, etiqueta, valor) VALUES (1, 0, 'TOTAL B', 5)"
            )
        )
        c.execute(
            text(
                "INSERT INTO cotizacion_versiones (cotizacion_id, numero, plantilla, total, snapshot, creada_en)"
                " VALUES (1, 1, 'clasica', 100, :snap, :t)"
            ),
            {"snap": json.dumps({"documento": {"numero": 1, "firma": True}}), "t": ahora},
        )
        c.execute(text("UPDATE secuencias SET valor = 3 WHERE nombre = 'cotizaciones'"))
        c.execute(
            text("INSERT INTO configuracion (clave, valor, actualizada) VALUES ('negocio', :v, :t)"),
            {"v": json.dumps(CONFIG_0002), "t": ahora},
        )
    return engine


def _contar(engine: Engine, tabla: str, donde: str = "") -> int:
    with engine.connect() as c:
        return int(c.execute(text(f"SELECT COUNT(*) FROM {tabla} {donde}")).scalar_one())  # noqa: S608


def test_migracion_0003_con_datos(tmp_path: Path) -> None:
    engine = _base_en_0002(tmp_path / "prod.db")
    antes = {
        t: _contar(engine, t)
        for t in (
            "cotizaciones",
            "cotizacion_items",
            "cotizacion_totales",
            "cotizacion_versiones",
            "catalogo_productos",
        )
    }
    aplicar_migraciones(engine)
    for tabla, n in antes.items():
        assert _contar(engine, tabla) == n, tabla
        assert _contar(engine, tabla, "WHERE empresa_id = 1") == n, tabla
    with engine.connect() as c:
        empresa = c.execute(text("SELECT id, nombre, slug, activa, nit, correo FROM empresas")).one()
        assert tuple(empresa) == (1, "Aluvidrios del Eje SAS", "aluvidrios", 1, "900.1", "a@b.co")
        assert c.execute(text("SELECT empresa_id, valor FROM secuencias")).one() == (1, 3)
        valor = json.loads(
            c.execute(text("SELECT valor FROM configuracion WHERE empresa_id = 1")).scalar_one()
        )
        assert "negocio" not in valor
        assert valor["textos"]["nombre"] == "MAURICIO GONZALEZ"
        assert valor["plantilla_pdf"] == "profesional"
        tipos = sorted(
            r[0]
            for r in c.execute(text("SELECT tipo FROM empresa_archivos WHERE empresa_id = 1 AND vigente = 1"))
        )
        assert tipos == ["firma", "logo"]
        assert _contar(engine, "usuarios") == 0  # los usuarios se crean con la CLI
        # las versiones viejas quedan apuntando al logo y la firma originales (mismo PDF)
        snap = json.loads(c.execute(text("SELECT snapshot FROM cotizacion_versiones")).scalar_one())
        shas: dict[str, str] = {
            str(f[0]): str(f[1]) for f in c.execute(text("SELECT tipo, sha256 FROM empresa_archivos"))
        }
        assert snap["documento"]["logo"]["sha256"] == shas["logo"]
        assert snap["documento"]["firma"]["sha256"] == shas["firma"]
        assert snap["documento"]["esquema"] == 2
    engine.dispose()

    # La app sigue numerando desde 4 en Aluvidrios y lee todo bien
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.conftest import crear_settings, crear_usuario, entrar

    app = create_app(crear_settings(tmp_path, database_url=f"sqlite:///{tmp_path / 'prod.db'}"))
    with TestClient(app):
        crear_usuario(app, "mauricio")
        web = entrar(app, "mauricio")
        lista = web.get("/api/cotizaciones").json()
        assert lista["total"] == 2  # la eliminada sigue eliminada
        assert web.get("/api/cotizaciones/1").json()["totales_extra"] == [
            {"etiqueta": "TOTAL B", "valor": 5, "antes_del_total": False}
        ]
        assert web.get("/api/cotizaciones/1/versiones").json()[0]["numero"] == 1
        nueva = web.post("/api/cotizaciones", json={"cliente": "Nueva", "items": []}).json()
        assert nueva["numero"] == 4
        cfg = web.get("/api/config").json()
        assert cfg["negocio"]["nombre"] == "Aluvidrios del Eje SAS"
        assert cfg["ciudad"] == "Pereira"
        catalogo = web.get("/api/catalogo", params={"limit": 50}).json()
        assert catalogo["total"] >= 6  # semilla de 0002
        assert {p["origen"] for p in catalogo["items"]} <= {
            "semilla",
            "cotizacion",
        }  # 0004 renombra "aprendido"


def test_migracion_0003_sin_configuracion_guardada_usa_la_de_aluvidrios(tmp_path: Path) -> None:
    engine = crear_engine(f"sqlite:///{tmp_path / 'm.db'}")
    aplicar_migraciones(engine)
    with engine.connect() as c:
        valor = json.loads(
            c.execute(text("SELECT valor FROM configuracion WHERE empresa_id = 1")).scalar_one()
        )
    assert valor["ciudad"] == "Pereira"
    assert valor["textos"]["telefono"] == "3207380648"
    assert [p["nombre"] for p in valor["plantillas_condiciones"]] == ["Estándar 15 días", "Rápida 8 días"]
    engine.dispose()


def test_migracion_0003_tiene_vuelta_atras_con_una_empresa(tmp_path: Path) -> None:
    engine = _base_en_0002(tmp_path / "prod.db")
    aplicar_migraciones(engine)
    bajar_migraciones(engine, "0002")
    assert "empresas" not in inspect(engine).get_table_names()
    assert _contar(engine, "cotizaciones") == 3
    assert _contar(engine, "cotizacion_items") == 3
    with engine.connect() as c:
        valor = json.loads(
            c.execute(text("SELECT valor FROM configuracion WHERE clave = 'negocio'")).scalar_one()
        )
        assert valor["negocio"]["nombre"] == "Aluvidrios del Eje SAS"
        assert c.execute(text("SELECT valor FROM secuencias")).scalar_one() == 3
    aplicar_migraciones(engine)  # y se puede volver a subir
    assert _contar(engine, "cotizaciones", "WHERE empresa_id = 1") == 3
    engine.dispose()


def test_migracion_0003_no_baja_con_varias_empresas(tmp_path: Path) -> None:
    engine = crear_engine(f"sqlite:///{tmp_path / 'm.db'}")
    aplicar_migraciones(engine)
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO empresas (nombre, slug, activa, nit, direccion, telefono, correo, creada_en) VALUES ('B', 'b', 1, '', '', '', '', '2026-11-20')"
            )
        )
    with pytest.raises(RuntimeError, match="más de una empresa"):
        bajar_migraciones(engine, "0002")
    assert _contar(engine, "empresas") == 2  # no quedó a medias
    engine.dispose()


def test_sql_para_postgresql_se_genera_sin_errores(tmp_path: Path) -> None:
    salida = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=RAIZ_PROYECTO,
        env={**os.environ, "DATABASE_URL": "postgresql://u:p@localhost/x"},
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert (
        "ALTER TABLE cotizaciones ADD CONSTRAINT uq_cotizaciones_empresa_numero UNIQUE (empresa_id, numero)"
        in salida
    )
    assert "PRIMARY KEY (empresa_id, clave)" in salida
    assert "regexp_replace(cantidad" in salida
    assert "mod(valor, numero) = 0" in salida
    assert "%%" not in salida.split("cantidad_n", 1)[1].split("antes_del_total", 1)[0]
    assert "setval(pg_get_serial_sequence('empresas', 'id')" in salida


# ---------------------------------------------------------------------------- 0005 -> 0006 con datos
# (detalle, cantidad, valor) -> (detalle, cantidad, valor_unitario)
CASOS_0006: list[tuple[tuple[str, str, int | None], tuple[str, int, int | None]]] = [
    (("Ventana", "3", 900), ("Ventana", 3, 300)),
    (("Ventana", " 2 ", 900), ("Ventana", 2, 450)),
    (("Ventana", "7", 900), ("Ventana\n7", 1, 900)),  # no es exacta: el 7 no se pierde
    (("Ventana", "1", 900), ("Ventana", 1, 900)),
    (("Ventana", "", 900), ("Ventana", 1, 900)),
    (("Ventana", "  ", 900), ("Ventana", 1, 900)),
    (("Ventana", "4", None), ("Ventana", 4, None)),
    (("Ventana", "1.20x1.50=1\n2.00x1.00=2", None), ("Ventana\n1.20x1.50=1\n2.00x1.00=2", 1, None)),
    (("Ventana", "6.85x3.40=1\n6.00x.80=1", 23_443_000), ("Ventana\n6.85x3.40=1\n6.00x.80=1", 1, 23_443_000)),
    (("", "18 unidades", 5), ("18 unidades", 1, 5)),
    (("Ventana", "2 und", 900), ("Ventana\n2 und", 1, 900)),
    (("Ventana", "0", 900), ("Ventana\n0", 1, 900)),
    (("Ventana", "-2", 900), ("Ventana\n-2", 1, 900)),
    (("Ventana", "02", 900), ("Ventana\n02", 1, 900)),
    (("Ventana", "2.0", 900), ("Ventana\n2.0", 1, 900)),
    (("Ventana", "100001", 200_002), ("Ventana\n100001", 1, 200_002)),
    (("Ventana", "100000", 200_000), ("Ventana", 100_000, 2)),
    (("Ventana", "3", 0), ("Ventana", 3, 0)),
    (("x" * 4000, "y" * 1000, 900), ("x" * 4000 + "\n" + "y" * 1000, 1, 900)),
]


def _base_en_0005(ruta: Path) -> Engine:
    engine = crear_engine(f"sqlite:///{ruta}")
    aplicar_migraciones(engine, "0005")
    ahora = "2026-11-20 12:00:00.000000"
    with engine.begin() as c:
        for n in (1, 2, 3):
            c.execute(
                text(
                    "INSERT INTO cotizaciones (id, empresa_id, numero, cliente, empresa, cedula, proyecto, ciudad,"
                    " fecha, intro, condiciones, total_manual, mostrar_total, plantilla_pdf, dias_validez,"
                    " textos_personalizados, envios, version, busqueda, eliminada_en, creada, actualizada) VALUES"
                    " (:id, 1, :id, 'C', '', '', 'P', 'Pereira', '2026-11-14', 'i', 'c', :manual, 1, NULL, NULL,"
                    " '{}', 1, 1, 'c', NULL, :t, :t)"
                ),
                {"id": n, "manual": 777 if n == 3 else None, "t": ahora},
            )
        for orden, ((detalle, cantidad, valor), _) in enumerate(CASOS_0006):
            c.execute(
                text(
                    "INSERT INTO cotizacion_items (empresa_id, cotizacion_id, orden, detalle, cantidad, valor)"
                    " VALUES (1, :cot, :o, :d, :c, :v)"
                ),
                {"cot": 1 + orden % 3, "o": orden, "d": detalle, "c": cantidad, "v": valor},
            )
        c.execute(
            text(
                "INSERT INTO cotizacion_totales (empresa_id, cotizacion_id, orden, etiqueta, valor)"
                " VALUES (1, 1, 0, 'TOTAL B', 5)"
            )
        )
        c.execute(
            text(
                "INSERT INTO cotizacion_versiones (empresa_id, cotizacion_id, numero, plantilla, total, snapshot,"
                " creada_en) VALUES (1, 1, 1, 'clasica', 100, :snap, :t)"
            ),
            {
                "snap": json.dumps(
                    {"documento": {"esquema": 2, "items": [{"detalle": "a", "cantidad": "2", "valor": 4}]}}
                ),
                "t": ahora,
            },
        )
    return engine


def _totales(engine: Engine, columna: str) -> dict[int, tuple[int, int | None]]:
    """Suma de los ítems y total manual por cotización, directo de la base."""
    with engine.connect() as c:
        return {
            int(f[0]): (int(f[1]), f[2])
            for f in c.execute(
                text(
                    f"SELECT i.cotizacion_id, SUM(COALESCE({columna}, 0)), q.total_manual FROM cotizacion_items i"  # noqa: S608
                    " JOIN cotizaciones q ON q.id = i.cotizacion_id GROUP BY i.cotizacion_id, q.total_manual"
                )
            )
        }


def _catalogo_0006(engine: Engine, ids: list[tuple[str, int | None, int | None]]) -> None:
    from app.shared.texto import huella, normalizar

    with engine.begin() as c:
        for texto, ultimo, base in ids:
            c.execute(
                text(
                    "INSERT INTO catalogo_productos (empresa_id, texto, clave, busqueda, ultimo_valor, precio_base,"
                    " favorito, oculto, ignorado, origen, veces_usado, creado, actualizado) VALUES (1, :x, :k, :b, :u, :p,"
                    " 0, 0, 0, 'cotizacion', 1, :t, :t)"
                ),
                {
                    "x": texto,
                    "k": huella(normalizar(texto)),
                    "b": normalizar(texto),
                    "u": ultimo,
                    "p": base,
                    "t": "2026-11-20 12:00:00.000000",
                },
            )


def test_migracion_0006_con_datos(tmp_path: Path) -> None:
    engine = _base_en_0005(tmp_path / "prod.db")
    antes = _totales(engine, "i.valor")
    _catalogo_0006(
        engine,
        [("Marquesina especial", 900, 333), ("Puerta tres", 900, 333), ("Otro sin ítem", 50, None)],
    )
    with engine.begin() as c:  # dos productos con ítems: uno exacto (n=3) y otro con medidas
        for cot, detalle, cantidad in ((2, "Puerta  TRES", "3"), (2, "Marquesina especial", "1x1=1")):
            c.execute(
                text(
                    "INSERT INTO cotizacion_items (empresa_id, cotizacion_id, orden, detalle, cantidad, valor)"
                    " VALUES (1, :cot, 90, :d, :c, 900)"
                ),
                {"cot": cot, "d": detalle, "c": cantidad},
            )
    antes = _totales(engine, "i.valor")
    with engine.connect() as c:
        version = c.execute(text("SELECT * FROM cotizacion_versiones")).all()
    aplicar_migraciones(engine)

    assert _totales(engine, "i.cantidad * i.valor_unitario") == antes
    with engine.connect() as c:
        filas = c.execute(
            text(
                "SELECT detalle, cantidad, valor_unitario FROM cotizacion_items WHERE orden < 90 ORDER BY orden"
            )
        ).all()
        assert [tuple(f) for f in filas] == [nuevo for _, nuevo in CASOS_0006]
        assert c.execute(text("SELECT * FROM cotizacion_versiones")).all() == version  # intactas
        assert c.execute(text("SELECT antes_del_total FROM cotizacion_totales")).scalar_one() == 0
        catalogo = {
            str(f[0]): (f[1], f[2])
            for f in c.execute(text("SELECT texto, ultimo_valor, precio_base FROM catalogo_productos"))
        }
        assert catalogo["Puerta tres"] == (300, 333)  # deducido: 900 entre 3; el precio base no se toca
        assert catalogo["Marquesina especial"] == (900, 333)
        assert catalogo["Otro sin ítem"] == (50, None)

    # la app abre lo migrado y lo vuelve a guardar sin cambiar el total (incluido el detalle más largo)
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.conftest import crear_settings, crear_usuario, entrar

    app = create_app(crear_settings(tmp_path, database_url=f"sqlite:///{tmp_path / 'prod.db'}"))
    with TestClient(app):
        crear_usuario(app, "mauricio")
        web = entrar(app, "mauricio")
        for n in (1, 2, 3):
            c1 = web.get(f"/api/cotizaciones/{n}").json()
            suma, manual = antes[n]
            assert c1["total"] == (manual if manual is not None else suma)
            cambios = {
                k: c1[k] for k in ("cliente", "proyecto", "fecha", "total_manual", "totales_extra", "version")
            }
            cambios["items"] = [
                {k: i[k] for k in ("detalle", "cantidad", "valor_unitario")} for i in c1["items"]
            ]
            r = web.put(f"/api/cotizaciones/{n}", json=cambios)
            assert r.status_code == 200, r.text
            assert r.json()["total"] == c1["total"]

    # vuelta atrás: los totales tampoco cambian y la base queda utilizable
    bajar_migraciones(engine, "0005")
    assert _totales(engine, "i.valor") == antes
    with engine.connect() as c:
        assert (
            c.execute(
                text("SELECT cantidad FROM cotizacion_items WHERE cotizacion_id = 1 AND orden = 0")
            ).scalar_one()
            == "3"
        )
    aplicar_migraciones(engine)
    assert _totales(engine, "i.cantidad * i.valor_unitario") == antes
    engine.dispose()


# ---------------------------------------------------------------------------- regla de arquitectura
def test_repositorios_de_dominio_filtran_por_empresa() -> None:
    """Todo repositorio de dominio hereda de RepositorioEmpresa y no busca por id sin filtrar la empresa."""
    import inspect as ins

    from app.modules.catalogo.repository import CatalogoRepositorio
    from app.modules.configuracion.repository import ConfiguracionRepositorio
    from app.modules.cotizaciones.repository import CotizacionesRepositorio
    from app.modules.empresas.repository import ArchivosRepositorio
    from app.modules.usuarios.repository import UsuariosRepositorio
    from app.shared.repositorio import RepositorioEmpresa

    for clase in (
        CotizacionesRepositorio,
        CatalogoRepositorio,
        ConfiguracionRepositorio,
        ArchivosRepositorio,
        UsuariosRepositorio,
    ):
        assert issubclass(clase, RepositorioEmpresa), clase
        fuente = ins.getsource(clase)
        assert ".get(" not in fuente, f"{clase.__name__} usa db.get(): filtre por empresa"
        for nombre, metodo in ins.getmembers(clase, ins.isfunction):
            if nombre == "__init__" or metodo.__qualname__.split(".")[0] != clase.__name__:
                continue
            codigo = ins.getsource(metodo)
            assert any(
                m in codigo for m in ("_de_empresa", "self.empresa_id", "self._fila(")
            ) or nombre.startswith("_de"), f"{clase.__name__}.{nombre} no filtra por empresa"
    with pytest.raises(ValueError, match="empresa_id"):
        CotizacionesRepositorio(None, 0)  # type: ignore[arg-type]
