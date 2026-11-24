"""Vínculo entre una lectura y la cotización que se creó a partir de ella (lo usa cotizaciones).

Siempre dentro de la empresa: una lectura de otra empresa "no existe" (404), nunca se puede vincular.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.errores import NoEncontrado
from app.modules.lecturas.repository import LecturasRepositorio


class VinculoLecturas:
    def __init__(self, db: Session, empresa_id: int) -> None:
        self.repo = LecturasRepositorio(db, empresa_id)

    def validar(self, lectura_id: int | None) -> None:
        if lectura_id is not None and self.repo.obtener(lectura_id) is None:
            raise NoEncontrado("La lectura de origen no existe.")

    def vincular(self, lectura_id: int, cotizacion_id: int) -> None:
        lectura = self.repo.obtener(lectura_id)
        if lectura is None:  # pragma: no cover - validar() ya lo revisó en la misma transacción
            raise NoEncontrado("La lectura de origen no existe.")
        if lectura.cotizacion_id is None:  # si de una lectura salen varias cotizaciones, queda la primera
            lectura.cotizacion_id = cotizacion_id
