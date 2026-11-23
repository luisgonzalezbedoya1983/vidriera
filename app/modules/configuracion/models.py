from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.modelos import Base


class Configuracion(Base):
    """Clave/valor JSON. Hoy solo existe la clave 'negocio'; otros módulos pueden agregar las suyas."""

    __tablename__ = "configuracion"

    clave: Mapped[str] = mapped_column(String(50), primary_key=True)
    valor: Mapped[dict[str, Any]] = mapped_column()
    actualizada: Mapped[datetime] = mapped_column()
