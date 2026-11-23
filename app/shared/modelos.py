"""Base declarativa común y tipos de columna portables (SQLite y PostgreSQL)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, MetaData
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

# Nombres de restricciones estables: necesarios para que Alembic (modo batch en SQLite) pueda alterarlas.
CONVENCION_NOMBRES = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

JSONPortable = JSON().with_variant(JSONB(), "postgresql")


class FechaHoraUTC(TypeDecorator[datetime]):
    """Fecha y hora siempre con zona UTC al leer y al escribir (SQLite no guarda la zona)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Se requiere una fecha y hora con zona horaria")
        valor = value.astimezone(UTC)
        return valor.replace(tzinfo=None) if dialect.name == "sqlite" else valor

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=CONVENCION_NOMBRES)
    type_annotation_map = {datetime: FechaHoraUTC(), dict[str, Any]: JSONPortable}  # noqa: RUF012


class ConMarcasDeTiempo:
    """Columnas `creada`/`actualizada` para entidades editables."""

    creada: Mapped[datetime] = mapped_column()
    actualizada: Mapped[datetime] = mapped_column()
