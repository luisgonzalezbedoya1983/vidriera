"""Quita las medidas de un detalle antes de que entre al catálogo (función pura).

Desde la 0.5.0 las medidas se escriben dentro del detalle del ítem, y el catálogo NUNCA debe guardarlas.
Se quitan dimensiones ("2.90x3.40=1", "267x 48.6 alto 139", "220x 73"), áreas ("78.68 m²"), longitudes
("2.50 mts"), conteos ("18 unidades", "Total 6 cuerpos fijos", "Cantidad: 2 ventanas") y las líneas que
quedan vacías. Se conserva lo que describe el producto: "ref 744", "3+3", "½ x ½", "1/2 x 1/2", "4 mm",
"cal. 4 mm", "4 cuerpos", "tubular 3x1".

Si no hay nada que quitar, devuelve el texto tal cual (sin espacios a los lados). `public/js/medidas.js` tiene
la misma regla para el navegador; las dos se prueban con los mismos casos (tests/datos/medidas.json).
"""

from __future__ import annotations

import re

_NUM = r"(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+)"
_UNIDAD = r"(?:cms?|mts?|mtrs?|metros?|mm|m)(?![0-9a-záéíóúñ²])"
_LADO = r"(?:de\s+)?(?:alto|ancho|largo|fondo|altura)(?![a-záéíóúñ])"
# "139 alto", pero en "48.6 alto 139" el "alto" es del número que sigue.
_MEDIDA = rf"{_NUM}(?:\s*{_UNIDAD})?(?:\s*{_LADO}(?!\s*:?\s*[0-9.]))?"
# "de 267x 48.6 alto 139 x", "359x 74.5 x 139 alto", "2.90x3.40=1", "1,20 mts x 0,80 mts"
_DIMENSIONES = re.compile(
    rf"(?:\b(?:medidas?\s*:?\s*)?(?:de\s+)?)?(?<![0-9.,/+½¼¾])(?P<primera>{_MEDIDA})"
    rf"(?P<resto>(?:\s*[x×*]\s*(?:{_LADO}\s*)?{_MEDIDA})+(?:\s*{_LADO}\s*:?\s*{_MEDIDA})*)"
    r"(?![0-9/½¼¾])(?:\s*[x×](?=en\b|\s|$))?(?:\s*=\s*[0-9]+)?",
    re.IGNORECASE,
)
_LADO_SUELTO = re.compile(
    rf"(?<![a-záéíóúñ])(?:{_LADO}\s*(?:de|:|=)?\s*{_NUM}(?:\s*{_UNIDAD})?"
    rf"|(?<![0-9.,/+])(?:de\s+)?{_NUM}\s*(?:{_UNIDAD}\s*)?{_LADO})",
    re.IGNORECASE,
)
_AREA = re.compile(
    rf"(?<![0-9.,/+])(?:(?:total|son)\s*:?\s*(?:de\s+)?)?{_NUM}\s*(?:m²|mts?²|m2|mts?2|metros?\s+cuadrados?)(?![0-9a-z])",
    re.IGNORECASE,
)
_LONGITUD = re.compile(
    rf"(?<![0-9.,/+])(?:de\s+)?{_NUM}\s*(?:cms?|mts?|mtrs?|metros?|m)(?![0-9a-záéíóúñ²/])", re.IGNORECASE
)
_TOTAL = re.compile(rf"\b(?:total|cant(?:idad)?\s*:)\s*:?\s*{_NUM}\b[^\n,.;]*", re.IGNORECASE)
_CONTEO = re.compile(
    r"(?<![0-9.,/+])[0-9]+\s*(?:unidades|unidad|unds?|uds?|piezas?|pzas?|pzs?|juegos?|jgos?)\b\.?",
    re.IGNORECASE,
)
# Lo que precede a una medida que SÍ describe el producto: la referencia o el tamaño comercial de un perfil.
_REFERENCIA = re.compile(r"\bref(?:erencia)?\.?\s*$", re.IGNORECASE)
_PERFIL = re.compile(r"\b(?:tubular|tubo|perfil|[aá]ngulo|platina|canal)(?:\s+de)?\s*$", re.IGNORECASE)
# Línea que, sin las medidas, solo dejó palabras de medida o números sueltos.
_RELLENO = re.compile(
    r"^(?:[\s0-9.,;:()=*+×x/²-]|\b(?:total(?:es)?|medidas?|cant(?:idad)?|ancho|alto|largo|fondo|altura|cms?|mts?|mm?|"
    r"unidad(?:es)?|unds?|c/u|cada|una?|de|y|son)\b)*$",
    re.IGNORECASE,
)


def _quitar_dimension(m: re.Match[str]) -> str:
    antes = m.string[: m.start("primera")]
    if _PERFIL.search(antes):
        return m.group(0)
    if _REFERENCIA.search(antes):  # "ref 8025 x 2.00 x 1.00": la referencia se queda
        return m.string[m.start() : m.start("primera")] + m.group("primera")
    return " "


def _limpiar_linea(linea: str) -> str:
    nueva = linea
    for patron, cambio in (
        (_DIMENSIONES, _quitar_dimension),
        (_AREA, " "),
        (_TOTAL, " "),
        (_LADO_SUELTO, " "),
        (_LONGITUD, " "),
        (_CONTEO, " "),
    ):
        nueva = patron.sub(cambio, nueva)
    if _RELLENO.match(nueva):
        return ""
    if nueva == linea:
        return linea.rstrip()
    nueva = re.sub(r"\(\s*\)|(?<=\s)[=x×*](?=\s|$)", " ", nueva)
    nueva = re.sub(r"\s+([,.;:])", r"\1", nueva)
    nueva = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", nueva)
    nueva = re.sub(r"[ \t]+", " ", nueva).strip()
    nueva = re.sub(r"^[\s,;:.=x×-]+(?=\s)|[\s,;:=-]+$", "", nueva)
    return re.sub(r"\s+(?:de|y|con|por)$", "", nueva, flags=re.IGNORECASE).strip()


def sin_medidas(texto: str) -> str:
    lineas = [_limpiar_linea(linea) for linea in texto.strip().split("\n")]
    return "\n".join(linea for linea in lineas if linea.strip()).strip()
