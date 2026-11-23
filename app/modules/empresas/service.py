from __future__ import annotations

import hashlib

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errores import Conflicto, DatosInvalidos, NoEncontrado
from app.core.passwords import Contrasenas
from app.modules.configuracion.schemas import DatosNegocio
from app.modules.empresas.imagenes import validar_imagen
from app.modules.empresas.models import TIPOS_ARCHIVO, Empresa, EmpresaArchivo
from app.modules.empresas.repository import ArchivosRepositorio, EmpresasRepositorio
from app.modules.empresas.schemas import (
    EmpresaConUsuarios,
    EmpresaCreada,
    EmpresaEntrada,
    EmpresaSalida,
    NuevaEmpresa,
)
from app.modules.usuarios.models import Rol
from app.modules.usuarios.schemas import UsuarioSalida
from app.modules.usuarios.service import UsuariosServicio
from app.shared.fechas import ahora_utc

MSG_NO_EXISTE = "La empresa no existe."


class EmpresasServicio:
    """Plataforma: crear, editar y activar empresas (superadmin y CLI)."""

    def __init__(self, db: Session, contrasenas: Contrasenas | None = None) -> None:
        self.db = db
        self.repo = EmpresasRepositorio(db)
        self.contrasenas = contrasenas

    def _obtener(self, empresa_id: int) -> Empresa:
        e = self.repo.obtener(empresa_id)
        if e is None:
            raise NoEncontrado(MSG_NO_EXISTE)
        return e

    def listar(self) -> list[EmpresaConUsuarios]:
        return [
            EmpresaConUsuarios(**EmpresaSalida.model_validate(e).model_dump(), usuarios=n)
            for e, n in self.repo.listar()
        ]

    def por_slug(self, slug: str) -> Empresa:
        e = self.repo.por_slug(slug.strip().lower())
        if e is None:
            raise NoEncontrado(f"No existe la empresa '{slug}'.")
        return e

    def crear_empresa(self, nombre: str, slug: str, *, commit: bool = True) -> Empresa:
        empresa = Empresa(nombre=nombre.strip(), slug=slug, activa=True, creada_en=ahora_utc())
        try:
            with self.db.begin_nested():
                self.repo.agregar(empresa)
        except IntegrityError as exc:
            raise Conflicto("Ya existe una empresa con ese identificador (slug).") from exc
        if commit:
            self.db.commit()
        return empresa

    def crear_con_admin(self, datos: NuevaEmpresa) -> EmpresaCreada:
        """Empresa nueva (configuración genérica, catálogo vacío, consecutivo en 001) con su primer admin."""
        if self.contrasenas is None:  # pragma: no cover - error de programación
            raise RuntimeError("Se requiere el servicio de contraseñas")
        empresa = self.crear_empresa(datos.nombre, datos.slug, commit=False)
        usuarios = UsuariosServicio(self.db, empresa.id, self.contrasenas)
        admin, temporal = usuarios.crear(datos.admin.usuario, datos.admin.nombre, Rol.ADMIN, commit=False)
        self.db.commit()
        return EmpresaCreada(
            empresa=EmpresaSalida.model_validate(empresa),
            admin=UsuarioSalida.model_validate(admin),
            password_temporal=temporal or "",
        )

    def actualizar(self, empresa_id: int, datos: EmpresaEntrada, *, empresa_propia: int) -> EmpresaSalida:
        e = self._obtener(empresa_id)
        if e.id == empresa_propia and not datos.activa:
            raise Conflicto("No puede desactivar su propia empresa.")
        e.nombre = datos.nombre
        e.slug = datos.slug
        # Desactivar invalida las sesiones de sus usuarios (se revisa en cada petición).
        e.activa = datos.activa
        if "lecturas_limite_mensual" in datos.model_fields_set:
            e.lecturas_limite_mensual = datos.lecturas_limite_mensual
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise Conflicto("Ya existe una empresa con ese identificador (slug).") from exc
        return EmpresaSalida.model_validate(e)

    def usuarios_de(self, empresa_id: int) -> list[UsuarioSalida]:
        self._obtener(empresa_id)
        if self.contrasenas is None:  # pragma: no cover
            raise RuntimeError("Se requiere el servicio de contraseñas")
        return UsuariosServicio(self.db, empresa_id, self.contrasenas).listar()

    def limite_lecturas(self, empresa_id: int) -> int | None:
        return self._obtener(empresa_id).lecturas_limite_mensual

    # ------------------------------------------------------------ datos del negocio de una empresa
    def datos_negocio(self, empresa_id: int) -> DatosNegocio:
        e = self._obtener(empresa_id)
        return DatosNegocio(
            nombre=e.nombre, nit=e.nit, direccion=e.direccion, telefono=e.telefono, correo=e.correo
        )

    def guardar_datos_negocio(self, empresa_id: int, datos: DatosNegocio) -> None:
        e = self._obtener(empresa_id)
        if not datos.nombre.strip():
            raise DatosInvalidos("El nombre del negocio no puede quedar vacío.")
        e.nombre = datos.nombre.strip()
        e.nit, e.direccion, e.telefono, e.correo = datos.nit, datos.direccion, datos.telefono, datos.correo


class ArchivosServicio:
    """Logo y firma de la empresa del usuario."""

    def __init__(self, db: Session, empresa_id: int, maximo_bytes: int) -> None:
        self.db = db
        self.repo = ArchivosRepositorio(db, empresa_id)
        self.maximo = maximo_bytes

    @staticmethod
    def _tipo(tipo: str) -> str:
        if tipo not in TIPOS_ARCHIVO:
            raise NoEncontrado("Archivo no encontrado.")
        return tipo

    def vigente(self, tipo: str) -> EmpresaArchivo | None:
        return self.repo.vigente(self._tipo(tipo))

    def obtener_vigente(self, tipo: str) -> EmpresaArchivo:
        a = self.vigente(tipo)
        if a is None:
            raise NoEncontrado("La empresa no tiene este archivo.")
        return a

    def por_sha(self, sha256: str) -> EmpresaArchivo:
        a = self.repo.por_sha(sha256.lower()) if len(sha256) == 64 else None
        if a is None:
            raise NoEncontrado("Archivo no encontrado.")
        return a

    def subir(self, tipo: str, datos: bytes) -> EmpresaArchivo:
        tipo = self._tipo(tipo)
        info = validar_imagen(datos, self.maximo)
        sha = hashlib.sha256(datos).hexdigest()
        self.repo.quitar_vigencia(tipo)
        existente = self.repo.por_contenido(tipo, sha)  # el mismo archivo subido antes: se reactiva
        if existente is not None:
            existente.vigente = True
            existente.actualizado_en = ahora_utc()
            archivo = existente
        else:
            archivo = EmpresaArchivo(
                tipo=tipo,
                sha256=sha,
                mime=info.mime,
                ancho=info.ancho,
                alto=info.alto,
                bytes=datos,
                vigente=True,
                actualizado_en=ahora_utc(),
            )
            self.repo.agregar(archivo)
        self.db.commit()
        return archivo

    def quitar(self, tipo: str) -> None:
        """Deja la empresa sin logo o sin firma. El archivo se conserva para las versiones ya enviadas."""
        self.repo.quitar_vigencia(self._tipo(tipo))
        self.db.commit()
