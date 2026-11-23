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

    session_secret: SecretStr = Field(min_length=32, description="Llave para firmar la cookie de sesión")
    database_url: str = "sqlite:////data/cotizaciones.db"

    cookie_secure: bool = True
    trust_fly_client_ip: bool = False
    log_level: str = "INFO"

    max_body_bytes: int = Field(default=256 * 1024, ge=1024)
    max_archivo_bytes: int = Field(default=512 * 1024, ge=1024, description="Logo y firma")

    # Límites de intentos de inicio de sesión
    login_max_intentos: int = Field(default=5, ge=1, description="Por IP")
    login_ventana_segundos: int = Field(default=60, ge=1)
    login_max_intentos_usuario: int = Field(default=10, ge=1, description="Por nombre de usuario")
    login_ventana_usuario_segundos: int = Field(default=15 * 60, ge=1)
    session_max_age_dias: int = Field(default=30, ge=1)

    # Argon2id con los parámetros mínimos de OWASP (ADR-023). En pruebas se bajan para ir rápido.
    argon2_tiempo: int = Field(default=2, ge=1)  # OWASP: argon2id m=19 MiB, t=2, p=1
    argon2_memoria_kib: int = Field(default=19 * 1024, ge=8)
    argon2_paralelismo: int = Field(default=1, ge=1)

    run_migrations: bool = True
    public_dir: Path = RAIZ_PROYECTO / "public"

    @property
    def session_max_age_segundos(self) -> int:
        return self.session_max_age_dias * 24 * 60 * 60
