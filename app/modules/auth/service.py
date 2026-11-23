from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.core.errores import DatosInvalidos, DemasiadosIntentos, NoAutenticado
from app.core.limitador import LimitadorIntentos
from app.core.passwords import Contrasenas
from app.modules.auth.repository import CredencialesRepositorio
from app.modules.empresas.models import Empresa
from app.modules.usuarios.models import Usuario
from app.modules.usuarios.schemas import MIN_PASSWORD
from app.shared.fechas import ahora_utc

log = logging.getLogger(__name__)
MSG_CREDENCIALES = "Usuario o contraseña incorrectos."


class AuthServicio:
    def __init__(
        self,
        db: Session,
        contrasenas: Contrasenas,
        limitador_ip: LimitadorIntentos,
        limitador_usuario: LimitadorIntentos,
    ) -> None:
        self.db = db
        self.repo = CredencialesRepositorio(db)
        self.contrasenas = contrasenas
        self.limitador_ip = limitador_ip
        self.limitador_usuario = limitador_usuario

    def iniciar_sesion(self, usuario: str, password: str, ip: str) -> tuple[Usuario, Empresa]:
        login = usuario.strip().lower()
        for limitador, clave in ((self.limitador_ip, f"ip:{ip}"), (self.limitador_usuario, f"u:{login}")):
            espera = limitador.registrar(clave)
            if espera:
                log.warning("Límite de intentos de inicio de sesión alcanzado (%s)", clave.split(":")[0])
                raise DemasiadosIntentos(
                    f"Demasiados intentos. Espere {espera} segundos e intente de nuevo.", reintentar_en=espera
                )
        fila = self.repo.por_login(login)
        # Se verifica un hash siempre (uno ficticio si el usuario no existe): mismo tiempo de respuesta.
        correcta = self.contrasenas.verificar(fila[0].password_hash if fila else None, password)
        if fila is None or not correcta or not fila[0].activo or not fila[1].activa:
            log.info("Intento de inicio de sesión fallido")
            raise NoAutenticado(MSG_CREDENCIALES, codigo="credenciales_incorrectas")
        u, empresa = fila
        if self.contrasenas.necesita_rehash(u.password_hash):
            u.password_hash = self.contrasenas.hash(password)
        u.ultimo_ingreso = ahora_utc()
        self.db.commit()
        self.limitador_usuario.limpiar(f"u:{login}")
        return u, empresa

    def cambiar_password(self, usuario_id: int, actual: str, nueva: str) -> Usuario:
        u = self.repo.por_id(usuario_id)
        if u is None:  # pragma: no cover - el contexto ya lo validó
            raise NoAutenticado("Debe iniciar sesión para continuar.")
        if not self.contrasenas.verificar(u.password_hash, actual):
            raise DatosInvalidos("La contraseña actual no es correcta.", codigo="password_actual_incorrecta")
        validar_password_nueva(nueva, u.usuario, actual)
        u.password_hash = self.contrasenas.hash(nueva)
        u.debe_cambiar_password = False
        u.sesion_version += 1  # cierra las demás sesiones; la actual recibe una cookie nueva
        self.db.commit()
        return u


def validar_password_nueva(nueva: str, usuario: str, actual: str | None = None) -> None:
    if len(nueva) < MIN_PASSWORD:
        raise DatosInvalidos(f"La contraseña nueva debe tener al menos {MIN_PASSWORD} caracteres.")
    if nueva.strip().lower() == usuario.lower():
        raise DatosInvalidos("La contraseña no puede ser igual al nombre de usuario.")
    if actual is not None and nueva == actual:
        raise DatosInvalidos("La contraseña nueva debe ser distinta de la actual.")
