"""Modelo de cotizaciones.

Multiempresa: todas las tablas llevan `empresa_id` (también las hijas, para que cada consulta pueda
filtrar por empresa sin depender de un JOIN). El número es único por empresa.

Preparado para clientes: cuando exista el módulo `clientes`, se agrega una columna opcional
`cliente_id` (FK a clientes.id, ON DELETE SET NULL) con una migración nueva. Los campos de texto
`cliente`, `empresa` y `cedula` se conservan como "foto" de los datos impresos en la cotización.
Ver docs/ARQUITECTURA.md (ADR-007).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Index, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.cotizaciones.calculos import subtotal
from app.shared.modelos import Base, ConMarcasDeTiempo

EMPRESA_FK = "empresas.id"


class Cotizacion(ConMarcasDeTiempo, Base):
    __tablename__ = "cotizaciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey(EMPRESA_FK, ondelete="RESTRICT"))
    numero: Mapped[int] = mapped_column()  # consecutivo por empresa
    cliente: Mapped[str] = mapped_column(String(150), default="")
    empresa: Mapped[str] = mapped_column(String(150), default="")
    cedula: Mapped[str] = mapped_column(String(30), default="")
    proyecto: Mapped[str] = mapped_column(String(120), default="")
    ciudad: Mapped[str] = mapped_column(String(80), default="")
    fecha: Mapped[date | None] = mapped_column()
    intro: Mapped[str] = mapped_column(String(500), default="")
    condiciones: Mapped[str] = mapped_column(Text, default="")
    total_manual: Mapped[int | None] = mapped_column(BigInteger)
    mostrar_total: Mapped[bool] = mapped_column(default=True)
    plantilla_pdf: Mapped[str | None] = mapped_column(String(30))
    dias_validez: Mapped[int | None] = mapped_column()
    # Solo las diferencias con los textos de la configuración (ver configuracion/schemas.py).
    textos: Mapped[dict[str, Any]] = mapped_column("textos_personalizados", default=dict)
    # Factura o cotización leída (foto/PDF) de la que salió, si aplica.
    lectura_id: Mapped[int | None] = mapped_column(ForeignKey("lecturas.id", ondelete="SET NULL"))
    envios: Mapped[int] = mapped_column(default=0)
    version: Mapped[int] = mapped_column(default=1)
    busqueda: Mapped[str] = mapped_column(Text, default="")
    eliminada_en: Mapped[datetime | None] = mapped_column()

    items: Mapped[list[CotizacionItem]] = relationship(
        order_by="CotizacionItem.orden", cascade="all, delete-orphan", lazy="selectin"
    )
    totales_extra: Mapped[list[CotizacionTotal]] = relationship(
        order_by="CotizacionTotal.orden", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (
        UniqueConstraint("empresa_id", "numero", name="uq_cotizaciones_empresa_numero"),
        Index("ix_cotizaciones_lista", "empresa_id", "eliminada_en", "actualizada"),
    )
    # Concurrencia optimista: el ORM agrega "WHERE version = :v" a cada UPDATE.
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012


class CotizacionItem(Base):
    __tablename__ = "cotizacion_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey(EMPRESA_FK, ondelete="RESTRICT"), index=True)
    cotizacion_id: Mapped[int] = mapped_column(ForeignKey("cotizaciones.id", ondelete="CASCADE"), index=True)
    orden: Mapped[int] = mapped_column()
    detalle: Mapped[str] = mapped_column(Text, default="")
    cantidad: Mapped[int] = mapped_column(default=1)
    valor_unitario: Mapped[int | None] = mapped_column(BigInteger)

    @property
    def subtotal(self) -> int | None:
        return subtotal(self.cantidad, self.valor_unitario)


class CotizacionTotal(Base):
    """Totales alternativos ("TOTAL CON VIDRIO ESPEJO"...)."""

    __tablename__ = "cotizacion_totales"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey(EMPRESA_FK, ondelete="RESTRICT"), index=True)
    cotizacion_id: Mapped[int] = mapped_column(ForeignKey("cotizaciones.id", ondelete="CASCADE"), index=True)
    orden: Mapped[int] = mapped_column()
    etiqueta: Mapped[str] = mapped_column(String(120))
    valor: Mapped[int] = mapped_column(BigInteger)
    # SUBTOTAL, DESCUENTO e IVA de una factura se dibujan antes de la fila TOTAL; los alternativos, después.
    antes_del_total: Mapped[bool] = mapped_column(default=False)


class CotizacionVersion(Base):
    """Copia inmutable de lo que se envió (se crea al generar cada PDF)."""

    __tablename__ = "cotizacion_versiones"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey(EMPRESA_FK, ondelete="RESTRICT"), index=True)
    cotizacion_id: Mapped[int] = mapped_column(ForeignKey("cotizaciones.id", ondelete="RESTRICT"), index=True)
    numero: Mapped[int] = mapped_column()
    plantilla: Mapped[str] = mapped_column(String(30))
    total: Mapped[int] = mapped_column(BigInteger)
    snapshot: Mapped[dict[str, Any]] = mapped_column()
    creada_en: Mapped[datetime] = mapped_column()

    __table_args__ = (UniqueConstraint("cotizacion_id", "numero", name="uq_cotizacion_versiones_numero"),)


class VersionInmutable(Exception):
    pass


@event.listens_for(CotizacionVersion, "before_update")
@event.listens_for(CotizacionVersion, "before_delete")
def _proteger_version(*_: object) -> None:
    raise VersionInmutable("Las versiones enviadas no se pueden modificar ni borrar.")
