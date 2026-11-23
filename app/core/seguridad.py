"""Cookie de sesión firmada: lleva el id del usuario y su `sesion_version`.

Cambiar o restablecer la contraseña, o desactivar al usuario, sube `sesion_version` y deja
inválidas sus cookies anteriores. Desactivar la empresa también las invalida (se revisa en cada petición).
"""

from __future__ import annotations

from dataclasses import dataclass

from itsdangerous import BadSignature, URLSafeTimedSerializer

NOMBRE_COOKIE = "sesion"


@dataclass(frozen=True)
class DatosSesion:
    usuario_id: int
    sesion_version: int


class GestorSesiones:
    def __init__(self, secreto: str, max_age_segundos: int) -> None:
        self._max_age = max_age_segundos
        self._serializador = URLSafeTimedSerializer(secreto, salt="aluvidrios.sesion.v2")

    @property
    def max_age(self) -> int:
        return self._max_age

    def crear(self, usuario_id: int, sesion_version: int) -> str:
        return self._serializador.dumps({"u": usuario_id, "s": sesion_version})

    def leer(self, token: str | None) -> DatosSesion | None:
        if not token or len(token) > 512:
            return None
        try:
            datos = self._serializador.loads(token, max_age=self._max_age)
        except BadSignature:  # incluye SignatureExpired
            return None
        if not isinstance(datos, dict):
            return None
        u, s = datos.get("u"), datos.get("s")
        if not isinstance(u, int) or not isinstance(s, int) or isinstance(u, bool) or isinstance(s, bool):
            return None
        return DatosSesion(u, s)
