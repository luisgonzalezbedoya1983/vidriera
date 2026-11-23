"""Motor de base de datos y sesiones.

Todo el acceso pasa por SQLAlchemy, así que cambiar a PostgreSQL es cambiar `DATABASE_URL`.
Lo único específico de SQLite (PRAGMAs y `BEGIN IMMEDIATE`) se registra solo si el dialecto es sqlite.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.orm import Session, sessionmaker

OPCION_BEGIN = "sqlite_begin"


def crear_engine(url: str) -> Engine:
    url_obj = make_url(url)
    es_sqlite = url_obj.get_backend_name() == "sqlite"
    kwargs: dict[str, Any] = {}
    if es_sqlite:
        base = url_obj.database
        if base and base != ":memory:":
            Path(base).parent.mkdir(parents=True, exist_ok=True)
        kwargs["connect_args"] = {"timeout": 15}
    else:
        kwargs["pool_pre_ping"] = True
    engine = create_engine(url, **kwargs)
    if es_sqlite:
        _configurar_sqlite(engine)
    return engine


def _configurar_sqlite(engine: Engine) -> None:
    @event.listens_for(engine, "connect")
    def _al_conectar(dbapi_conn: Any, _registro: Any) -> None:
        # SQLAlchemy emite BEGIN por su cuenta (ver _al_iniciar) para poder usar BEGIN IMMEDIATE.
        dbapi_conn.isolation_level = None
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=15000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _al_iniciar(conn: Connection) -> None:
        modo = conn.get_execution_options().get(OPCION_BEGIN, "DEFERRED")
        if modo not in ("DEFERRED", "IMMEDIATE"):
            raise ValueError(f"Modo de transacción no válido: {modo}")
        conn.exec_driver_sql(f"BEGIN {modo}")


class BaseDatos:
    """Agrupa el engine y las fábricas de sesión (lectura y escritura)."""

    def __init__(self, url: str) -> None:
        self.engine = crear_engine(url)
        self._lectura = sessionmaker(bind=self.engine, expire_on_commit=False)
        # En SQLite las transacciones de escritura toman el candado desde el inicio:
        # evita el error "database is locked" al pasar de lectura a escritura.
        self._escritura = sessionmaker(
            bind=self.engine.execution_options(**{OPCION_BEGIN: "IMMEDIATE"}),
            expire_on_commit=False,
        )

    @contextmanager
    def sesion(self, *, escritura: bool = False) -> Iterator[Session]:
        fabrica = self._escritura if escritura else self._lectura
        with fabrica() as sesion:
            yield sesion

    def cerrar(self) -> None:
        self.engine.dispose()
