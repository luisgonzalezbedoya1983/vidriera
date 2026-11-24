from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Literal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errores import Conflicto, DatosInvalidos, NoEncontrado
from app.modules.catalogo.limpieza import sin_medidas
from app.modules.catalogo.models import ORIGEN_COTIZACION, ORIGEN_LECTURA, ORIGEN_MANUAL, ProductoCatalogo
from app.modules.catalogo.repository import CatalogoRepositorio
from app.modules.catalogo.schemas import ProductoEntrada, ProductoSalida, UsoProducto
from app.modules.lecturas.schemas import ItemParaCatalogo, ResultadoCatalogo
from app.shared.fechas import ahora_utc
from app.shared.paginacion import Pagina
from app.shared.texto import huella, normalizar, terminos_busqueda

MIN_CARACTERES = 3
MAX_TEXTO_APRENDIDO = 2000
MSG_SIN_TEXTO = "Escriba la descripción del producto: el catálogo no guarda medidas."


def clave_de(texto: str) -> str | None:
    """Clave de deduplicación de un detalle SIN sus medidas, o None si no queda texto útil para aprender."""
    normalizado = normalizar(sin_medidas(texto))
    if len(normalizado) < MIN_CARACTERES or not any(c.isalpha() for c in normalizado):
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
            texto = sin_medidas(uso.texto)
            clave = clave_de(texto)
            if clave and len(texto) <= MAX_TEXTO_APRENDIDO:
                # si se repite en la misma cotización, queda el último valor
                por_clave[clave] = UsoProducto(texto=texto, valor=uso.valor)
        existentes = self.repo.por_claves(por_clave)
        for clave, uso in por_clave.items():
            producto = existentes.get(clave)
            if producto is None:
                self._crear(uso.texto, clave, uso.valor, cuando, origen=ORIGEN_COTIZACION, veces=1)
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
        texto = sin_medidas(datos.texto)  # a mano tampoco se guardan medidas
        clave = clave_de(texto)
        if clave is None:
            raise DatosInvalidos(MSG_SIN_TEXTO)
        existente = self.repo.por_clave(clave)
        if existente is not None and not existente.ignorado:
            raise Conflicto("Ese producto ya está en el catálogo.")
        if existente is not None:
            producto = existente
            producto.ignorado = False
            producto.texto = texto
            producto.actualizado = ahora
            creado = False
        else:
            producto = self._crear(texto, clave, None, ahora, origen=ORIGEN_MANUAL, veces=0)
            creado = True
        producto.favorito = datos.favorito
        producto.oculto = datos.oculto
        if datos.ultimo_valor is not None:
            producto.ultimo_valor = datos.ultimo_valor
        if datos.precio_base is not None:
            producto.precio_base = datos.precio_base
        self.db.commit()
        return ProductoSalida.model_validate(producto), creado

    def actualizar(self, producto_id: int, datos: ProductoEntrada) -> ProductoSalida:
        producto = self._visible(producto_id)
        if datos.texto != producto.texto:  # marcar favorito u ocultar no toca un texto de antes de la 0.5.0
            self._cambiar_texto(producto, datos.texto)
        producto.favorito = datos.favorito
        producto.oculto = datos.oculto
        producto.ultimo_valor = datos.ultimo_valor
        producto.precio_base = datos.precio_base
        producto.actualizado = ahora_utc()
        self.db.commit()
        return ProductoSalida.model_validate(producto)

    def _cambiar_texto(self, producto: ProductoCatalogo, nuevo: str) -> None:
        texto = sin_medidas(nuevo)  # a mano tampoco se guardan medidas
        clave = clave_de(texto)
        if clave is None:
            raise DatosInvalidos(MSG_SIN_TEXTO)
        if clave != producto.clave:
            otro = self.repo.por_clave(clave)
            if otro is not None:
                raise Conflicto(
                    "Ya existe un producto con ese texto"
                    + (" (fue eliminado; agréguelo de nuevo para recuperarlo)." if otro.ignorado else ".")
                )
            producto.clave = clave
        producto.texto = texto
        producto.busqueda = normalizar(texto)

    def eliminar(self, producto_id: int) -> None:
        producto = self._visible(producto_id)
        producto.ignorado = True
        producto.favorito = False
        producto.actualizado = ahora_utc()
        self.db.commit()

    # ------------------------------------------------------------ desde una lectura de foto o PDF
    def existentes(self, textos: list[str]) -> dict[str, ProductoCatalogo]:
        """Productos del catálogo (incluidos los eliminados) que coinciden con estos textos, por texto."""
        claves = {t: c for t in textos if (c := clave_de(t))}
        por_clave = self.repo.por_claves(claves.values())
        return {t: por_clave[c] for t, c in claves.items() if c in por_clave}

    def agregar_desde_lectura(
        self, items: Iterable[ItemParaCatalogo], *, lectura_id: int
    ) -> list[ResultadoCatalogo]:
        """Reusa la deduplicación por texto normalizado. Un producto que ya existe solo cambia su
        precio base si la persona lo confirmó (`actualizar_precio`); uno eliminado solo vuelve si lo
        pidió (`reactivar`)."""
        ahora = ahora_utc()
        resultados: list[ResultadoCatalogo] = []
        for item in items:
            texto = sin_medidas(item.detalle)
            clave = clave_de(texto)
            if clave is None:
                resultados.append(
                    ResultadoCatalogo(detalle=item.detalle, resultado="sin_texto", producto_id=None)
                )
                continue
            existente = self.repo.por_clave(clave)
            if existente is None:
                nuevo = self._crear(texto, clave, None, ahora, origen=ORIGEN_LECTURA, veces=0)
                nuevo.precio_base = item.precio_base
                nuevo.lectura_id = lectura_id
                resultados.append(ResultadoCatalogo(detalle=texto, resultado="creado", producto_id=nuevo.id))
                continue
            if existente.ignorado and not item.reactivar:
                resultados.append(ResultadoCatalogo(detalle=texto, resultado="ignorado", producto_id=None))
                continue
            resultado: Literal["precio_actualizado", "reactivado", "ya_existe"] = "ya_existe"
            if existente.ignorado:
                existente.ignorado = False
                resultado = "reactivado"
            if item.actualizar_precio or resultado == "reactivado":
                if item.precio_base is not None:
                    existente.precio_base = item.precio_base
                    existente.lectura_id = lectura_id
                if resultado != "reactivado":
                    resultado = "precio_actualizado"
            existente.actualizado = ahora
            resultados.append(ResultadoCatalogo(detalle=texto, resultado=resultado, producto_id=existente.id))
        self.db.commit()
        return resultados

    def exportar(self) -> list[dict[str, object]]:
        return [
            {**ProductoSalida.model_validate(p).model_dump(mode="json"), "ignorado": p.ignorado}
            for p in self.repo.todos()
        ]
