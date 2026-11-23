from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, or_, select

from app.modules.lecturas.extractores import CODIGOS_QUE_NO_CUENTAN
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
        """Cuentan todas las lecturas creadas, también las que fallaron después de llamar a la API, salvo
        las que fallaron por causas ajenas al usuario (por ejemplo, el límite de gasto de la cuenta)."""
        consulta = (
            select(func.count())
            .select_from(Lectura)
            .where(
                self._de_empresa(Lectura),
                Lectura.creada_en >= desde,
                or_(Lectura.error_codigo.is_(None), Lectura.error_codigo.not_in(CODIGOS_QUE_NO_CUENTAN)),
            )
        )
        return int(self.db.scalar(consulta) or 0)
