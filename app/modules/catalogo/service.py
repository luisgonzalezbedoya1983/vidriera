from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errores import Conflicto, NoEncontrado
from app.modules.catalogo.models import ORIGEN_APRENDIDO, ORIGEN_MANUAL, ProductoCatalogo
from app.modules.catalogo.repository import CatalogoRepositorio
from app.modules.catalogo.schemas import ProductoEntrada, ProductoSalida, UsoProducto
from app.shared.fechas import ahora_utc
from app.shared.paginacion import Pagina
from app.shared.texto import huella, normalizar, terminos_busqueda

MIN_CARACTERES = 3
MAX_TEXTO_APRENDIDO = 2000


def clave_de(texto: str) -> str | None:
    """Clave de deduplicación de un detalle, o None si es muy corto para aprenderlo."""
    normalizado = normalizar(texto)
    if len(normalizado) < MIN_CARACTERES:
        return None
    return huella(normalizado)


class CatalogoServicio:
    def __init__(self, db: Session, empresa_id: int) -> None:
        self.db = db
        self.repo = CatalogoRepositorio(db, empresa_id)

    # ------------------------------------------------------------ aprendizaje
    def registrar_usos(
        self, usos: Iterable[UsoProducto], *, claves_previas: set[str], cuando: datetime
    ) -> None:
        """Aprende los detalles de una cotización guardada (no hace commit: va en la misma transacción).

        - Deduplica por texto normalizado.
        - `veces_usado` sube solo cuando el detalle es nuevo en esa cotización (`claves_previas`),
          así guardar varias veces la misma cotización no infla el contador.
        - Los productos eliminados (ignorados) no se reviven; los ocultos siguen ocultos.
        """
        por_clave: dict[str, UsoProducto] = {}
        for uso in usos:
            clave = clave_de(uso.texto)
            if clave and len(uso.texto.strip()) <= MAX_TEXTO_APRENDIDO:
                por_clave[clave] = uso  # si se repite en la misma cotización, queda el último valor
        existentes = self.repo.por_claves(por_clave)
        for clave, uso in por_clave.items():
            producto = existentes.get(clave)
            if producto is None:
                self._crear(uso.texto.strip(), clave, uso.valor, cuando, origen=ORIGEN_APRENDIDO, veces=1)
                continue
            if producto.ignorado:
                continue
            if clave not in claves_previas:
                producto.veces_usado += 1
            producto.ultimo_uso = cuando
            if uso.valor is not None:
                producto.ultimo_valor = uso.valor
            producto.actualizado = cuando

    def _crear(
        self, texto: str, clave: str, valor: int | None, cuando: datetime, *, origen: str, veces: int
    ) -> ProductoCatalogo:
        producto = ProductoCatalogo(
            texto=texto,
            clave=clave,
            busqueda=normalizar(texto),
            veces_usado=veces,
            ultimo_uso=cuando if veces else None,
            ultimo_valor=valor,
            favorito=False,
            oculto=False,
            ignorado=False,
            origen=origen,
            creado=cuando,
            actualizado=cuando,
        )
        try:
            with self.db.begin_nested():  # en PostgreSQL otra transacción pudo crearlo al mismo tiempo
                self.repo.agregar(producto)
        except IntegrityError:
            existente = self.repo.por_clave(clave)
            if existente is None:
                raise
            return existente
        return producto

    # ------------------------------------------------------------ consultas y edición manual
    def buscar(
        self, q: str | None, *, limit: int, offset: int, incluir_ocultos: bool
    ) -> Pagina[ProductoSalida]:
        filas, total = self.repo.buscar(
            terminos_busqueda(q), incluir_ocultos=incluir_ocultos, limit=limit, offset=offset
        )
        return Pagina[ProductoSalida](
            items=[ProductoSalida.model_validate(p) for p in filas], total=total, limit=limit, offset=offset
        )

    def _visible(self, producto_id: int) -> ProductoCatalogo:
        producto = self.repo.obtener(producto_id)
        if producto is None or producto.ignorado:
            raise NoEncontrado("El producto no existe o fue eliminado.")
        return producto

    def crear(self, datos: ProductoEntrada) -> tuple[ProductoSalida, bool]:
        """Agrega a mano; si ya existía eliminado, lo reactiva. Devuelve (producto, creado)."""
        ahora = ahora_utc()
        clave = clave_de(datos.texto)
        if clave is None:
            raise Conflicto("El texto es demasiado corto.")
        existente = self.repo.por_clave(clave)
        if existente is not None and not existente.ignorado:
            raise Conflicto("Ese producto ya está en el catálogo.")
        if existente is not None:
            producto = existente
            producto.ignorado = False
            producto.texto = datos.texto
            producto.actualizado = ahora
            creado = False
        else:
            producto = self._crear(datos.texto, clave, None, ahora, origen=ORIGEN_MANUAL, veces=0)
            creado = True
        producto.favorito = datos.favorito
        producto.oculto = datos.oculto
        if datos.ultimo_valor is not None:
            producto.ultimo_valor = datos.ultimo_valor
        self.db.commit()
        return ProductoSalida.model_validate(producto), creado

    def actualizar(self, producto_id: int, datos: ProductoEntrada) -> ProductoSalida:
        producto = self._visible(producto_id)
        clave = clave_de(datos.texto)
        if clave is None:
            raise Conflicto("El texto es demasiado corto.")
        if clave != producto.clave:
            otro = self.repo.por_clave(clave)
            if otro is not None:
                raise Conflicto(
                    "Ya existe un producto con ese texto"
                    + (" (fue eliminado; agréguelo de nuevo para recuperarlo)." if otro.ignorado else ".")
                )
            producto.clave = clave
        producto.texto = datos.texto
        producto.busqueda = normalizar(datos.texto)
        producto.favorito = datos.favorito
        producto.oculto = datos.oculto
        producto.ultimo_valor = datos.ultimo_valor
        producto.actualizado = ahora_utc()
        self.db.commit()
        return ProductoSalida.model_validate(producto)

    def eliminar(self, producto_id: int) -> None:
        producto = self._visible(producto_id)
        producto.ignorado = True
        producto.favorito = False
        producto.actualizado = ahora_utc()
        self.db.commit()

    def exportar(self) -> list[dict[str, object]]:
        return [
            {**ProductoSalida.model_validate(p).model_dump(mode="json"), "ignorado": p.ignorado}
            for p in self.repo.todos()
        ]
