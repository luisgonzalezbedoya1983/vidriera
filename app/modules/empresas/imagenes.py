"""Validación de imágenes sin Pillow: tipo por la firma de bytes y dimensiones por la cabecera."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from app.core.errores import DatosInvalidos

FIRMA_PNG = b"\x89PNG\r\n\x1a\n"
MIN_LADO = 16
MAX_LADO = 6000


@dataclass(frozen=True)
class InfoImagen:
    mime: str
    ancho: int
    alto: int


def _png(datos: bytes) -> InfoImagen | None:
    if not datos.startswith(FIRMA_PNG) or len(datos) < 24 or datos[12:16] != b"IHDR":
        return None
    ancho, alto = struct.unpack(">II", datos[16:24])
    return InfoImagen("image/png", ancho, alto)


def _jpeg(datos: bytes) -> InfoImagen | None:
    if not datos.startswith(b"\xff\xd8\xff"):
        return None
    i = 2
    while i + 4 <= len(datos):
        if datos[i] != 0xFF:
            return None
        marcador = datos[i + 1]
        if marcador == 0xFF:  # relleno
            i += 1
            continue
        if marcador in (0xD8, 0x01) or 0xD0 <= marcador <= 0xD7:
            i += 2
            continue
        largo = struct.unpack(">H", datos[i + 2 : i + 4])[0]
        # SOF0..SOF15 excepto DHT (C4), JPG (C8) y DAC (CC)
        if 0xC0 <= marcador <= 0xCF and marcador not in (0xC4, 0xC8, 0xCC):
            if i + 9 > len(datos):
                return None
            alto, ancho = struct.unpack(">HH", datos[i + 5 : i + 9])
            return InfoImagen("image/jpeg", ancho, alto)
        if marcador == 0xDA:  # inicio de los datos sin haber encontrado SOF
            return None
        i += 2 + largo
    return None


def validar_imagen(datos: bytes, maximo_bytes: int) -> InfoImagen:
    if not datos:
        raise DatosInvalidos("El archivo está vacío.")
    if len(datos) > maximo_bytes:
        raise DatosInvalidos(f"La imagen supera {maximo_bytes // 1024} KB.")
    info = _png(datos) or _jpeg(datos)
    if info is None:
        raise DatosInvalidos("Formato no permitido: suba una imagen PNG o JPEG.")
    if not (MIN_LADO <= info.ancho <= MAX_LADO and MIN_LADO <= info.alto <= MAX_LADO):
        raise DatosInvalidos(f"Dimensiones no válidas ({info.ancho}x{info.alto}).")
    return info
