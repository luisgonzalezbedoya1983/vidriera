"""Consecutivos atómicos (tabla `secuencias`), portables a PostgreSQL.

`UPDATE ... SET valor = valor + 1 ... RETURNING valor` es atómico en ambos motores. En SQLite,
además, las transacciones de escritura empiezan con BEGIN IMMEDIATE (ver core/db.py).
"""

from __future__ import annotations

from sqlalchemy import BigInteger, String, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.shared.modelos import Base


class Secuencia(Base):
    __tablename__ = "secuencias"

    nombre: Mapped[str] = mapped_column(String(50), primary_key=True)
    valor: Mapped[int] = mapped_column(BigInteger, default=0)


def siguiente_valor(db: Session, nombre: str) -> int:
    sentencia = (
        update(Secuencia)
        .where(Secuencia.nombre == nombre)
        .values(valor=Secuencia.valor + 1)
        .returning(Secuencia.valor)
        .execution_options(synchronize_session=False)
    )
    valor = db.execute(sentencia).scalar_one_or_none()
    if valor is not None:
        return int(valor)
    try:
        with db.begin_nested():
            db.add(Secuencia(nombre=nombre, valor=1))
        return 1
    except IntegrityError:  # otra transacción la creó al mismo tiempo
        return int(db.execute(sentencia).scalar_one())
