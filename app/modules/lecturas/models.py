"""Lecturas de cotizaciones desde una foto o un PDF.

La imagen o el PDF NUNCA se guardan: se procesan en memoria y se descartan. Solo queda el resultado
extraído (y los datos de uso de la API para controlar costos). Ver docs/ARQUITECTURA.md (ADR-022).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.modelos import Base

ESTADO_PROCESANDO = "procesando"
ESTADO_LISTA = "lista"
ESTADO_ERROR = "error"


class Lectura(Base):
    __tablename__ = "lecturas"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id", ondelete="RESTRICT"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="RESTRICT"))
    estado: Mapped[str] = mapped_column(String(12))
    tipo_archivo: Mapped[str] = mapped_column(String(30))  # solo el tipo y el tamaño, nunca el contenido
    tamano_bytes: Mapped[int] = mapped_column()
    resultado: Mapped[dict[str, Any] | None] = mapped_column()
    error: Mapped[str | None] = mapped_column(Text)
    error_codigo: Mapped[str | None] = mapped_column(String(40))
    modelo: Mapped[str] = mapped_column(String(60))
    tokens_entrada: Mapped[int | None] = mapped_column()
    tokens_salida: Mapped[int | None] = mapped_column()
    request_id: Mapped[str | None] = mapped_column(String(120))
    # Cotización creada desde esta lectura (use_alter: cotizaciones también apunta a lecturas).
    cotizacion_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "cotizaciones.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_lecturas_cotizacion_id_cotizaciones",
        )
    )
    creada_en: Mapped[datetime] = mapped_column()
    terminada_en: Mapped[datetime | None] = mapped_column()

    __table_args__ = (Index("ix_lecturas_empresa_creada", "empresa_id", "creada_en"),)
