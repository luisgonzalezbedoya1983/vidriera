from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select

from app.modules.configuracion.models import Configuracion
from app.shared.repositorio import RepositorioEmpresa


class ConfiguracionRepositorio(RepositorioEmpresa):
    def _fila(self, clave: str) -> Configuracion | None:
        return self.db.scalar(
            select(Configuracion).where(self._de_empresa(Configuracion), Configuracion.clave == clave)
        )

    def leer(self, clave: str) -> dict[str, Any] | None:
        fila = self._fila(clave)
        return dict(fila.valor) if fila else None

    def guardar(self, clave: str, valor: dict[str, Any], cuando: datetime) -> None:
        fila = self._fila(clave)
        if fila is None:
            self.db.add(
                Configuracion(empresa_id=self.empresa_id, clave=clave, valor=valor, actualizada=cuando)
            )
        else:
            fila.valor = valor
            fila.actualizada = cuando
