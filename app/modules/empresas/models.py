"""Empresas (inquilinos) y sus archivos (logo y firma)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, Index, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.modelos import Base

TIPOS_ARCHIVO = ("logo", "firma")


class Empresa(Base):
    __tablename__ = "empresas"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150))
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    activa: Mapped[bool] = mapped_column(default=True)
    # Datos del negocio (encabezado de la plantilla profesional)
    nit: Mapped[str] = mapped_column(String(40), default="")
    direccion: Mapped[str] = mapped_column(String(160), default="")
    telefono: Mapped[str] = mapped_column(String(60), default="")
    correo: Mapped[str] = mapped_column(String(120), default="")
    # Lecturas de fotos por mes; None = LECTURA_LIMITE_MENSUAL_DEFECTO. Lo cambia solo el superadmin.
    lecturas_limite_mensual: Mapped[int | None] = mapped_column()
    creada_en: Mapped[datetime] = mapped_column()


class EmpresaArchivo(Base):
    """Logo o firma. Cada versión subida es una fila nueva identificada por su sha256 (nunca se
    sobrescribe): las versiones de PDF ya enviadas guardan el sha256 y siguen encontrando su imagen.
    `vigente` marca la que se usa para los PDF nuevos."""

    __tablename__ = "empresa_archivos"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id", ondelete="RESTRICT"))
    tipo: Mapped[str] = mapped_column(String(10))
    sha256: Mapped[str] = mapped_column(String(64))
    mime: Mapped[str] = mapped_column(String(30))
    ancho: Mapped[int] = mapped_column()
    alto: Mapped[int] = mapped_column()
    bytes: Mapped[bytes] = mapped_column(LargeBinary)
    vigente: Mapped[bool] = mapped_column(default=True)
    actualizado_en: Mapped[datetime] = mapped_column()

    __table_args__ = (
        UniqueConstraint("empresa_id", "tipo", "sha256", name="uq_empresa_archivos_contenido"),
        Index("ix_empresa_archivos_vigente", "empresa_id", "tipo", "vigente"),
    )
