"""Límite de intentos en memoria (suficiente con una sola máquina)."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable


class LimitadorIntentos:
    def __init__(
        self, maximo: int, ventana_segundos: float, reloj: Callable[[], float] = time.monotonic
    ) -> None:
        self.maximo = maximo
        self.ventana = ventana_segundos
        self._reloj = reloj
        self._intentos: dict[str, deque[float]] = {}
        self._candado = threading.Lock()

    def registrar(self, clave: str) -> int:
        """Registra un intento. Devuelve 0 si se permite o los segundos que faltan para reintentar."""
        ahora = self._reloj()
        with self._candado:
            cola = self._intentos.setdefault(clave, deque())
            while cola and ahora - cola[0] >= self.ventana:
                cola.popleft()
            if len(cola) >= self.maximo:
                return max(1, math.ceil(self.ventana - (ahora - cola[0])))
            cola.append(ahora)
            if len(self._intentos) > 10_000:  # evita crecer sin límite
                self._purgar(ahora)
            return 0

    def _purgar(self, ahora: float) -> None:
        for clave in [k for k, c in self._intentos.items() if not c or ahora - c[-1] >= self.ventana]:
            del self._intentos[clave]

    def limpiar(self, clave: str) -> None:
        with self._candado:
            self._intentos.pop(clave, None)

    def reiniciar(self) -> None:
        with self._candado:
            self._intentos.clear()
