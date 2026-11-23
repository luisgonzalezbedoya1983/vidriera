"""Multiempresa: empresas, usuarios y archivos (logo/firma); `empresa_id` en todas las tablas de dominio.

- Crea la empresa 1 "Aluvidrios del Eje" (slug `aluvidrios`) y le asigna TODOS los datos existentes.
- Las restricciones únicas pasan a ser por empresa: (empresa_id, numero) y (empresa_id, clave).
- Configuración y secuencias pasan a tener clave primaria (empresa_id, ...).
- Mueve los datos del negocio (nombre, NIT, …) del JSON de configuración a la tabla `empresas`.
- Carga el logo y la firma actuales (app/modules/empresas/semillas/) como archivos de la empresa 1.
- NO crea usuarios: se crean con la CLI (`python -m app.cli crear-usuario ...`) después del despliegue.

En modo `--sql` (solo generar SQL) se omiten los pasos que necesitan leer datos (mover la configuración
y cargar las imágenes). El downgrade funciona mientras exista una sola empresa (ver docs/ARQUITECTURA.md).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-24
"""

from __future__ import annotations

import hashlib
import json
import struct
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
FECHA_HORA = sa.DateTime(timezone=True)
SEMILLAS = Path(__file__).resolve().parents[2] / "app" / "modules" / "empresas" / "semillas"
EMPRESA_1 = 1

# Configuración propia de Aluvidrios del Eje (la que tenía la app antes de ser multiempresa).
# Solo se usa si la base no tenía la configuración guardada.
CONFIG_ALUVIDRIOS: dict[str, Any] = {
    "ciudad": "Pereira",
    "intro": "A Continuación, el detallado del servicio solicitado:",
    "condiciones": "*Cotización valida por 15 días hábiles.\n*Tiempo entrega 20 dias habiles\n"
    "*Modalidad 50% anticipo y 50% a la entrega del servicio.\n*incluido servicio de instalación.",
    "firma": True,
    "plantilla_pdf": "clasica",
    "dias_validez": 15,
    "textos": {
        "cargo": "REPRESENTANTE LEGAL",
        "nombre": "MAURICIO GONZALEZ",
        "tel": "TEL:",
        "telefono": "3207380648",
    },
    "plantillas_condiciones": [
        {
            "nombre": "Estándar 15 días",
            "texto": "*Cotización valida por 15 días hábiles.\n*Tiempo entrega 20 dias habiles\n"
            "*Modalidad 50% anticipo y 50% a la entrega del servicio.\n*incluido servicio de instalación.",
            "dias_validez": 15,
        },
        {
            "nombre": "Rápida 8 días",
            "texto": "*Cotización valida por 8 días hábiles.\n"
            "*Modalidad 50% anticipo y 50% a la entrega del servicio.\n*incluido servicio de instalación.",
            "dias_validez": 8,
        },
    ],
}

# tabla -> (restricción única vieja, columnas nuevas de la única por empresa, nombre nuevo)
UNICAS = {
    "cotizaciones": (
        "uq_cotizaciones_numero",
        ["numero"],
        ["empresa_id", "numero"],
        "uq_cotizaciones_empresa_numero",
    ),
    "catalogo_productos": (
        "uq_catalogo_productos_clave",
        ["clave"],
        ["empresa_id", "clave"],
        "uq_catalogo_productos_empresa_clave",
    ),
}
# tabla -> (índice, columnas viejas, columnas nuevas)
INDICES = {
    "cotizaciones": (
        "ix_cotizaciones_lista",
        ["eliminada_en", "actualizada"],
        ["empresa_id", "eliminada_en", "actualizada"],
    ),
    "catalogo_productos": (
        "ix_catalogo_productos_orden",
        ["ignorado", "oculto", "veces_usado"],
        ["empresa_id", "ignorado", "oculto", "veces_usado"],
    ),
}
HIJAS = ["cotizacion_items", "cotizacion_totales", "cotizacion_versiones"]
TABLAS = ["cotizaciones", *HIJAS, "catalogo_productos"]


def _ahora() -> datetime:
    ahora = datetime.now(UTC)
    return ahora.replace(tzinfo=None) if op.get_context().dialect.name == "sqlite" else ahora


def _dimensiones_png(datos: bytes) -> tuple[int, int]:
    ancho, alto = struct.unpack(">II", datos[16:24])
    return int(ancho), int(alto)


def _leer_json(valor: Any) -> dict[str, Any]:
    if isinstance(valor, str):
        valor = json.loads(valor)
    return dict(valor or {})


def upgrade() -> None:
    offline = context.is_offline_mode()
    dialecto = op.get_context().dialect.name

    # ---------------------------------------------------------------- tablas nuevas
    empresas = op.create_table(
        "empresas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(150), nullable=False),
        sa.Column("slug", sa.String(60), nullable=False),
        sa.Column("activa", sa.Boolean(), nullable=False),
        sa.Column("nit", sa.String(40), nullable=False),
        sa.Column("direccion", sa.String(160), nullable=False),
        sa.Column("telefono", sa.String(60), nullable=False),
        sa.Column("correo", sa.String(120), nullable=False),
        sa.Column("creada_en", FECHA_HORA, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_empresas"),
        sa.UniqueConstraint("slug", name="uq_empresas_slug"),
    )
    op.create_table(
        "usuarios",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("empresa_id", sa.Integer(), nullable=False),
        sa.Column("usuario", sa.String(60), nullable=False),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("rol", sa.String(20), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.Column("debe_cambiar_password", sa.Boolean(), nullable=False),
        sa.Column("sesion_version", sa.Integer(), nullable=False),
        sa.Column("ultimo_ingreso", FECHA_HORA, nullable=True),
        sa.Column("creado_en", FECHA_HORA, nullable=False),
        sa.CheckConstraint("rol IN ('superadmin', 'admin', 'vendedor')", name="ck_usuarios_rol_valido"),
        sa.ForeignKeyConstraint(
            ["empresa_id"], ["empresas.id"], name="fk_usuarios_empresa_id_empresas", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_usuarios"),
        sa.UniqueConstraint("usuario", name="uq_usuarios_usuario"),
    )
    op.create_index("ix_usuarios_empresa_id", "usuarios", ["empresa_id"])
    archivos = op.create_table(
        "empresa_archivos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("empresa_id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(10), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("mime", sa.String(30), nullable=False),
        sa.Column("ancho", sa.Integer(), nullable=False),
        sa.Column("alto", sa.Integer(), nullable=False),
        sa.Column("bytes", sa.LargeBinary(), nullable=False),
        sa.Column("vigente", sa.Boolean(), nullable=False),
        sa.Column("actualizado_en", FECHA_HORA, nullable=False),
        sa.ForeignKeyConstraint(
            ["empresa_id"],
            ["empresas.id"],
            name="fk_empresa_archivos_empresa_id_empresas",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_empresa_archivos"),
        sa.UniqueConstraint("empresa_id", "tipo", "sha256", name="uq_empresa_archivos_contenido"),
    )
    op.create_index("ix_empresa_archivos_vigente", "empresa_archivos", ["empresa_id", "tipo", "vigente"])

    # ---------------------------------------------------------------- empresa 1 con los datos del negocio
    config_actual: dict[str, Any] | None = None
    if not offline:
        fila = (
            op.get_bind().execute(sa.text("SELECT valor FROM configuracion WHERE clave = 'negocio'")).first()
        )
        config_actual = _leer_json(fila[0]) if fila else None
    negocio = (config_actual or {}).pop("negocio", None) or {}
    op.bulk_insert(
        empresas,
        [
            {
                "id": EMPRESA_1,
                "nombre": str(negocio.get("nombre") or "Aluvidrios del Eje")[:150],
                "slug": "aluvidrios",
                "activa": True,
                "nit": str(negocio.get("nit") or "")[:40],
                "direccion": str(negocio.get("direccion") or "")[:160],
                "telefono": str(negocio.get("telefono") or "")[:60],
                "correo": str(negocio.get("correo") or "")[:120],
                "creada_en": _ahora(),
            }
        ],
    )
    if dialecto == "postgresql":  # el id se insertó a mano: la secuencia debe seguir desde ahí
        op.execute("SELECT setval(pg_get_serial_sequence('empresas', 'id'), (SELECT MAX(id) FROM empresas))")

    # ---------------------------------------------------------------- empresa_id en las tablas de dominio
    for tabla in TABLAS:
        with op.batch_alter_table(tabla) as b:
            b.add_column(sa.Column("empresa_id", sa.Integer(), nullable=True))
        op.execute(f"UPDATE {tabla} SET empresa_id = {EMPRESA_1}")  # noqa: S608 - nombres fijos
        if tabla in INDICES:
            op.drop_index(INDICES[tabla][0], table_name=tabla)
        with op.batch_alter_table(tabla) as b:
            b.alter_column("empresa_id", existing_type=sa.Integer(), nullable=False)
            b.create_foreign_key(
                f"fk_{tabla}_empresa_id_empresas", "empresas", ["empresa_id"], ["id"], ondelete="RESTRICT"
            )
            if tabla in UNICAS:
                vieja, _, nuevas, nueva = UNICAS[tabla]
                b.drop_constraint(vieja, type_="unique")
                b.create_unique_constraint(nueva, nuevas)
        if tabla in INDICES:
            nombre, _, columnas = INDICES[tabla]
            op.create_index(nombre, tabla, columnas)
        if tabla in HIJAS:
            op.create_index(f"ix_{tabla}_empresa_id", tabla, ["empresa_id"])

    # ---------------------------------------------------------------- configuración y secuencias por empresa
    _recrear_con_empresa(
        "configuracion", "clave", sa.String(50), [("valor", JSON), ("actualizada", FECHA_HORA)]
    )
    _recrear_con_empresa("secuencias", "nombre", sa.String(50), [("valor", sa.BigInteger())])

    if offline:
        return
    tabla_config = sa.table(
        "configuracion",
        sa.column("empresa_id", sa.Integer()),
        sa.column("clave", sa.String()),
        sa.column("valor", JSON),
        sa.column("actualizada", FECHA_HORA),
    )
    if config_actual is not None:
        op.execute(
            tabla_config.update()
            .where(tabla_config.c.empresa_id == EMPRESA_1, tabla_config.c.clave == "negocio")
            .values(valor=config_actual)
        )
    else:
        op.bulk_insert(
            tabla_config,
            [
                {
                    "empresa_id": EMPRESA_1,
                    "clave": "negocio",
                    "valor": CONFIG_ALUVIDRIOS,
                    "actualizada": _ahora(),
                }
            ],
        )

    filas: list[dict[str, Any]] = []
    for tipo in ("logo", "firma"):
        ruta = SEMILLAS / f"{tipo}.png"
        if not ruta.exists():
            continue
        datos = ruta.read_bytes()
        ancho, alto = _dimensiones_png(datos)
        filas.append(
            {
                "empresa_id": EMPRESA_1,
                "tipo": tipo,
                "sha256": hashlib.sha256(datos).hexdigest(),
                "mime": "image/png",
                "ancho": ancho,
                "alto": alto,
                "bytes": datos,
                "vigente": True,
                "actualizado_en": _ahora(),
            }
        )
    if filas:
        op.bulk_insert(archivos, filas)
    _referenciar_imagenes_en_versiones({str(f["tipo"]): f for f in filas})


def _referenciar_imagenes_en_versiones(semillas: dict[str, dict[str, Any]]) -> None:
    """Las versiones enviadas antes de 0003 usaban siempre el logo y la firma fijos de la app (los mismos
    bytes que ahora son las semillas de la empresa 1). Se les agrega la referencia (sha256) a esos archivos
    para que al volver a descargarlas salga exactamente el mismo PDF. Nada más cambia en el documento."""

    def ref(tipo: str) -> dict[str, Any] | None:
        f = semillas.get(tipo)
        return {k: f[k] for k in ("sha256", "mime", "ancho", "alto")} if f else None

    versiones = sa.table("cotizacion_versiones", sa.column("id", sa.Integer()), sa.column("snapshot", JSON))
    bind = op.get_bind()
    for vid, snapshot in bind.execute(sa.select(versiones.c.id, versiones.c.snapshot)).all():
        datos = _leer_json(snapshot)
        doc = datos.get("documento")
        if not isinstance(doc, dict) or "logo" in doc:
            continue
        doc["logo"] = ref("logo")
        doc["firma"] = ref("firma") if doc.get("firma") else None
        doc["esquema"] = 2
        bind.execute(versiones.update().where(versiones.c.id == vid).values(snapshot=datos))


def _recrear_con_empresa(
    tabla: str, clave: str, tipo_clave: sa.types.TypeEngine[Any], resto: list[tuple[str, Any]]
) -> None:
    """Cambia la clave primaria a (empresa_id, clave) copiando por una tabla temporal (portable)."""
    columnas = [clave, *[n for n, _ in resto]]
    lista = ", ".join(columnas)
    temporal = f"{tabla}_tmp_0003"
    op.create_table(temporal, sa.Column(clave, tipo_clave), *[sa.Column(n, t) for n, t in resto])
    op.execute(f"INSERT INTO {temporal} ({lista}) SELECT {lista} FROM {tabla}")  # noqa: S608
    op.drop_table(tabla)
    op.create_table(
        tabla,
        sa.Column("empresa_id", sa.Integer(), nullable=False),
        sa.Column(clave, tipo_clave, nullable=False),
        *[sa.Column(n, t, nullable=False) for n, t in resto],
        sa.ForeignKeyConstraint(
            ["empresa_id"], ["empresas.id"], name=f"fk_{tabla}_empresa_id_empresas", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("empresa_id", clave, name=f"pk_{tabla}"),
    )
    op.execute(
        f"INSERT INTO {tabla} (empresa_id, {lista}) SELECT {EMPRESA_1}, {lista} FROM {temporal}"  # noqa: S608
    )
    op.drop_table(temporal)


def _quitar_empresa(
    tabla: str, clave: str, tipo_clave: sa.types.TypeEngine[Any], resto: list[tuple[str, Any]]
) -> None:
    columnas = [clave, *[n for n, _ in resto]]
    lista = ", ".join(columnas)
    temporal = f"{tabla}_tmp_0003"
    op.create_table(temporal, sa.Column(clave, tipo_clave), *[sa.Column(n, t) for n, t in resto])
    op.execute(f"INSERT INTO {temporal} ({lista}) SELECT {lista} FROM {tabla} WHERE empresa_id = {EMPRESA_1}")  # noqa: S608
    op.drop_table(tabla)
    op.create_table(
        tabla,
        sa.Column(clave, tipo_clave, nullable=False),
        *[sa.Column(n, t, nullable=False) for n, t in resto],
        sa.PrimaryKeyConstraint(clave, name=f"pk_{tabla}"),
    )
    op.execute(f"INSERT INTO {tabla} ({lista}) SELECT {lista} FROM {temporal}")  # noqa: S608
    op.drop_table(temporal)


def downgrade() -> None:
    """Vuelve a una sola empresa. Solo es posible si la base tiene UNA empresa: con varias no hay forma de
    juntar sus cotizaciones (los números chocarían) sin perder datos."""
    if not context.is_offline_mode():
        bind = op.get_bind()
        n = bind.execute(sa.text("SELECT COUNT(*) FROM empresas")).scalar_one()
        if n > 1:
            raise RuntimeError(
                "No se puede volver a 0002 con más de una empresa: haga un respaldo y restáurelo."
            )
        empresa = bind.execute(
            sa.text("SELECT nombre, nit, direccion, telefono, correo FROM empresas WHERE id = 1")
        ).first()
        fila = bind.execute(
            sa.text("SELECT valor FROM configuracion WHERE empresa_id = 1 AND clave = 'negocio'")
        ).first()
        if empresa is not None and fila is not None:
            valor = _leer_json(fila[0])
            valor["negocio"] = dict(
                zip(("nombre", "nit", "direccion", "telefono", "correo"), empresa, strict=True)
            )
            tabla_config = sa.table(
                "configuracion",
                sa.column("empresa_id", sa.Integer()),
                sa.column("clave", sa.String()),
                sa.column("valor", JSON),
            )
            op.execute(
                tabla_config.update()
                .where(tabla_config.c.empresa_id == EMPRESA_1, tabla_config.c.clave == "negocio")
                .values(valor=valor)
            )

    _quitar_empresa("configuracion", "clave", sa.String(50), [("valor", JSON), ("actualizada", FECHA_HORA)])
    _quitar_empresa("secuencias", "nombre", sa.String(50), [("valor", sa.BigInteger())])

    for tabla in reversed(TABLAS):
        if tabla in HIJAS:
            op.drop_index(f"ix_{tabla}_empresa_id", table_name=tabla)
        if tabla in INDICES:
            op.drop_index(INDICES[tabla][0], table_name=tabla)
        with op.batch_alter_table(tabla) as b:
            if tabla in UNICAS:
                vieja, columnas, _, nueva = UNICAS[tabla]
                b.drop_constraint(nueva, type_="unique")
                b.create_unique_constraint(vieja, columnas)
            b.drop_constraint(f"fk_{tabla}_empresa_id_empresas", type_="foreignkey")
            b.drop_column("empresa_id")
        if tabla in INDICES:
            nombre, columnas, _ = INDICES[tabla]
            op.create_index(nombre, tabla, columnas)

    op.drop_index("ix_empresa_archivos_vigente", table_name="empresa_archivos")
    op.drop_table("empresa_archivos")
    op.drop_index("ix_usuarios_empresa_id", table_name="usuarios")
    op.drop_table("usuarios")
    op.drop_table("empresas")
