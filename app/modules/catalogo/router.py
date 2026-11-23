from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencias import DbSesion
from app.modules.auth.contexto import Contexto, solo_admin
from app.modules.catalogo.schemas import ProductoEntrada, ProductoSalida
from app.modules.catalogo.service import CatalogoServicio
from app.shared.paginacion import Pagina

router = APIRouter(prefix="/catalogo", tags=["catálogo"])


def servicio(db: DbSesion, ctx: Contexto) -> CatalogoServicio:
    return CatalogoServicio(db, ctx.empresa_id)


Servicio = Annotated[CatalogoServicio, Depends(servicio)]


@router.get("")
def buscar(
    srv: Servicio,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 6,
    offset: Annotated[int, Query(ge=0)] = 0,
    incluir_ocultos: bool = False,
) -> Pagina[ProductoSalida]:
    return srv.buscar(q, limit=limit, offset=offset, incluir_ocultos=incluir_ocultos)


@router.post("", status_code=status.HTTP_201_CREATED)
def crear(datos: ProductoEntrada, srv: Servicio, respuesta: Response) -> ProductoSalida:
    producto, creado = srv.crear(datos)
    if not creado:
        respuesta.status_code = status.HTTP_200_OK
    return producto


@router.put("/{producto_id}")
def actualizar(producto_id: int, datos: ProductoEntrada, srv: Servicio) -> ProductoSalida:
    return srv.actualizar(producto_id, datos)


@router.delete("/{producto_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(solo_admin)])
def eliminar(producto_id: int, srv: Servicio) -> None:
    srv.eliminar(producto_id)
