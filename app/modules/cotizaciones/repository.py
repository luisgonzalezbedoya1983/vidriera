from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.cotizaciones.models import Cotizacion, CotizacionVersion
from app.shared.texto import escapar_like


class CotizacionesRepositorio:
    def __init__(self, db: Session) -> None:
        self.db = db

    def obtener(self, cotizacion_id: int, *, incluir_eliminadas: bool = False) -> Cotizacion | None:
        cot = self.db.get(Cotizacion, cotizacion_id)
        if cot is None or (cot.eliminada_en is not None and not incluir_eliminadas):
            return None
        return cot

    def agregar(self, cot: Cotizacion) -> None:
        self.db.add(cot)

    def listar(self, terminos: list[str], *, limit: int, offset: int) -> tuple[list[Cotizacion], int]:
        condiciones = [Cotizacion.eliminada_en.is_(None)]
        for termino in terminos:
            condiciones.append(Cotizacion.busqueda.like(f"%{escapar_like(termino)}%", escape="\\"))
        total = self.db.scalar(select(func.count()).select_from(Cotizacion).where(*condiciones)) or 0
        consulta = (
            select(Cotizacion)
            .where(*condiciones)
            .order_by(Cotizacion.actualizada.desc(), Cotizacion.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(consulta)), int(total)

    def todas(self, *, incluir_eliminadas: bool) -> list[Cotizacion]:
        consulta = select(Cotizacion).order_by(Cotizacion.numero)
        if not incluir_eliminadas:
            consulta = consulta.where(Cotizacion.eliminada_en.is_(None))
        return list(self.db.scalars(consulta))

    def registrar_envio(self, cotizacion_id: int, cuando: datetime) -> int | None:
        """Suma 1 a `envios` de forma atómica y devuelve el nuevo valor (= número de versión)."""
        sentencia = (
            update(Cotizacion)
            .where(Cotizacion.id == cotizacion_id, Cotizacion.eliminada_en.is_(None))
            .values(envios=Cotizacion.envios + 1, actualizada=cuando)
            .returning(Cotizacion.envios)
            .execution_options(synchronize_session=False)
        )
        valor = self.db.execute(sentencia).scalar_one_or_none()
        return int(valor) if valor is not None else None

    def agregar_version(self, version: CotizacionVersion) -> None:
        self.db.add(version)

    def versiones(self, cotizacion_id: int) -> list[CotizacionVersion]:
        consulta = (
            select(CotizacionVersion)
            .where(CotizacionVersion.cotizacion_id == cotizacion_id)
            .order_by(CotizacionVersion.numero.desc())
        )
        return list(self.db.scalars(consulta))

    def version(self, cotizacion_id: int, version_id: int) -> CotizacionVersion | None:
        v = self.db.get(CotizacionVersion, version_id)
        return v if v is not None and v.cotizacion_id == cotizacion_id else None

    def todas_las_versiones(self) -> list[CotizacionVersion]:
        consulta = select(CotizacionVersion).order_by(
            CotizacionVersion.cotizacion_id, CotizacionVersion.numero
        )
        return list(self.db.scalars(consulta))
