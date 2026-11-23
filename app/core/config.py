"""Configuración de la aplicación leída de variables de entorno (y de .env en desarrollo)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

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

    # Lectura de cotizaciones desde fotos o PDF (Claude). Sin ANTHROPIC_API_KEY queda deshabilitada.
    anthropic_api_key: SecretStr | None = None
    lectura_extractor: Literal["auto", "claude", "falso"] = Field(
        default="auto",
        description="auto: Claude si hay clave; falso: lector determinista (pruebas y desarrollo)",
    )
    lectura_modelo: str = "claude-haiku-5-5"
    lectura_effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    lectura_max_tokens: int = Field(default=16_000, ge=1024)
    lectura_timeout_segundos: float = Field(default=120.0, ge=5)
    lectura_max_reintentos: int = Field(default=2, ge=0, le=5)
    lectura_limite_mensual_defecto: int = Field(default=10, ge=0)
    lectura_max_lado: int = Field(
        default=1568, ge=512, le=8000, description="Lado largo máximo de la foto (px)"
    )
    lectura_max_bytes: int = Field(default=8 * 1024 * 1024, ge=1024)
    lectura_max_paginas_pdf: int = Field(default=10, ge=1)

    run_migrations: bool = True
    public_dir: Path = RAIZ_PROYECTO / "public"

    @property
    def session_max_age_segundos(self) -> int:
        return self.session_max_age_dias * 24 * 60 * 60
