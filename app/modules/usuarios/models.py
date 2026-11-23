"""Usuarios: cada uno pertenece a una empresa y tiene un rol."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.modelos import Base


class Rol(StrEnum):
    SUPERADMIN = "superadmin"  # administra la plataforma (empresas); en datos solo ve su empresa
    ADMIN = "admin"  # todo dentro de su empresa
    VENDEDOR = "vendedor"  # cotizaciones y catálogo


ROLES_ADMIN = frozenset({Rol.SUPERADMIN, Rol.ADMIN})


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id", ondelete="RESTRICT"), index=True)
    usuario: Mapped[str] = mapped_column(String(60), unique=True)  # siempre en minúsculas
    nombre: Mapped[str] = mapped_column(String(120))
    rol: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(255))
    activo: Mapped[bool] = mapped_column(default=True)
    debe_cambiar_password: Mapped[bool] = mapped_column(default=True)
    sesion_version: Mapped[int] = mapped_column(default=1)
    ultimo_ingreso: Mapped[datetime | None] = mapped_column()
    creado_en: Mapped[datetime] = mapped_column()

    __table_args__ = (CheckConstraint("rol IN ('superadmin', 'admin', 'vendedor')", name="rol_valido"),)
