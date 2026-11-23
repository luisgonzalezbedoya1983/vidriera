"""Validación local del archivo (antes de llamar a la API): tipo por la firma de bytes y tamaño."""

from __future__ import annotations

import re

from app.core.errores import DatosInvalidos

TIPOS_IMAGEN = ("image/jpeg", "image/png", "image/webp")
TIPO_PDF = "application/pdf"
_PAGINA = re.compile(rb"/Type\s*/Page(?![s\w])")


def detectar_tipo(datos: bytes) -> str | None:
    if datos.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if datos.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(datos) >= 12 and datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    if datos.lstrip()[:5] == b"%PDF-":
        return TIPO_PDF
    return None


def contar_paginas_pdf(datos: bytes) -> int:
    """Cuenta aproximada (objetos /Type /Page visibles). Si el PDF comprime sus objetos puede dar 0:
    en ese caso no se rechaza (el límite de 8 MB acota el costo igual)."""
    return len(_PAGINA.findall(datos))


def validar_archivo(datos: bytes, *, maximo_bytes: int, maximo_paginas: int) -> str:
    """Devuelve el tipo MIME real o lanza DatosInvalidos. Estas fallas no cuentan para el límite mensual."""
    if not datos:
        raise DatosInvalidos("El archivo está vacío.")
    if len(datos) > maximo_bytes:
        raise DatosInvalidos(f"El archivo supera {maximo_bytes // (1024 * 1024)} MB.")
    tipo = detectar_tipo(datos)
    if tipo is None:
        raise DatosInvalidos("Formato no permitido: use una foto (JPEG, PNG o WEBP) o un PDF.")
    if tipo == TIPO_PDF and contar_paginas_pdf(datos) > maximo_paginas:
        raise DatosInvalidos(f"El PDF tiene más de {maximo_paginas} páginas.")
    return tipo
