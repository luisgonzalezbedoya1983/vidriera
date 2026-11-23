"""Lectura de cotizaciones desde fotos o PDF: validación, límite mensual, proceso en segundo plano y paso
de los ítems leídos al catálogo."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.db import BaseDatos
from app.core.errores import Conflicto, ErrorDominio, NoEncontrado
from app.modules.auth.contexto import ContextoActual
from app.modules.catalogo.service import CatalogoServicio
from app.modules.empresas.service import EmpresasServicio
from app.modules.lecturas.archivos import validar_archivo
from app.modules.lecturas.extractores import ErrorLectura, ExtractorCotizaciones, UsoApi
from app.modules.lecturas.models import ESTADO_ERROR, ESTADO_LISTA, ESTADO_PROCESANDO, Lectura
from app.modules.lecturas.reglas import completar
from app.modules.lecturas.repository import LecturasRepositorio
from app.modules.lecturas.schemas import (
    AgregarAlCatalogo,
    ConfigLecturas,
    ExistenteCatalogo,
    ItemConCatalogo,
    LecturaExtraida,
    LecturaSalida,
    ResultadoCatalogo,
    ResultadoLectura,
)
from app.shared.fechas import ZONA_COLOMBIA, ahora_utc

log = logging.getLogger(__name__)
MSG_NO_CONFIGURADA = "La lectura de fotos no está configurada."
INTERRUMPIDA_TRAS = timedelta(minutes=10)


class LecturaNoConfigurada(ErrorDominio):
    estado = 503
    codigo = "lectura_no_configurada"


class LimiteLecturas(ErrorDominio):
    estado = 429
    codigo = "limite_lecturas"


def inicio_mes_colombia(ahora: datetime) -> datetime:
    local = ahora.astimezone(ZONA_COLOMBIA)
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


class LecturasServicio:
    def __init__(
        self,
        db: Session,
        ctx: ContextoActual,
        settings: Settings,
        extractor: ExtractorCotizaciones | None,
    ) -> None:
        self.db = db
        self.ctx = ctx
        self.settings = settings
        self.extractor = extractor
        self.repo = LecturasRepositorio(db, ctx.empresa_id)
        self.catalogo = CatalogoServicio(db, ctx.empresa_id)
        self.empresas = EmpresasServicio(db)

    # ------------------------------------------------------------ límite mensual
    def limite(self) -> int:
        propio = self.empresas.limite_lecturas(self.ctx.empresa_id)
        return self.settings.lectura_limite_mensual_defecto if propio is None else propio

    def usadas_mes(self) -> int:
        return self.repo.contar_desde(inicio_mes_colombia(ahora_utc()))

    def configuracion(self) -> ConfigLecturas:
        limite, usadas = self.limite(), self.usadas_mes()
        return ConfigLecturas(
            habilitada=self.extractor is not None,
            motivo=None if self.extractor is not None else MSG_NO_CONFIGURADA,
            max_lado=self.settings.lectura_max_lado,
            max_bytes=self.settings.lectura_max_bytes,
            limite_mensual=limite,
            usadas_mes=usadas,
            restantes=max(0, limite - usadas),
        )

    # ------------------------------------------------------------ iniciar (la extracción va en segundo plano)
    def iniciar(self, archivo: bytes) -> tuple[Lectura, str, int]:
        """Valida, revisa el límite y crea la lectura `procesando`. Devuelve (lectura, mime, restantes)."""
        if self.extractor is None:
            raise LecturaNoConfigurada(MSG_NO_CONFIGURADA)
        mime = validar_archivo(
            archivo,
            maximo_bytes=self.settings.lectura_max_bytes,
            maximo_paginas=self.settings.lectura_max_paginas_pdf,
        )
        limite, usadas = self.limite(), self.usadas_mes()
        if usadas >= limite:
            raise LimiteLecturas(
                f"Ya usó las {limite} lecturas de este mes. El próximo mes se renueva el cupo "
                "(o pida al administrador de la plataforma que lo amplíe)."
            )
        lectura = Lectura(
            usuario_id=self.ctx.usuario_id,
            estado=ESTADO_PROCESANDO,
            tipo_archivo=mime,
            tamano_bytes=len(archivo),
            modelo=self.extractor.modelo,
            creada_en=ahora_utc(),
        )
        self.repo.agregar(lectura)
        self.db.commit()
        return lectura, mime, max(0, limite - usadas - 1)

    # ------------------------------------------------------------ consultar
    def _obtener(self, lectura_id: int) -> Lectura:
        lectura = self.repo.obtener(lectura_id)
        if lectura is None:
            raise NoEncontrado("La lectura no existe.")
        if lectura.estado == ESTADO_PROCESANDO and ahora_utc() - lectura.creada_en > INTERRUMPIDA_TRAS:
            lectura.estado = ESTADO_ERROR
            lectura.error = "La lectura se interrumpió. Intente de nuevo."
            lectura.error_codigo = "lectura_interrumpida"
            lectura.terminada_en = ahora_utc()
            self.db.commit()
        return lectura

    def obtener(self, lectura_id: int) -> LecturaSalida:
        lectura = self._obtener(lectura_id)
        resultado = None
        if lectura.estado == ESTADO_LISTA and lectura.resultado is not None:
            resultado = self._con_catalogo(LecturaExtraida.model_validate(lectura.resultado))
        return LecturaSalida(
            id=lectura.id,
            estado=lectura.estado,
            resultado=resultado,
            error=lectura.error,
            error_codigo=lectura.error_codigo,
            modelo=lectura.modelo,
            tokens_entrada=lectura.tokens_entrada,
            tokens_salida=lectura.tokens_salida,
            cotizacion_id=lectura.cotizacion_id,
            creada_en=lectura.creada_en,
            terminada_en=lectura.terminada_en,
        )

    def _con_catalogo(self, datos: LecturaExtraida) -> ResultadoLectura:
        """Marca cada ítem leído que ya existe en el catálogo (para preguntar antes de cambiar su precio)."""
        existentes = self.catalogo.existentes([i.detalle for i in datos.items])
        items = []
        for item in datos.items:
            p = existentes.get(item.detalle)
            items.append(
                ItemConCatalogo(
                    **item.model_dump(),
                    catalogo=ExistenteCatalogo.model_validate(p) if p is not None else None,
                )
            )
        return ResultadoLectura(**datos.model_dump(exclude={"items"}), items=items)

    # ------------------------------------------------------------ al catálogo
    def agregar_al_catalogo(self, lectura_id: int, datos: AgregarAlCatalogo) -> list[ResultadoCatalogo]:
        lectura = self._obtener(lectura_id)
        if lectura.estado != ESTADO_LISTA:
            raise Conflicto("La lectura todavía no está lista.")
        return self.catalogo.agregar_desde_lectura(datos.items, lectura_id=lectura.id)


def procesar_lectura(
    bd: BaseDatos,
    *,
    empresa_id: int,
    lectura_id: int,
    archivo: bytes,
    mime: str,
    extractor: ExtractorCotizaciones,
) -> None:
    """Corre en segundo plano con su propia sesión de BD. El archivo vive solo en memoria y se descarta."""
    resultado = None
    error: ErrorLectura | None = None
    uso: UsoApi | None = None
    try:
        extraccion = extractor.extraer(archivo, mime)
        # Reglas de la aplicación (unitario × cantidad) sobre lo que leyó el modelo.
        resultado, uso = completar(extraccion.datos).model_dump(mode="json"), extraccion.uso
    except ErrorLectura as exc:
        error, uso = exc, exc.uso
    except Exception:  # pragma: no cover - defensa: que la lectura no quede "procesando" para siempre
        log.exception("Error inesperado en la lectura %s", lectura_id)
        error, uso = (
            ErrorLectura("No se pudo leer el archivo. Intente de nuevo.", codigo="lectura_error"),
            None,
        )
    finally:
        del archivo  # no se guarda en ningún lado
    with bd.sesion(escritura=True) as db:
        lectura = LecturasRepositorio(db, empresa_id).obtener(lectura_id)
        if lectura is None:  # pragma: no cover
            return
        lectura.terminada_en = ahora_utc()
        if uso is not None:
            lectura.modelo = uso.modelo
            lectura.tokens_entrada = uso.tokens_entrada
            lectura.tokens_salida = uso.tokens_salida
            lectura.request_id = uso.request_id
        if error is None:
            lectura.estado = ESTADO_LISTA
            lectura.resultado = resultado
        else:
            lectura.estado = ESTADO_ERROR
            lectura.error = error.mensaje
            lectura.error_codigo = error.codigo
        db.commit()
    log.info("Lectura %s terminada: %s", lectura_id, "lista" if error is None else error.codigo)
