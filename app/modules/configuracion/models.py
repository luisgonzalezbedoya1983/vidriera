from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.modelos import Base


class Configuracion(Base):
    """Clave/valor JSON por empresa. Hoy solo existe la clave 'negocio'."""

    __tablename__ = "configuracion"

    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id", ondelete="RESTRICT"), primary_key=True)
    clave: Mapped[str] = mapped_column(String(50), primary_key=True)
    valor: Mapped[dict[str, Any]] = mapped_column()
    actualizada: Mapped[datetime] = mapped_column()
