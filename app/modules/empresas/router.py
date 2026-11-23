"""Empresa propia (logo y firma) y administración de empresas (solo superadmin)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.concurrency import run_in_threadpool

from app.core.dependencias import Config, DbSesion, Hasher
from app.core.errores import DatosInvalidos
from app.modules.auth.contexto import Contexto, ContextoSuperadmin, solo_admin, solo_superadmin
from app.modules.empresas.models import EmpresaArchivo
from app.modules.empresas.schemas import (
    ArchivoSalida,
    EmpresaConUsuarios,
    EmpresaCreada,
    EmpresaEntrada,
    EmpresaSalida,
    NuevaEmpresa,
)
from app.modules.empresas.service import ArchivosServicio, EmpresasServicio
from app.modules.usuarios.models import Rol
from app.modules.usuarios.schemas import NuevoUsuario, PasswordRestablecida, UsuarioCreado, UsuarioSalida
from app.modules.usuarios.service import UsuariosServicio

TipoArchivo = Literal["logo", "firma"]

router = APIRouter(prefix="/empresa", tags=["empresa"])
router_admin = APIRouter(
    prefix="/admin/empresas", tags=["plataforma"], dependencies=[Depends(solo_superadmin)]
)


def archivos(db: DbSesion, ctx: Contexto, settings: Config) -> ArchivosServicio:
    return ArchivosServicio(db, ctx.empresa_id, settings.max_archivo_bytes)


Archivos = Annotated[ArchivosServicio, Depends(archivos)]


def _respuesta(request: Request, a: EmpresaArchivo, cache: str) -> Response:
    etiqueta = f'"{a.sha256}"'
    cabeceras = {"ETag": etiqueta, "Cache-Control": cache, "X-Content-Type-Options": "nosniff"}
    if request.headers.get("if-none-match") == etiqueta:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=cabeceras)
    return Response(a.bytes, media_type=a.mime, headers=cabeceras)


@router.get("/archivos")
def vigentes(srv: Archivos) -> list[ArchivoSalida]:
    return [ArchivoSalida.model_validate(a) for t in ("logo", "firma") if (a := srv.vigente(t)) is not None]


@router.get("/archivos/{sha256}")
def archivo_por_sha(sha256: str, request: Request, srv: Archivos) -> Response:
    """Un logo o firma por su huella (lo usan las versiones ya enviadas). Nunca cambia: caché larga."""
    return _respuesta(request, srv.por_sha(sha256), "private, max-age=31536000, immutable")


@router.get("/{tipo}")
def archivo_vigente(tipo: TipoArchivo, request: Request, srv: Archivos) -> Response:
    return _respuesta(request, srv.obtener_vigente(tipo), "private, no-cache")


@router.put("/{tipo}", dependencies=[Depends(solo_admin)])
async def subir(tipo: TipoArchivo, request: Request, srv: Archivos) -> ArchivoSalida:
    """Cuerpo = la imagen (PNG o JPEG) tal cual, con su Content-Type."""
    datos = await request.body()
    if request.headers.get("content-type", "").split(";")[0].strip() not in ("image/png", "image/jpeg"):
        raise DatosInvalidos("Formato no permitido: suba una imagen PNG o JPEG.")
    archivo = await run_in_threadpool(srv.subir, tipo, datos)
    return ArchivoSalida.model_validate(archivo)


@router.delete("/{tipo}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(solo_admin)])
def quitar(tipo: TipoArchivo, srv: Archivos) -> None:
    srv.quitar(tipo)


# ---------------------------------------------------------------- plataforma (superadmin)
def plataforma(db: DbSesion, contrasenas: Hasher) -> EmpresasServicio:
    return EmpresasServicio(db, contrasenas)


Plataforma = Annotated[EmpresasServicio, Depends(plataforma)]


@router_admin.get("")
def listar_empresas(srv: Plataforma) -> list[EmpresaConUsuarios]:
    return srv.listar()


@router_admin.post("", status_code=status.HTTP_201_CREATED)
def crear_empresa(datos: NuevaEmpresa, srv: Plataforma) -> EmpresaCreada:
    return srv.crear_con_admin(datos)


@router_admin.put("/{empresa_id}")
def editar_empresa(
    empresa_id: int, datos: EmpresaEntrada, srv: Plataforma, ctx: ContextoSuperadmin
) -> EmpresaSalida:
    return srv.actualizar(empresa_id, datos, empresa_propia=ctx.empresa_id)


@router_admin.get("/{empresa_id}/usuarios")
def usuarios_de_empresa(empresa_id: int, srv: Plataforma) -> list[UsuarioSalida]:
    return srv.usuarios_de(empresa_id)


@router_admin.post("/{empresa_id}/usuarios", status_code=status.HTTP_201_CREATED)
def crear_usuario_en_empresa(
    empresa_id: int, datos: NuevoUsuario, srv: Plataforma, db: DbSesion, contrasenas: Hasher
) -> UsuarioCreado:
    """Crea un usuario (normalmente el primer admin) en cualquier empresa."""
    srv.usuarios_de(empresa_id)  # 404 si la empresa no existe
    usuario, temporal = UsuariosServicio(db, empresa_id, contrasenas).crear(
        datos.usuario, datos.nombre, Rol(datos.rol)
    )
    return UsuarioCreado(usuario=UsuarioSalida.model_validate(usuario), password_temporal=temporal or "")


@router_admin.post("/{empresa_id}/usuarios/{usuario_id}/restablecer")
def restablecer_en_empresa(
    empresa_id: int, usuario_id: int, srv: Plataforma, db: DbSesion, contrasenas: Hasher
) -> PasswordRestablecida:
    srv.usuarios_de(empresa_id)
    temporal = UsuariosServicio(db, empresa_id, contrasenas).restablecer_password(
        usuario_id, puede_tocar_superadmin=True
    )
    return PasswordRestablecida(password_temporal=temporal)
