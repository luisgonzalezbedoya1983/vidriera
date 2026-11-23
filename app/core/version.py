"""Versión de la aplicación (versionado semántico), leída de los metadatos del paquete."""

from __future__ import annotations

import tomllib
from functools import cache
from importlib import metadata

from app.core.config import RAIZ_PROYECTO

NOMBRE_PAQUETE = "cotizaciones-aluvidrios"


@cache
def version_app() -> str:
    try:
        return metadata.version(NOMBRE_PAQUETE)
    except metadata.PackageNotFoundError:
        # Sin instalar como paquete (desarrollo o Docker): se lee de pyproject.toml.
        try:
            with (RAIZ_PROYECTO / "pyproject.toml").open("rb") as f:
                return str(tomllib.load(f)["project"]["version"])
        except OSError, KeyError, tomllib.TOMLDecodeError:
            return "desconocida"
