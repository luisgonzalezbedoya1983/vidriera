from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect

from app.core.db import crear_engine
from app.core.migraciones import aplicar_migraciones, configuracion_alembic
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
    cfg = configuracion_alembic()
    with engine.begin() as conexion:
        cfg.attributes["connection"] = conexion
        command.downgrade(cfg, "base")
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
