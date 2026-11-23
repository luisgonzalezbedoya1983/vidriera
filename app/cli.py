"""Línea de comandos de operación.

    python -m app.cli crear-empresa --nombre "Pruebas Luis" --slug pruebas
    python -m app.cli crear-usuario --empresa pruebas --usuario luis --nombre "Luis" --rol superadmin
    python -m app.cli restablecer-password --usuario mauricio
    python -m app.cli listar

Usa DATABASE_URL (en Fly: /data/cotizaciones.db) y aplica las migraciones pendientes antes de empezar.
Sin `--password-stdin` genera una contraseña temporal fuerte, la muestra UNA vez y obliga a cambiarla.
Dentro del contenedor, si se ejecuta como root, baja a el usuario `app` para no dejar archivos de la base
con dueño root.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from typing import TextIO

from sqlalchemy import select

from app.core.config import Settings
from app.core.db import BaseDatos
from app.core.errores import ErrorDominio
from app.core.migraciones import aplicar_migraciones
from app.core.passwords import Contrasenas
from app.modules.auth.service import validar_password_nueva
from app.modules.empresas.models import Empresa
from app.modules.empresas.schemas import validar_slug
from app.modules.empresas.service import EmpresasServicio
from app.modules.usuarios.models import Rol, Usuario
from app.modules.usuarios.schemas import normalizar_usuario
from app.modules.usuarios.service import UsuariosServicio


def _bajar_privilegios() -> None:  # pragma: no cover - solo aplica dentro del contenedor
    if os.name != "posix" or os.geteuid() != 0:
        return
    try:
        import pwd

        app = pwd.getpwnam("app")
    except KeyError, ImportError:
        return
    os.setgid(app.pw_gid)
    os.setuid(app.pw_uid)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m app.cli", description="Operación de Cotizaciones (empresas y usuarios)"
    )
    sub = p.add_subparsers(dest="comando", required=True)

    e = sub.add_parser("crear-empresa", help="Crea una empresa (configuración genérica, catálogo vacío)")
    e.add_argument("--nombre", required=True)
    e.add_argument("--slug", required=True, help="identificador corto: minúsculas, números y guiones")

    u = sub.add_parser("crear-usuario", help="Crea un usuario en una empresa")
    u.add_argument("--empresa", required=True, help="slug de la empresa")
    u.add_argument("--usuario", required=True)
    u.add_argument("--nombre", required=True)
    u.add_argument("--rol", required=True, choices=[r.value for r in Rol])
    u.add_argument("--password-stdin", action="store_true", help="lee la contraseña de la entrada estándar")

    r = sub.add_parser("restablecer-password", help="Genera una contraseña temporal nueva")
    r.add_argument("--usuario", required=True)

    sub.add_parser("listar", help="Lista empresas y usuarios")
    return p


def ejecutar(
    argumentos: Sequence[str], *, settings: Settings | None = None, entrada: TextIO | None = None
) -> int:
    args = _parser().parse_args(argumentos)
    settings = settings or Settings()
    entrada = entrada or sys.stdin
    bd = BaseDatos(settings.database_url)
    contrasenas = Contrasenas(
        settings.argon2_tiempo, settings.argon2_memoria_kib, settings.argon2_paralelismo
    )
    try:
        aplicar_migraciones(bd.engine)
        with bd.sesion(escritura=args.comando != "listar") as db:
            plataforma = EmpresasServicio(db, contrasenas)
            if args.comando == "crear-empresa":
                empresa = plataforma.crear_empresa(args.nombre, validar_slug(args.slug))
                print(f"Empresa creada: {empresa.nombre} (slug {empresa.slug}, id {empresa.id})")
            elif args.comando == "crear-usuario":
                empresa = plataforma.por_slug(args.empresa)
                login = normalizar_usuario(args.usuario)
                password = None
                if args.password_stdin:
                    password = entrada.readline().rstrip("\n")
                    validar_password_nueva(password, login)
                usuario, temporal = UsuariosServicio(db, empresa.id, contrasenas).crear(
                    login, args.nombre, Rol(args.rol), password=password
                )
                print(f"Usuario creado: {usuario.usuario} ({usuario.rol}) en {empresa.nombre}")
                if temporal:
                    print(f"Contraseña temporal (se muestra una sola vez): {temporal}")
                    print("Al entrar, la app pedirá cambiarla.")
            elif args.comando == "restablecer-password":
                login = normalizar_usuario(args.usuario)
                u = db.scalar(select(Usuario).where(Usuario.usuario == login))
                if u is None:
                    raise ErrorDominio(f"No existe el usuario '{login}'.")
                temporal = UsuariosServicio(db, u.empresa_id, contrasenas).restablecer_password(
                    u.id, puede_tocar_superadmin=True
                )
                print(f"Contraseña temporal de {login} (se muestra una sola vez): {temporal}")
            else:
                for empresa in db.scalars(select(Empresa).order_by(Empresa.id)):
                    estado = "activa" if empresa.activa else "INACTIVA"
                    print(f"[{empresa.id}] {empresa.nombre} (slug {empresa.slug}, {estado})")
                    for u in db.scalars(
                        select(Usuario).where(Usuario.empresa_id == empresa.id).order_by(Usuario.usuario)
                    ):
                        marcas = [u.rol, "activo" if u.activo else "INACTIVO"]
                        if u.debe_cambiar_password:
                            marcas.append("debe cambiar contraseña")
                        print(f"    - {u.usuario} · {u.nombre} · {', '.join(marcas)}")
        return 0
    except (ErrorDominio, ValueError) as exc:
        mensaje = exc.mensaje if isinstance(exc, ErrorDominio) else str(exc)
        print(f"Error: {mensaje}", file=sys.stderr)
        return 1
    finally:
        bd.cerrar()


def main() -> None:  # pragma: no cover
    _bajar_privilegios()
    sys.exit(ejecutar(sys.argv[1:]))


if __name__ == "__main__":  # pragma: no cover
    main()
