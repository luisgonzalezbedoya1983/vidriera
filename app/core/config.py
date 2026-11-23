"""Configuración de la aplicación leída de variables de entorno (y de .env en desarrollo)."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Variables de entorno. Los secretos vienen de `fly secrets` en producción."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_password: SecretStr = Field(min_length=8, description="Contraseña única del negocio")
    session_secret: SecretStr = Field(min_length=32, description="Llave para firmar la cookie de sesión")
    database_url: str = "sqlite:////data/cotizaciones.db"

    cookie_secure: bool = True
    trust_fly_client_ip: bool = False
    log_level: str = "INFO"

    max_body_bytes: int = Field(default=256 * 1024, ge=1024)
    login_max_intentos: int = Field(default=5, ge=1)
    login_ventana_segundos: int = Field(default=60, ge=1)
    session_max_age_dias: int = Field(default=30, ge=1)

    run_migrations: bool = True
    public_dir: Path = RAIZ_PROYECTO / "public"

    @property
    def session_max_age_segundos(self) -> int:
        return self.session_max_age_dias * 24 * 60 * 60
