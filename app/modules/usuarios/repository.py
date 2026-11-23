from __future__ import annotations

from sqlalchemy import func, select

from app.modules.usuarios.models import ROLES_ADMIN, Usuario
from app.shared.repositorio import RepositorioEmpresa


class UsuariosRepositorio(RepositorioEmpresa):
    """Usuarios de UNA empresa."""

    def listar(self) -> list[Usuario]:
        consulta = (
            select(Usuario).where(self._de_empresa(Usuario)).order_by(Usuario.activo.desc(), Usuario.usuario)
        )
        return list(self.db.scalars(consulta))

    def obtener(self, usuario_id: int) -> Usuario | None:
        return self.db.scalar(select(Usuario).where(self._de_empresa(Usuario), Usuario.id == usuario_id))

    def agregar(self, usuario: Usuario) -> None:
        usuario.empresa_id = self.empresa_id
        self.db.add(usuario)

    def administradores_activos(self) -> int:
        consulta = (
            select(func.count())
            .select_from(Usuario)
            .where(
                self._de_empresa(Usuario),
                Usuario.activo.is_(True),
                Usuario.rol.in_([r.value for r in ROLES_ADMIN]),
            )
        )
        return int(self.db.scalar(consulta) or 0)

    def contar(self) -> int:
        return int(
            self.db.scalar(select(func.count()).select_from(Usuario).where(self._de_empresa(Usuario))) or 0
        )
