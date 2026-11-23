"""Base de los repositorios de dominio: TODA consulta se limita a una empresa.

Los repositorios de dominio heredan de `RepositorioEmpresa`, reciben `empresa_id` al construirse y usan
`self._de_empresa(Modelo)` (o filtran `Modelo.empresa_id == self.empresa_id`) en cada consulta.
No existe `db.get(Modelo, id)` en un repositorio de dominio: buscar por id sin filtrar la empresa
dejaría leer datos ajenos. Una prueba de arquitectura revisa esta regla.
"""

from __future__ import annotations

from typing import Any, Protocol

from sqlalchemy import ColumnElement
from sqlalchemy.orm import Mapped, Session


class ConEmpresa(Protocol):
    empresa_id: Mapped[int]


class RepositorioEmpresa:
    def __init__(self, db: Session, empresa_id: int) -> None:
        if not isinstance(empresa_id, int) or isinstance(empresa_id, bool) or empresa_id < 1:
            raise ValueError("empresa_id no válido")
        self.db = db
        self.empresa_id = empresa_id

    def _de_empresa(self, modelo: Any) -> ColumnElement[bool]:
        condicion: ColumnElement[bool] = modelo.empresa_id == self.empresa_id
        return condicion
