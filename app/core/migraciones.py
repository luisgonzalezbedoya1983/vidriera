"""Aplica las migraciones de Alembic (al arrancar la aplicación, desde la CLI y desde `make migrate`)."""

from __future__ import annotations

import logging
from collections.abc import Callable

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine

from app.core.config import RAIZ_PROYECTO

log = logging.getLogger(__name__)


def configuracion_alembic() -> Config:
    cfg = Config(str(RAIZ_PROYECTO / "alembic.ini"))
    cfg.set_main_option("script_location", str(RAIZ_PROYECTO / "migrations"))
    return cfg


def con_conexion_para_migrar(engine: Engine, accion: Callable[[Connection], None]) -> None:
    """Ejecuta `accion` en una transacción. En SQLite desactiva las claves foráneas mientras tanto:
    el modo batch de Alembic recrea tablas (copiar, borrar, renombrar) y con las claves foráneas activas
    borrar la tabla vieja dispararía los ON DELETE de las tablas hijas. Al final se verifica la integridad."""
    sqlite = engine.dialect.name == "sqlite"
    with engine.connect() as conexion:
        crudo = conexion.connection.driver_connection
        if sqlite and crudo is not None:
            crudo.execute("PRAGMA foreign_keys=OFF")  # fuera de transacción (si no, SQLite lo ignora)
        try:
            with conexion.begin():
                accion(conexion)
                if sqlite:
                    errores = conexion.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                    if errores:
                        raise RuntimeError(f"La migración dejó claves foráneas rotas: {errores[:5]}")
        finally:
            if sqlite and crudo is not None:
                crudo.execute("PRAGMA foreign_keys=ON")


def aplicar_migraciones(engine: Engine, destino: str = "head") -> None:
    cfg = configuracion_alembic()

    def subir(conexion: Connection) -> None:
        cfg.attributes["connection"] = conexion
        command.upgrade(cfg, destino)

    con_conexion_para_migrar(engine, subir)
    log.info("Base de datos al día (migraciones aplicadas hasta %s)", destino)


def bajar_migraciones(engine: Engine, destino: str) -> None:
    cfg = configuracion_alembic()

    def bajar(conexion: Connection) -> None:
        cfg.attributes["connection"] = conexion
        command.downgrade(cfg, destino)

    con_conexion_para_migrar(engine, bajar)
