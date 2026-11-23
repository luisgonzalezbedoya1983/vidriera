from __future__ import annotations

import logging

from app.core.errores import DemasiadosIntentos, NoAutenticado
from app.core.limitador import LimitadorIntentos
from app.core.seguridad import GestorSesiones, password_correcta

log = logging.getLogger(__name__)


class AuthServicio:
    def __init__(self, password: str, sesiones: GestorSesiones, limitador: LimitadorIntentos) -> None:
        self._password = password
        self._sesiones = sesiones
        self._limitador = limitador

    def iniciar_sesion(self, password: str, ip: str) -> str:
        """Devuelve el token de sesión o lanza un error de dominio."""
        espera = self._limitador.registrar(f"login:{ip}")
        if espera:
            log.warning("Límite de intentos de inicio de sesión alcanzado")
            raise DemasiadosIntentos(
                f"Demasiados intentos. Espere {espera} segundos e intente de nuevo.", reintentar_en=espera
            )
        if not password_correcta(password, self._password):
            log.info("Intento de inicio de sesión con contraseña incorrecta")
            raise NoAutenticado("Contraseña incorrecta.", codigo="password_incorrecta")
        return self._sesiones.crear()
