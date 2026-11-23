"""Rastro de origen: cotización creada desde una lectura (cotizaciones.lectura_id y lecturas.cotizacion_id).

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("cotizaciones") as b:
        b.add_column(sa.Column("lectura_id", sa.Integer(), nullable=True))
        b.create_foreign_key(
            "fk_cotizaciones_lectura_id_lecturas", "lecturas", ["lectura_id"], ["id"], ondelete="SET NULL"
        )
    with op.batch_alter_table("lecturas") as b:
        b.add_column(sa.Column("cotizacion_id", sa.Integer(), nullable=True))
        b.create_foreign_key(
            "fk_lecturas_cotizacion_id_cotizaciones",
            "cotizaciones",
            ["cotizacion_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("lecturas") as b:
        b.drop_constraint("fk_lecturas_cotizacion_id_cotizaciones", type_="foreignkey")
        b.drop_column("cotizacion_id")
    with op.batch_alter_table("cotizaciones") as b:
        b.drop_constraint("fk_cotizaciones_lectura_id_lecturas", type_="foreignkey")
        b.drop_column("lectura_id")
