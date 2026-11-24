"""Catálogo de productos que se alimenta solo con los ítems de las cotizaciones.

Es la semilla del futuro módulo "Productos y precios": más adelante se le agregan
unidad, precio de lista, categoría, etc., sin cambiar cómo lo usan las cotizaciones.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.modelos import Base

ORIGEN_COTIZACION = "cotizacion"  # aprendido al guardar una cotización
ORIGEN_MANUAL = "manual"
ORIGEN_LECTURA = "lectura"  # agregado desde la lectura de una foto o PDF
ORIGEN_SEMILLA = "semilla"  # carga inicial de la migración 0002


class ProductoCatalogo(Base):
    __tablename__ = "catalogo_productos"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id", ondelete="RESTRICT"))
    texto: Mapped[str] = mapped_column(Text)
    # sha256 del texto normalizado (sin tildes, minúsculas, espacios colapsados): deduplica.
    clave: Mapped[str] = mapped_column(String(64))  # única por empresa
    busqueda: Mapped[str] = mapped_column(Text)
    veces_usado: Mapped[int] = mapped_column(default=0)
    ultimo_uso: Mapped[datetime | None] = mapped_column()
    # Los dos son valores UNITARIOS: el último se aprende al guardar cotizaciones; el precio base lo fija la
    # persona (a mano o desde una lectura).
    ultimo_valor: Mapped[int | None] = mapped_column(BigInteger)
    precio_base: Mapped[int | None] = mapped_column(BigInteger)
    favorito: Mapped[bool] = mapped_column(default=False)
    oculto: Mapped[bool] = mapped_column(default=False)
    # Eliminado por la persona: no se muestra y el aprendizaje automático no lo revive.
    ignorado: Mapped[bool] = mapped_column(default=False)
    origen: Mapped[str] = mapped_column(String(20), default=ORIGEN_COTIZACION)
    lectura_id: Mapped[int | None] = mapped_column(ForeignKey("lecturas.id", ondelete="SET NULL"))
    creado: Mapped[datetime] = mapped_column()
    actualizado: Mapped[datetime] = mapped_column()

    __table_args__ = (
        UniqueConstraint("empresa_id", "clave", name="uq_catalogo_productos_empresa_clave"),
        Index("ix_catalogo_productos_orden", "empresa_id", "ignorado", "oculto", "veces_usado"),
    )
