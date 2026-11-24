"""Ítems con cantidad entera y valor unitario; filas antes del TOTAL.

- cotizacion_items: `cantidad` (texto) y `valor` (total de la línea) pasan a `cantidad` (entero >= 1) y
  `valor_unitario`. El total de cada cotización NO cambia y no se pierde ningún texto:
    · cantidad vieja entera (1..100000) y valor divisible exacto: cantidad = n, unitario = valor / n
      (si el valor es null, cantidad = n y el unitario sigue null);
    · si no: cantidad = 1, unitario = valor, y el texto viejo queda completo al final del detalle, en líneas
      nuevas (salvo vacío o "1").
- catalogo_productos.ultimo_valor pasa a significar valor UNITARIO: se recalcula donde se puede deducir (hay
  un ítem con el mismo texto cuyo total de línea es ese último valor). precio_base lo fijó la persona: no se
  toca.
- cotizacion_totales.antes_del_total (false en todo lo existente).
- Las versiones enviadas (cotizacion_versiones) NO se tocan.

En modo `--sql` (PostgreSQL) la conversión de los ítems va en SQL; el recálculo del catálogo se omite.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-24
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import context, op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MAX_CANTIDAD = 100_000
ENTERO = re.compile(r"[1-9][0-9]{0,5}")


def convertir(detalle: str, cantidad: str, valor: int | None) -> tuple[str, int, int | None]:
    """(detalle, cantidad, valor_unitario). Misma regla que public/js/items.js (convertirItem)."""
    texto = cantidad.strip()
    if ENTERO.fullmatch(texto) and int(texto) <= MAX_CANTIDAD:
        n = int(texto)
        if valor is None:
            return detalle, n, None
        if valor % n == 0:
            return detalle, n, valor // n
    if texto in ("", "1"):
        return detalle, 1, valor
    return (f"{detalle}\n{cantidad}" if detalle else cantidad), 1, valor


def _clave(texto: str) -> str:
    """Clave del catálogo como era hasta 0005 (copia: una migración da siempre el mismo resultado)."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    normalizado = re.sub(r"\s+", " ", sin_tildes.casefold()).strip()
    return hashlib.sha256(normalizado.encode("utf-8")).hexdigest()


def _tabla_items() -> sa.TableClause:
    return sa.table(
        "cotizacion_items",
        sa.column("id", sa.Integer()),
        sa.column("empresa_id", sa.Integer()),
        sa.column("cotizacion_id", sa.Integer()),
        sa.column("detalle", sa.Text()),
        sa.column("cantidad", sa.Text()),
        sa.column("valor", sa.BigInteger()),
        sa.column("cantidad_n", sa.Integer()),
        sa.column("valor_unitario", sa.BigInteger()),
    )


def _convertir_datos() -> None:
    bind = op.get_bind()
    items = _tabla_items()
    cots = sa.table("cotizaciones", sa.column("id", sa.Integer()), sa.column("actualizada", sa.DateTime()))
    filas = bind.execute(
        sa.select(
            items.c.id,
            items.c.empresa_id,
            items.c.detalle,
            items.c.cantidad,
            items.c.valor,
            cots.c.actualizada,
        )
        .join_from(items, cots, cots.c.id == items.c.cotizacion_id)
        .order_by(cots.c.actualizada, items.c.id)
    ).all()
    # (empresa, clave del texto viejo, total de la línea) -> último unitario cotizado así
    unitarios: dict[tuple[int, str, int], int] = {}
    for item_id, empresa_id, detalle, cantidad, valor, _ in filas:
        nuevo_detalle, n, unitario = convertir(detalle or "", cantidad or "", valor)
        bind.execute(
            items.update()
            .where(items.c.id == item_id)
            .values(detalle=nuevo_detalle, cantidad_n=n, valor_unitario=unitario)
        )
        if valor is not None and unitario is not None:
            unitarios[(empresa_id, _clave(detalle or ""), valor)] = unitario
    productos = sa.table(
        "catalogo_productos",
        sa.column("id", sa.Integer()),
        sa.column("empresa_id", sa.Integer()),
        sa.column("clave", sa.String()),
        sa.column("ultimo_valor", sa.BigInteger()),
    )
    for pid, empresa_id, clave, ultimo in bind.execute(
        sa.select(productos.c.id, productos.c.empresa_id, productos.c.clave, productos.c.ultimo_valor).where(
            productos.c.ultimo_valor.is_not(None)
        )
    ).all():
        unitario = unitarios.get((empresa_id, clave, ultimo))
        if unitario is not None and unitario != ultimo:
            bind.execute(productos.update().where(productos.c.id == pid).values(ultimo_valor=unitario))


SQL_POSTGRESQL = r"""
WITH t AS (
    SELECT id, detalle, cantidad, valor, regexp_replace(cantidad, '^\s+|\s+$', '', 'g') AS texto
    FROM cotizacion_items
), n AS (
    SELECT t.*, CASE WHEN texto ~ '^[1-9][0-9]{0,5}$' THEN CAST(texto AS INTEGER) END AS numero FROM t
), c AS (
    SELECT n.*, (
        numero IS NOT NULL AND numero <= 100000 AND (valor IS NULL OR mod(valor, numero) = 0)
    ) AS exacta
    FROM n
)
UPDATE cotizacion_items AS i SET
    cantidad_n = CASE WHEN c.exacta THEN c.numero ELSE 1 END,
    valor_unitario = CASE WHEN c.exacta THEN c.valor / c.numero ELSE c.valor END,
    detalle = CASE
        WHEN c.exacta OR c.texto IN ('', '1') THEN c.detalle
        WHEN c.detalle = '' THEN c.cantidad
        ELSE c.detalle || chr(10) || c.cantidad
    END
FROM c WHERE c.id = i.id
"""


def upgrade() -> None:
    with op.batch_alter_table("cotizacion_items") as b:
        b.add_column(sa.Column("cantidad_n", sa.Integer(), nullable=True))
        b.add_column(sa.Column("valor_unitario", sa.BigInteger(), nullable=True))
    if context.is_offline_mode():
        op.execute(sa.text(SQL_POSTGRESQL))
    else:
        _convertir_datos()
    with op.batch_alter_table("cotizacion_items") as b:
        b.drop_column("cantidad")
        b.drop_column("valor")
    with op.batch_alter_table("cotizacion_items") as b:
        b.alter_column("cantidad_n", new_column_name="cantidad", existing_type=sa.Integer(), nullable=False)

    with op.batch_alter_table("cotizacion_totales") as b:
        b.add_column(sa.Column("antes_del_total", sa.Boolean(), nullable=True))
    op.execute(
        sa.table("cotizacion_totales", sa.column("antes_del_total", sa.Boolean()))
        .update()
        .values(antes_del_total=sa.false())
    )
    with op.batch_alter_table("cotizacion_totales") as b:
        b.alter_column("antes_del_total", existing_type=sa.Boolean(), nullable=False)


def downgrade() -> None:
    """Vuelve a texto y total de línea sin cambiar totales. Lo que pasó al detalle se queda ahí."""
    with op.batch_alter_table("cotizacion_totales") as b:
        b.drop_column("antes_del_total")
    with op.batch_alter_table("cotizacion_items") as b:
        b.add_column(sa.Column("cantidad_texto", sa.Text(), nullable=True))
        b.add_column(sa.Column("valor", sa.BigInteger(), nullable=True))
    t: Any = sa.table(
        "cotizacion_items",
        sa.column("cantidad", sa.Integer()),
        sa.column("cantidad_texto", sa.Text()),
        sa.column("valor", sa.BigInteger()),
        sa.column("valor_unitario", sa.BigInteger()),
    )
    op.execute(
        t.update().values(
            cantidad_texto=sa.cast(t.c.cantidad, sa.Text()), valor=t.c.cantidad * t.c.valor_unitario
        )
    )
    with op.batch_alter_table("cotizacion_items") as b:
        b.drop_column("cantidad")
        b.drop_column("valor_unitario")
    with op.batch_alter_table("cotizacion_items") as b:
        b.alter_column("cantidad_texto", new_column_name="cantidad", existing_type=sa.Text(), nullable=False)
