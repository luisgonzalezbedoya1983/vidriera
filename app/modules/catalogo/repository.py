from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import func, select

from app.modules.catalogo.models import ProductoCatalogo
from app.shared.repositorio import RepositorioEmpresa
from app.shared.texto import escapar_like


class CatalogoRepositorio(RepositorioEmpresa):
    """Catálogo de UNA empresa."""

    def obtener(self, producto_id: int) -> ProductoCatalogo | None:
        return self.db.scalar(
            select(ProductoCatalogo).where(
                self._de_empresa(ProductoCatalogo), ProductoCatalogo.id == producto_id
            )
        )

    def por_clave(self, clave: str) -> ProductoCatalogo | None:
        return self.db.scalar(
            select(ProductoCatalogo).where(
                self._de_empresa(ProductoCatalogo), ProductoCatalogo.clave == clave
            )
        )

    def por_claves(self, claves: Iterable[str]) -> dict[str, ProductoCatalogo]:
        lista = list(set(claves))
        if not lista:
            return {}
        filas = self.db.scalars(
            select(ProductoCatalogo).where(
                self._de_empresa(ProductoCatalogo), ProductoCatalogo.clave.in_(lista)
            )
        )
        return {p.clave: p for p in filas}

    def agregar(self, producto: ProductoCatalogo) -> None:
        producto.empresa_id = self.empresa_id
        self.db.add(producto)

    def buscar(
        self, terminos: list[str], *, incluir_ocultos: bool, limit: int, offset: int
    ) -> tuple[list[ProductoCatalogo], int]:
        condiciones = [self._de_empresa(ProductoCatalogo), ProductoCatalogo.ignorado.is_(False)]
        if not incluir_ocultos:
            condiciones.append(ProductoCatalogo.oculto.is_(False))
        for termino in terminos:
            condiciones.append(ProductoCatalogo.busqueda.like(f"%{escapar_like(termino)}%", escape="\\"))
        total = self.db.scalar(select(func.count()).select_from(ProductoCatalogo).where(*condiciones)) or 0
        consulta = (
            select(ProductoCatalogo)
            .where(*condiciones)
            .order_by(
                ProductoCatalogo.favorito.desc(),
                ProductoCatalogo.veces_usado.desc(),
                ProductoCatalogo.ultimo_uso.desc().nulls_last(),
                ProductoCatalogo.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(consulta)), int(total)

    def todos(self) -> list[ProductoCatalogo]:
        return list(
            self.db.scalars(
                select(ProductoCatalogo)
                .where(self._de_empresa(ProductoCatalogo))
                .order_by(ProductoCatalogo.id)
            )
        )
