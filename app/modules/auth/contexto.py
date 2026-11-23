"""ContextoActual: quién hace la petición (usuario, empresa y rol), sacado de la cookie de sesión.

Todas las rutas de /api (salvo /api/login) dependen de `contexto_actual`. Los servicios de dominio
reciben el contexto y sus repositorios filtran siempre por `contexto.empresa_id`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select

from app.core.dependencias import DbSesion, obtener_gestor_sesiones
from app.core.errores import NoAutenticado, Prohibido
from app.core.seguridad import NOMBRE_COOKIE
from app.modules.empresas.models import Empresa
from app.modules.usuarios.models import ROLES_ADMIN, Rol, Usuario

# Con contraseña temporal solo se puede consultar la sesión, salir o cambiar la contraseña.
RUTAS_PERMITIDAS_CON_CAMBIO_PENDIENTE = frozenset({"/api/sesion", "/api/logout", "/api/cuenta/password"})


@dataclass(frozen=True)
class ContextoActual:
    usuario_id: int
    usuario: str
    nombre: str
    rol: Rol
    empresa_id: int
    empresa_nombre: str
    empresa_slug: str
    debe_cambiar_password: bool

    @property
    def es_admin(self) -> bool:
        return self.rol in ROLES_ADMIN


def contexto_actual(request: Request, db: DbSesion) -> ContextoActual:
    datos = obtener_gestor_sesiones(request).leer(request.cookies.get(NOMBRE_COOKIE))
    if datos is None:
        raise NoAutenticado("Debe iniciar sesión para continuar.")
    fila = db.execute(
        select(Usuario, Empresa)
        .join(Empresa, Empresa.id == Usuario.empresa_id)
        .where(Usuario.id == datos.usuario_id)
    ).first()
    if fila is None:
        raise NoAutenticado("Debe iniciar sesión para continuar.")
    usuario, empresa = fila
    if not usuario.activo or not empresa.activa or usuario.sesion_version != datos.sesion_version:
        raise NoAutenticado("Su sesión ya no es válida. Inicie sesión de nuevo.")
    ctx = ContextoActual(
        usuario_id=usuario.id,
        usuario=usuario.usuario,
        nombre=usuario.nombre,
        rol=Rol(usuario.rol),
        empresa_id=empresa.id,
        empresa_nombre=empresa.nombre,
        empresa_slug=empresa.slug,
        debe_cambiar_password=usuario.debe_cambiar_password,
    )
    if ctx.debe_cambiar_password and request.url.path not in RUTAS_PERMITIDAS_CON_CAMBIO_PENDIENTE:
        raise Prohibido("Debe cambiar su contraseña antes de continuar.", codigo="cambio_password_requerido")
    return ctx


Contexto = Annotated[ContextoActual, Depends(contexto_actual)]


def requerir_rol(*roles: Rol) -> Callable[[ContextoActual], ContextoActual]:
    permitidos = frozenset(roles)

    def _dependencia(ctx: Contexto) -> ContextoActual:
        if ctx.rol not in permitidos:
            raise Prohibido("No tiene permiso para esta acción.")
        return ctx

    return _dependencia


solo_admin = requerir_rol(Rol.ADMIN, Rol.SUPERADMIN)
solo_superadmin = requerir_rol(Rol.SUPERADMIN)

ContextoAdmin = Annotated[ContextoActual, Depends(solo_admin)]
ContextoSuperadmin = Annotated[ContextoActual, Depends(solo_superadmin)]
