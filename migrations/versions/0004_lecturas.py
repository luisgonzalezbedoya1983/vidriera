"""Lectura de cotizaciones desde fotos o PDF; precio base en el catálogo; límite mensual por empresa.

- Tabla `lecturas` (sin el archivo: solo resultado, estado y uso de la API).
- `catalogo_productos.precio_base` y `catalogo_productos.lectura_id`; el origen "aprendido" pasa a
  llamarse "cotizacion" (valores: cotizacion, manual, lectura, semilla).
- `empresas.lecturas_limite_mensual` (null = valor por defecto de la plataforma).

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
FECHA_HORA = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "lecturas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("empresa_id", sa.Integer(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(12), nullable=False),
        sa.Column("tipo_archivo", sa.String(30), nullable=False),
        sa.Column("tamano_bytes", sa.Integer(), nullable=False),
        sa.Column("resultado", JSON, nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("error_codigo", sa.String(40), nullable=True),
        sa.Column("modelo", sa.String(60), nullable=False),
        sa.Column("tokens_entrada", sa.Integer(), nullable=True),
        sa.Column("tokens_salida", sa.Integer(), nullable=True),
        sa.Column("request_id", sa.String(120), nullable=True),
        sa.Column("creada_en", FECHA_HORA, nullable=False),
        sa.Column("terminada_en", FECHA_HORA, nullable=True),
        sa.ForeignKeyConstraint(
            ["empresa_id"], ["empresas.id"], name="fk_lecturas_empresa_id_empresas", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"], ["usuarios.id"], name="fk_lecturas_usuario_id_usuarios", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_lecturas"),
    )
    op.create_index("ix_lecturas_empresa_creada", "lecturas", ["empresa_id", "creada_en"])

    with op.batch_alter_table("catalogo_productos") as b:
        b.add_column(sa.Column("precio_base", sa.BigInteger(), nullable=True))
        b.add_column(sa.Column("lectura_id", sa.Integer(), nullable=True))
        b.create_foreign_key(
            "fk_catalogo_productos_lectura_id_lecturas",
            "lecturas",
            ["lectura_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.execute("UPDATE catalogo_productos SET origen = 'cotizacion' WHERE origen = 'aprendido'")

    with op.batch_alter_table("empresas") as b:
        b.add_column(sa.Column("lecturas_limite_mensual", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("empresas") as b:
        b.drop_column("lecturas_limite_mensual")
    op.execute("UPDATE catalogo_productos SET origen = 'aprendido' WHERE origen = 'cotizacion'")
    op.execute("UPDATE catalogo_productos SET origen = 'manual' WHERE origen = 'lectura'")
    with op.batch_alter_table("catalogo_productos") as b:
        b.drop_constraint("fk_catalogo_productos_lectura_id_lecturas", type_="foreignkey")
        b.drop_column("lectura_id")
        b.drop_column("precio_base")
    op.drop_index("ix_lecturas_empresa_creada", table_name="lecturas")
    op.drop_table("lecturas")
