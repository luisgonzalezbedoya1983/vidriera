"""Credenciales: búsqueda de usuarios por nombre de usuario (único en toda la plataforma).

Es la única consulta de usuarios que no filtra por empresa, porque al iniciar sesión todavía no se sabe
la empresa. Devuelve el usuario con su empresa para verificar que ambos estén activos.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.empresas.models import Empresa
from app.modules.usuarios.models import Usuario


class CredencialesRepositorio:
    def __init__(self, db: Session) -> None:
        self.db = db

    def por_login(self, usuario: str) -> tuple[Usuario, Empresa] | None:
        fila = self.db.execute(
            select(Usuario, Empresa)
            .join(Empresa, Empresa.id == Usuario.empresa_id)
            .where(Usuario.usuario == usuario)
        ).first()
        return (fila[0], fila[1]) if fila else None

    def por_id(self, usuario_id: int) -> Usuario | None:
        return self.db.get(Usuario, usuario_id)
