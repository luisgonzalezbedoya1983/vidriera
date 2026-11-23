"""Aplica las migraciones de Alembic al arrancar la aplicación."""

from __future__ import annotations

import logging

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine

from app.core.config import RAIZ_PROYECTO

log = logging.getLogger(__name__)


def configuracion_alembic() -> Config:
    cfg = Config(str(RAIZ_PROYECTO / "alembic.ini"))
    cfg.set_main_option("script_location", str(RAIZ_PROYECTO / "migrations"))
    return cfg


def aplicar_migraciones(engine: Engine) -> None:
    cfg = configuracion_alembic()
    with engine.begin() as conexion:
        cfg.attributes["connection"] = conexion
        command.upgrade(cfg, "head")
    log.info("Base de datos al día (migraciones aplicadas)")
