"""Esquema inicial: cotizaciones, ítems, totales alternativos, versiones, configuración y secuencias.

Revision ID: 0001
Revises:
Create Date: 2026-11-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
FECHA_HORA = sa.DateTime(timezone=True)


def upgrade() -> None:
    secuencias = op.create_table(
        "secuencias",
        sa.Column("nombre", sa.String(50), nullable=False),
        sa.Column("valor", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("nombre", name=op.f("pk_secuencias")),
    )
    op.bulk_insert(secuencias, [{"nombre": "cotizaciones", "valor": 0}])

    op.create_table(
        "configuracion",
        sa.Column("clave", sa.String(50), nullable=False),
        sa.Column("valor", JSON, nullable=False),
        sa.Column("actualizada", FECHA_HORA, nullable=False),
        sa.PrimaryKeyConstraint("clave", name=op.f("pk_configuracion")),
    )

    op.create_table(
        "cotizaciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("cliente", sa.String(150), nullable=False),
        sa.Column("empresa", sa.String(150), nullable=False),
        sa.Column("cedula", sa.String(30), nullable=False),
        sa.Column("proyecto", sa.String(120), nullable=False),
        sa.Column("ciudad", sa.String(80), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=True),
        sa.Column("intro", sa.String(500), nullable=False),
        sa.Column("condiciones", sa.Text(), nullable=False),
        sa.Column("total_manual", sa.BigInteger(), nullable=True),
        sa.Column("mostrar_total", sa.Boolean(), nullable=False),
        sa.Column("plantilla_pdf", sa.String(30), nullable=True),
        sa.Column("dias_validez", sa.Integer(), nullable=True),
        sa.Column("textos_personalizados", JSON, nullable=False),
        sa.Column("envios", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("busqueda", sa.Text(), nullable=False),
        sa.Column("eliminada_en", FECHA_HORA, nullable=True),
        sa.Column("creada", FECHA_HORA, nullable=False),
        sa.Column("actualizada", FECHA_HORA, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cotizaciones")),
        sa.UniqueConstraint("numero", name=op.f("uq_cotizaciones_numero")),
    )
    op.create_index("ix_cotizaciones_lista", "cotizaciones", ["eliminada_en", "actualizada"])

    op.create_table(
        "cotizacion_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cotizacion_id", sa.Integer(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("detalle", sa.Text(), nullable=False),
        sa.Column("cantidad", sa.Text(), nullable=False),
        sa.Column("valor", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(
            ["cotizacion_id"],
            ["cotizaciones.id"],
            name=op.f("fk_cotizacion_items_cotizacion_id_cotizaciones"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cotizacion_items")),
    )
    op.create_index(op.f("ix_cotizacion_items_cotizacion_id"), "cotizacion_items", ["cotizacion_id"])

    op.create_table(
        "cotizacion_totales",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cotizacion_id", sa.Integer(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("etiqueta", sa.String(120), nullable=False),
        sa.Column("valor", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["cotizacion_id"],
            ["cotizaciones.id"],
            name=op.f("fk_cotizacion_totales_cotizacion_id_cotizaciones"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cotizacion_totales")),
    )
    op.create_index(op.f("ix_cotizacion_totales_cotizacion_id"), "cotizacion_totales", ["cotizacion_id"])

    op.create_table(
        "cotizacion_versiones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cotizacion_id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("plantilla", sa.String(30), nullable=False),
        sa.Column("total", sa.BigInteger(), nullable=False),
        sa.Column("snapshot", JSON, nullable=False),
        sa.Column("creada_en", FECHA_HORA, nullable=False),
        sa.ForeignKeyConstraint(
            ["cotizacion_id"],
            ["cotizaciones.id"],
            name=op.f("fk_cotizacion_versiones_cotizacion_id_cotizaciones"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cotizacion_versiones")),
        sa.UniqueConstraint("cotizacion_id", "numero", name="uq_cotizacion_versiones_numero"),
    )
    op.create_index(op.f("ix_cotizacion_versiones_cotizacion_id"), "cotizacion_versiones", ["cotizacion_id"])


def downgrade() -> None:
    op.drop_table("cotizacion_versiones")
    op.drop_table("cotizacion_totales")
    op.drop_table("cotizacion_items")
    op.drop_index("ix_cotizaciones_lista", table_name="cotizaciones")
    op.drop_table("cotizaciones")
    op.drop_table("configuracion")
    op.drop_table("secuencias")
