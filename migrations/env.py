"""Entorno de Alembic.

- Al arrancar la app, `app/core/migraciones.py` pasa la conexión en `config.attributes["connection"]`.
- Desde la línea de comandos (`make migrate`, `make revision m="..."`) usa DATABASE_URL.
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from app.core.db import crear_engine
from app.core.migraciones import con_conexion_para_migrar
from app.modelos import metadata

config = context.config
target_metadata = metadata


def _ejecutar(conexion: Connection) -> None:
    context.configure(
        connection=conexion,
        target_metadata=target_metadata,
        render_as_batch=conexion.dialect.name == "sqlite",  # ALTER TABLE seguro en SQLite
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _url_desde_entorno() -> str:
    from app.core.config import Settings

    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    return Settings().database_url


def correr_online() -> None:
    conexion = config.attributes.get("connection")
    if conexion is not None:
        _ejecutar(conexion)
        return
    if config.config_file_name is not None:
        fileConfig(config.config_file_name)
    engine = crear_engine(_url_desde_entorno())
    try:
        con_conexion_para_migrar(engine, _ejecutar)
    finally:
        engine.dispose()


def correr_offline() -> None:
    """`alembic upgrade head --sql`: solo genera el SQL (sirve para revisar que es válido en PostgreSQL).
    Los pasos que necesitan leer datos (mover configuración, cargar el logo y la firma) se omiten."""
    context.configure(
        url=_url_desde_entorno(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    correr_offline()
else:
    correr_online()
