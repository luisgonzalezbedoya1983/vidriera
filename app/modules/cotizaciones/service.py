"""Lógica de negocio de cotizaciones."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.core.errores import Conflicto, NoEncontrado
from app.modules.auth.contexto import ContextoActual
from app.modules.catalogo.schemas import UsoProducto
from app.modules.catalogo.service import CatalogoServicio, clave_de
from app.modules.configuracion.service import ConfiguracionServicio
from app.modules.cotizaciones.documento import referencia_archivo, resolver_documento
from app.modules.cotizaciones.models import Cotizacion, CotizacionItem, CotizacionTotal, CotizacionVersion
from app.modules.cotizaciones.repository import CotizacionesRepositorio
from app.modules.cotizaciones.schemas import (
    CotizacionActualizacion,
    CotizacionEntrada,
    CotizacionResumen,
    CotizacionSalida,
    VersionDetalle,
    VersionResumen,
)
from app.modules.empresas.service import ArchivosServicio
from app.modules.lecturas.vinculos import VinculoLecturas
from app.shared.fechas import ahora_utc, fecha_corta, hoy_colombia
from app.shared.paginacion import Pagina
from app.shared.secuencias import siguiente_valor
from app.shared.texto import normalizar, terminos_busqueda

SECUENCIA = "cotizaciones"
MSG_NO_EXISTE = "La cotización no existe o fue eliminada."
MSG_CONFLICTO = (
    "Esta cotización fue modificada en otro dispositivo. Ábrala de nuevo desde Guardadas "
    "(o use “Usar como base” para no perder sus cambios)."
)


def texto_busqueda(cot: Cotizacion) -> str:
    """Texto normalizado (sin tildes ni mayúsculas): nombre, empresa, cédula, proyecto, número y fecha."""
    partes = [cot.cliente, cot.empresa, cot.cedula, cot.proyecto, f"{cot.numero:03d}", str(cot.numero)]
    if cot.fecha:
        partes += [cot.fecha.isoformat(), fecha_corta(cot.fecha), cot.fecha.strftime("%d/%m/%Y")]
    return normalizar(" ".join(p for p in partes if p))


class CotizacionesServicio:
    """Cotizaciones de la empresa del contexto. Todo lo que lee y escribe queda dentro de esa empresa."""

    def __init__(
        self,
        db: Session,
        ctx: ContextoActual,
        catalogo: CatalogoServicio,
        configuracion: ConfiguracionServicio,
        archivos: ArchivosServicio,
        lecturas: VinculoLecturas,
    ) -> None:
        self.db = db
        self.empresa_id = ctx.empresa_id
        self.repo = CotizacionesRepositorio(db, ctx.empresa_id)
        self.catalogo = catalogo
        self.configuracion = configuracion
        self.archivos = archivos
        self.lecturas = lecturas

    # ------------------------------------------------------------ consultas
    def _obtener(self, cotizacion_id: int) -> Cotizacion:
        cot = self.repo.obtener(cotizacion_id)
        if cot is None:
            raise NoEncontrado(MSG_NO_EXISTE)
        return cot

    def obtener(self, cotizacion_id: int) -> CotizacionSalida:
        return CotizacionSalida.model_validate(self._obtener(cotizacion_id))

    def listar(self, q: str | None, *, limit: int, offset: int) -> Pagina[CotizacionResumen]:
        filas, total = self.repo.listar(terminos_busqueda(q), limit=limit, offset=offset)
        return Pagina[CotizacionResumen](
            items=[self._resumen(c) for c in filas], total=total, limit=limit, offset=offset
        )

    @staticmethod
    def _resumen(cot: Cotizacion) -> CotizacionResumen:
        salida = CotizacionSalida.model_validate(cot)
        return CotizacionResumen(
            id=cot.id,
            numero=cot.numero,
            numero_texto=salida.numero_texto,
            cliente=cot.cliente,
            empresa=cot.empresa,
            cedula=cot.cedula,
            proyecto=cot.proyecto,
            fecha=cot.fecha,
            total_mostrado=salida.total_mostrado,
            envios=cot.envios,
            actualizada=cot.actualizada,
        )

    # ------------------------------------------------------------ escritura
    def _aplicar(self, cot: Cotizacion, datos: CotizacionEntrada, ahora: datetime) -> None:
        cot.cliente = datos.cliente
        cot.empresa = datos.empresa
        cot.cedula = datos.cedula
        cot.proyecto = datos.proyecto
        cot.ciudad = datos.ciudad
        cot.fecha = datos.fecha
        cot.intro = datos.intro
        cot.condiciones = datos.condiciones
        cot.total_manual = datos.total_manual
        cot.mostrar_total = datos.mostrar_total
        cot.plantilla_pdf = datos.plantilla_pdf
        cot.dias_validez = datos.dias_validez
        cot.textos = dict(datos.textos)
        # El origen se fija una vez; la lectura debe ser de esta empresa (si no, 404 y no se guarda nada).
        if datos.lectura_id is not None and cot.lectura_id is None:
            self.lecturas.validar(datos.lectura_id)
            cot.lectura_id = datos.lectura_id
        cot.items = [
            CotizacionItem(
                empresa_id=self.empresa_id,
                orden=i,
                detalle=it.detalle,
                cantidad=it.cantidad,
                valor_unitario=it.valor_unitario,
            )
            for i, it in enumerate(datos.items)
        ]
        cot.totales_extra = [
            CotizacionTotal(
                empresa_id=self.empresa_id,
                orden=i,
                etiqueta=t.etiqueta,
                valor=t.valor,
                antes_del_total=t.antes_del_total,
            )
            for i, t in enumerate(datos.totales_extra)
        ]
        cot.actualizada = ahora
        cot.busqueda = texto_busqueda(cot)

    def _aprender(self, datos: CotizacionEntrada, claves_previas: set[str], ahora: datetime) -> None:
        # Solo el detalle (el catálogo le quita las medidas) y el valor unitario.
        usos = [
            UsoProducto(texto=i.detalle, valor=i.valor_unitario) for i in datos.items if i.detalle.strip()
        ]
        self.catalogo.registrar_usos(usos, claves_previas=claves_previas, cuando=ahora)

    def _vincular_lectura(self, cot: Cotizacion) -> None:
        if cot.lectura_id is not None:
            self.db.flush()  # para tener cot.id
            self.lecturas.vincular(cot.lectura_id, cot.id)

    def crear(self, datos: CotizacionEntrada) -> CotizacionSalida:
        ahora = ahora_utc()
        cot = Cotizacion(numero=siguiente_valor(self.db, self.empresa_id, SECUENCIA), creada=ahora, envios=0)
        self._aplicar(cot, datos, ahora)
        self.repo.agregar(cot)
        self._vincular_lectura(cot)
        self._aprender(datos, set(), ahora)
        self.db.commit()
        return CotizacionSalida.model_validate(cot)

    def actualizar(self, cotizacion_id: int, datos: CotizacionActualizacion) -> CotizacionSalida:
        cot = self._obtener(cotizacion_id)
        if cot.version != datos.version:
            raise Conflicto(MSG_CONFLICTO, codigo="version_desactualizada")
        ahora = ahora_utc()
        claves_previas = {c for c in (clave_de(i.detalle) for i in cot.items) if c}
        self._aplicar(cot, datos, ahora)
        try:
            self._vincular_lectura(cot)
            self._aprender(datos, claves_previas, ahora)
            self.db.commit()
        except StaleDataError as exc:
            self.db.rollback()
            raise Conflicto(MSG_CONFLICTO, codigo="version_desactualizada") from exc
        return CotizacionSalida.model_validate(cot)

    def eliminar(self, cotizacion_id: int) -> None:
        """Borrado lógico: la cotización y sus versiones se conservan (y salen en el respaldo JSON)."""
        cot = self._obtener(cotizacion_id)
        ahora = ahora_utc()
        cot.eliminada_en = ahora
        cot.actualizada = ahora
        self.db.commit()

    # ------------------------------------------------------------ versiones enviadas
    def crear_version(self, cotizacion_id: int) -> VersionDetalle:
        ahora = ahora_utc()
        numero = self.repo.registrar_envio(cotizacion_id, ahora)
        if numero is None:
            raise NoEncontrado(MSG_NO_EXISTE)
        cot = self.repo.recargar(cotizacion_id)
        if cot is None:  # pragma: no cover - acabamos de actualizarla en la misma transacción
            raise NoEncontrado(MSG_NO_EXISTE)
        salida = CotizacionSalida.model_validate(cot)
        cfg = self.configuracion.obtener()
        logo = self.archivos.vigente("logo")
        firma = self.archivos.vigente("firma") if cfg.firma else None
        documento = resolver_documento(
            salida,
            cfg,
            numero_version=numero,
            generada_en=ahora,
            hoy=hoy_colombia(),
            logo=referencia_archivo(logo),
            firma=referencia_archivo(firma),
        )
        version = CotizacionVersion(
            cotizacion_id=cot.id,
            numero=numero,
            plantilla=documento["plantilla"],
            total=salida.total_mostrado,
            snapshot={"documento": documento, "cotizacion": salida.model_dump(mode="json")},
            creada_en=ahora,
        )
        self.repo.agregar_version(version)
        self.db.commit()
        return VersionDetalle.model_validate(version)

    def listar_versiones(self, cotizacion_id: int) -> list[VersionResumen]:
        self._obtener(cotizacion_id)
        return [VersionResumen.model_validate(v) for v in self.repo.versiones(cotizacion_id)]

    def obtener_version(self, cotizacion_id: int, version_id: int) -> VersionDetalle:
        self._obtener(cotizacion_id)
        version = self.repo.version(cotizacion_id, version_id)
        if version is None:
            raise NoEncontrado("La versión no existe.")
        return VersionDetalle.model_validate(version)

    # ------------------------------------------------------------ respaldo
    def exportar(self) -> list[dict[str, object]]:
        """Todas las cotizaciones (también las eliminadas, marcadas) con sus versiones completas."""
        versiones: dict[int, list[dict[str, object]]] = {}
        for v in self.repo.todas_las_versiones():
            versiones.setdefault(v.cotizacion_id, []).append(
                VersionDetalle.model_validate(v).model_dump(mode="json")
            )
        salida: list[dict[str, object]] = []
        for cot in self.repo.todas(incluir_eliminadas=True):
            datos = CotizacionSalida.model_validate(cot).model_dump(mode="json")
            datos["eliminada_en"] = cot.eliminada_en.isoformat() if cot.eliminada_en else None
            datos["versiones"] = versiones.get(cot.id, [])
            salida.append(datos)
        return salida

    def vigentes(self) -> list[CotizacionSalida]:
        return [CotizacionSalida.model_validate(c) for c in self.repo.todas(incluir_eliminadas=False)]
