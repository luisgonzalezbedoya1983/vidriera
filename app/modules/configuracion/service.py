from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.modules.configuracion.repository import ConfiguracionRepositorio
from app.modules.configuracion.schemas import ConfiguracionNegocio
from app.modules.empresas.service import EmpresasServicio
from app.shared.fechas import ahora_utc

log = logging.getLogger(__name__)
CLAVE = "negocio"


def _solo_campos_conocidos(datos: Any, modelo: type[BaseModel]) -> Any:
    """Descarta claves que ya no existen en el esquema (datos guardados por versiones anteriores)."""
    if not isinstance(datos, dict):
        return datos
    limpio: dict[str, Any] = {}
    for clave, valor in datos.items():
        campo = modelo.model_fields.get(clave)
        if campo is None:
            continue
        anotacion = campo.annotation
        if isinstance(anotacion, type) and issubclass(anotacion, BaseModel):
            valor = _solo_campos_conocidos(valor, anotacion)
        limpio[clave] = valor
    return limpio


class ConfiguracionServicio:
    """Configuración de UNA empresa. Los datos del negocio (nombre, NIT, …) viven en la tabla empresas."""

    def __init__(self, db: Session, empresa_id: int) -> None:
        self.db = db
        self.empresa_id = empresa_id
        self.repo = ConfiguracionRepositorio(db, empresa_id)
        self.empresas = EmpresasServicio(db)

    def obtener(self) -> ConfiguracionNegocio:
        guardada = self.repo.leer(CLAVE) or {}
        guardada.pop("negocio", None)
        try:
            cfg = ConfiguracionNegocio.model_validate(_solo_campos_conocidos(guardada, ConfiguracionNegocio))
        except ValidationError:
            log.warning(
                "Configuración guardada no válida (empresa %s); se usan los valores por defecto",
                self.empresa_id,
            )
            cfg = ConfiguracionNegocio()
        cfg.negocio = self.empresas.datos_negocio(self.empresa_id)
        return cfg

    def guardar(self, datos: ConfiguracionNegocio) -> ConfiguracionNegocio:
        self.empresas.guardar_datos_negocio(self.empresa_id, datos.negocio)
        self.repo.guardar(CLAVE, datos.model_dump(mode="json", exclude={"negocio"}), ahora_utc())
        self.db.commit()
        return self.obtener()
