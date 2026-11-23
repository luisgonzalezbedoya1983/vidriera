"""Contraseñas con Argon2id (argon2-cffi)."""

from __future__ import annotations

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# Sin caracteres que se confunden al dictarlos o leerlos (0/O, 1/l/I).
_ALFABETO = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class Contrasenas:
    def __init__(self, tiempo: int, memoria_kib: int, paralelismo: int) -> None:
        self._hasher = PasswordHasher(time_cost=tiempo, memory_cost=memoria_kib, parallelism=paralelismo)
        # Hash de un usuario inexistente: se verifica igual para que el tiempo no revele si el usuario existe.
        self._ficticio = self._hasher.hash(secrets.token_urlsafe(24))

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verificar(self, hash_guardado: str | None, password: str) -> bool:
        try:
            return (
                self._hasher.verify(hash_guardado or self._ficticio, password) and hash_guardado is not None
            )
        except VerificationError, InvalidHashError:
            return False

    def necesita_rehash(self, hash_guardado: str) -> bool:
        return self._hasher.check_needs_rehash(hash_guardado)


def password_temporal() -> str:
    """Contraseña temporal fuerte y fácil de dictar: xxxx-xxxx-xxxx-xxxx (≈ 93 bits)."""
    return "-".join("".join(secrets.choice(_ALFABETO) for _ in range(4)) for _ in range(4))
