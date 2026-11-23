from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.empresas.models import Empresa, EmpresaArchivo
from app.modules.usuarios.models import Usuario
from app.shared.repositorio import RepositorioEmpresa


class EmpresasRepositorio:
    """Tabla de empresas (inquilinos). Solo la usan la administración de la plataforma, la CLI
    y la lectura de la empresa propia; no contiene datos de dominio."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def listar(self) -> list[tuple[Empresa, int]]:
        usuarios = (
            select(Usuario.empresa_id, func.count().label("n")).group_by(Usuario.empresa_id).subquery("u")
        )
        consulta = (
            select(Empresa, func.coalesce(usuarios.c.n, 0))
            .outerjoin(usuarios, usuarios.c.empresa_id == Empresa.id)
            .order_by(Empresa.id)
        )
        return [(e, int(n)) for e, n in self.db.execute(consulta)]

    def obtener(self, empresa_id: int) -> Empresa | None:
        return self.db.get(Empresa, empresa_id)

    def por_slug(self, slug: str) -> Empresa | None:
        return self.db.scalar(select(Empresa).where(Empresa.slug == slug))

    def agregar(self, empresa: Empresa) -> None:
        self.db.add(empresa)


class ArchivosRepositorio(RepositorioEmpresa):
    """Logo y firma de UNA empresa."""

    def vigente(self, tipo: str) -> EmpresaArchivo | None:
        return self.db.scalar(
            select(EmpresaArchivo).where(
                self._de_empresa(EmpresaArchivo),
                EmpresaArchivo.tipo == tipo,
                EmpresaArchivo.vigente.is_(True),
            )
        )

    def por_sha(self, sha256: str) -> EmpresaArchivo | None:
        return self.db.scalar(
            select(EmpresaArchivo)
            .where(self._de_empresa(EmpresaArchivo), EmpresaArchivo.sha256 == sha256)
            .limit(1)
        )

    def por_contenido(self, tipo: str, sha256: str) -> EmpresaArchivo | None:
        return self.db.scalar(
            select(EmpresaArchivo).where(
                self._de_empresa(EmpresaArchivo), EmpresaArchivo.tipo == tipo, EmpresaArchivo.sha256 == sha256
            )
        )

    def quitar_vigencia(self, tipo: str) -> None:
        self.db.execute(
            update(EmpresaArchivo)
            .where(self._de_empresa(EmpresaArchivo), EmpresaArchivo.tipo == tipo)
            .values(vigente=False)
            .execution_options(synchronize_session="fetch")
        )

    def agregar(self, archivo: EmpresaArchivo) -> None:
        archivo.empresa_id = self.empresa_id
        self.db.add(archivo)
