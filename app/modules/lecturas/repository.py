from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select

from app.modules.lecturas.models import Lectura
from app.shared.repositorio import RepositorioEmpresa


class LecturasRepositorio(RepositorioEmpresa):
    """Lecturas de UNA empresa."""

    def agregar(self, lectura: Lectura) -> None:
        lectura.empresa_id = self.empresa_id
        self.db.add(lectura)

    def obtener(self, lectura_id: int) -> Lectura | None:
        return self.db.scalar(select(Lectura).where(self._de_empresa(Lectura), Lectura.id == lectura_id))

    def contar_desde(self, desde: datetime) -> int:
        """Todas las lecturas creadas (también las que fallaron después de llamar a la API) cuentan."""
        consulta = (
            select(func.count())
            .select_from(Lectura)
            .where(self._de_empresa(Lectura), Lectura.creada_en >= desde)
        )
        return int(self.db.scalar(consulta) or 0)
