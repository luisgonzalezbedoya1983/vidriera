"""Contraseña única del negocio y cookie de sesión firmada."""

from __future__ import annotations

import hashlib
import hmac

from itsdangerous import BadSignature, URLSafeTimedSerializer

NOMBRE_COOKIE = "sesion"


def password_correcta(dada: str, esperada: str) -> bool:
    """Compara en tiempo constante (también cuando las longitudes difieren)."""
    a = hashlib.sha256(dada.encode("utf-8")).digest()
    b = hashlib.sha256(esperada.encode("utf-8")).digest()
    return hmac.compare_digest(a, b)


class GestorSesiones:
    """Emite y valida tokens de sesión.

    El token lleva una huella de la contraseña actual: al cambiar `APP_PASSWORD`
    todas las sesiones abiertas dejan de ser válidas.
    """

    def __init__(self, secreto: str, password: str, max_age_segundos: int) -> None:
        self._max_age = max_age_segundos
        self._serializador = URLSafeTimedSerializer(secreto, salt="aluvidrios.sesion.v1")
        self._huella = hmac.new(secreto.encode(), b"pw:" + password.encode(), hashlib.sha256).hexdigest()[:24]

    @property
    def max_age(self) -> int:
        return self._max_age

    def crear(self) -> str:
        return self._serializador.dumps({"v": 1, "h": self._huella})

    def es_valida(self, token: str | None) -> bool:
        if not token or len(token) > 512:
            return False
        try:
            datos = self._serializador.loads(token, max_age=self._max_age)
        except BadSignature:  # incluye SignatureExpired
            return False
        return isinstance(datos, dict) and hmac.compare_digest(str(datos.get("h", "")), self._huella)
