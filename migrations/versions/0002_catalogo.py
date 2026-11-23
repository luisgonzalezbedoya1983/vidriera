"""Catálogo de productos (se alimenta solo) con semilla inicial.

La normalización se copia aquí a propósito: una migración debe dar siempre el mismo resultado
aunque el código de la aplicación cambie después.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-23
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FECHA_HORA = sa.DateTime(timezone=True)

SEMILLA = [
    # Ejemplo CAFELIA
    "Cuerpos fijos en ref 1101 tubular ½ x ½ con adaptador y pisa vidrio plano color negro, "
    "vidrio laminado 3+3 incoloro, con alfajías y sellos.",
    "Puerta ventana ref 7038 cuadrado monumental color negro con chapa, manija, rodamientos en acero, "
    "empaques y sellos",
    "Ventanería en aluminio ref 8025 color negro vidrio laminado 3+3 incoloro con mosquitero",
    # Ejemplo de cotización hecha a mano (sin las medidas que venían dentro del texto)
    "Ventana en escuadra en aluminio ref 744 color blanco 4 cuerpos, vidrio transparente 4 mm",
    "Ventana en aluminio ref 744 color blanco, 4 cuerpos, chapa y rodamientos ABB acero carbonado",
    "Puertas mesón en marco aluminio y acrílico",
]


def _normalizar(texto: str) -> str:
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sin_tildes.casefold()).strip()


def upgrade() -> None:
    tabla = op.create_table(
        "catalogo_productos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("clave", sa.String(64), nullable=False),
        sa.Column("busqueda", sa.Text(), nullable=False),
        sa.Column("veces_usado", sa.Integer(), nullable=False),
        sa.Column("ultimo_uso", FECHA_HORA, nullable=True),
        sa.Column("ultimo_valor", sa.BigInteger(), nullable=True),
        sa.Column("favorito", sa.Boolean(), nullable=False),
        sa.Column("oculto", sa.Boolean(), nullable=False),
        sa.Column("ignorado", sa.Boolean(), nullable=False),
        sa.Column("origen", sa.String(20), nullable=False),
        sa.Column("creado", FECHA_HORA, nullable=False),
        sa.Column("actualizado", FECHA_HORA, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalogo_productos")),
        sa.UniqueConstraint("clave", name=op.f("uq_catalogo_productos_clave")),
    )
    op.create_index(
        "ix_catalogo_productos_orden", "catalogo_productos", ["ignorado", "oculto", "veces_usado"]
    )

    ahora = datetime.now(UTC)
    if op.get_bind().dialect.name == "sqlite":
        ahora = ahora.replace(tzinfo=None)  # mismo formato que guarda la app (UTC sin zona)
    filas = []
    for texto in SEMILLA:
        normalizado = _normalizar(texto)
        filas.append(
            {
                "texto": texto,
                "clave": hashlib.sha256(normalizado.encode("utf-8")).hexdigest(),
                "busqueda": normalizado,
                "veces_usado": 0,
                "ultimo_uso": None,
                "ultimo_valor": None,
                "favorito": False,
                "oculto": False,
                "ignorado": False,
                "origen": "semilla",
                "creado": ahora,
                "actualizado": ahora,
            }
        )
    op.bulk_insert(tabla, filas)


def downgrade() -> None:
    op.drop_index("ix_catalogo_productos_orden", table_name="catalogo_productos")
    op.drop_table("catalogo_productos")
