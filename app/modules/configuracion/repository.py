from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.modules.configuracion.models import Configuracion


class ConfiguracionRepositorio:
    def __init__(self, db: Session) -> None:
        self.db = db

    def leer(self, clave: str) -> dict[str, Any] | None:
        fila = self.db.get(Configuracion, clave)
        return dict(fila.valor) if fila else None

    def guardar(self, clave: str, valor: dict[str, Any], cuando: datetime) -> None:
        fila = self.db.get(Configuracion, clave)
        if fila is None:
            self.db.add(Configuracion(clave=clave, valor=valor, actualizada=cuando))
        else:
            fila.valor = valor
            fila.actualizada = cuando
