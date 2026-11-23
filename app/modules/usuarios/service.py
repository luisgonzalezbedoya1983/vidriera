"""Gestión de usuarios dentro de una empresa (la usa el admin de la empresa, el superadmin y la CLI)."""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errores import Conflicto, NoEncontrado, Prohibido
from app.core.passwords import Contrasenas, password_temporal
from app.modules.usuarios.models import ROLES_ADMIN, Rol, Usuario
from app.modules.usuarios.repository import UsuariosRepositorio
from app.modules.usuarios.schemas import UsuarioEdicion, UsuarioSalida
from app.shared.fechas import ahora_utc

MSG_NO_EXISTE = "El usuario no existe."


class UsuariosServicio:
    def __init__(self, db: Session, empresa_id: int, contrasenas: Contrasenas) -> None:
        self.db = db
        self.repo = UsuariosRepositorio(db, empresa_id)
        self.contrasenas = contrasenas

    def listar(self) -> list[UsuarioSalida]:
        return [UsuarioSalida.model_validate(u) for u in self.repo.listar()]

    def _obtener(self, usuario_id: int) -> Usuario:
        u = self.repo.obtener(usuario_id)
        if u is None:
            raise NoEncontrado(MSG_NO_EXISTE)
        return u

    def crear(
        self, usuario: str, nombre: str, rol: Rol, *, password: str | None = None, commit: bool = True
    ) -> tuple[Usuario, str | None]:
        """Crea el usuario. Sin `password` genera una temporal (se devuelve una vez) y obliga a cambiarla."""
        temporal = None if password else password_temporal()
        nuevo = Usuario(
            usuario=usuario,
            nombre=nombre,
            rol=rol.value,
            password_hash=self.contrasenas.hash(password or temporal or ""),
            activo=True,
            debe_cambiar_password=password is None,
            sesion_version=1,
            creado_en=ahora_utc(),
        )
        try:
            with self.db.begin_nested():
                self.repo.agregar(nuevo)
        except IntegrityError as exc:
            raise Conflicto("Ese nombre de usuario ya existe. Elija otro.") from exc
        if commit:
            self.db.commit()
        return nuevo, temporal

    def actualizar(self, usuario_id: int, datos: UsuarioEdicion, *, actor_id: int) -> UsuarioSalida:
        u = self._obtener(usuario_id)
        if u.rol == Rol.SUPERADMIN:
            raise Prohibido("Un superadministrador solo se administra desde la línea de comandos.")
        era_admin_activo = u.activo and u.rol in ROLES_ADMIN
        sera_admin_activo = datos.activo and datos.rol in ROLES_ADMIN
        if era_admin_activo and not sera_admin_activo and self.repo.administradores_activos() <= 1:
            raise Conflicto("La empresa debe conservar al menos un administrador activo.")
        if u.id == actor_id and not datos.activo:
            raise Conflicto("No puede desactivar su propia cuenta.")
        if u.activo and not datos.activo:
            u.sesion_version += 1  # cierra sus sesiones
        u.nombre = datos.nombre
        u.rol = datos.rol
        u.activo = datos.activo
        self.db.commit()
        return UsuarioSalida.model_validate(u)

    def restablecer_password(self, usuario_id: int, *, puede_tocar_superadmin: bool) -> str:
        """Nueva contraseña temporal (se devuelve una sola vez); cierra las sesiones del usuario."""
        u = self._obtener(usuario_id)
        if u.rol == Rol.SUPERADMIN and not puede_tocar_superadmin:
            raise Prohibido("Solo un superadministrador puede restablecer esa cuenta.")
        temporal = password_temporal()
        u.password_hash = self.contrasenas.hash(temporal)
        u.debe_cambiar_password = True
        u.sesion_version += 1
        self.db.commit()
        return temporal
