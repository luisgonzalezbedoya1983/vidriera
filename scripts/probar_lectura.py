"""Hace UNA lectura real con Claude (gasta tokens de la cuenta). Requiere ANTHROPIC_API_KEY.

Uso:  .venv/bin/python scripts/probar_lectura.py <foto.jpg | cotizacion.pdf> [--modelo claude-haiku-5-5]
          [--json lectura.json]     # guarda el resultado; luego: make borrador json=lectura.json

No guarda nada en la base de datos: imprime el resultado, los tokens usados, el costo estimado y el
request_id. La foto se reduce igual que en el navegador (lado largo máximo LECTURA_MAX_LADO, JPEG 0,85)
si Pillow está instalado (dependencia de desarrollo).
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.lecturas.archivos import TIPO_PDF, validar_archivo
from app.modules.lecturas.extractores import ErrorLectura, ExtractorClaude
from app.modules.lecturas.reglas import completar

PRECIOS_POR_MILLON = {  # USD (entrada, salida)
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}


def reducir(datos: bytes, mime: str, max_lado: int) -> tuple[bytes, str]:
    if mime == TIPO_PDF:
        return datos, mime
    try:
        from PIL import Image
    except ImportError:
        return datos, mime
    imagen = Image.open(io.BytesIO(datos)).convert("RGB")
    imagen.thumbnail((max_lado, max_lado))
    salida = io.BytesIO()
    imagen.save(salida, format="JPEG", quality=85)
    return salida.getvalue(), "image/jpeg"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archivo", type=Path)
    p.add_argument("--modelo", default=os.environ.get("LECTURA_MODELO", "claude-haiku-5-5"))
    p.add_argument("--effort", default=os.environ.get("LECTURA_EFFORT", "low"))
    p.add_argument("--max-lado", type=int, default=int(os.environ.get("LECTURA_MAX_LADO", "1568")))
    p.add_argument("--json", type=Path, default=None, help="guarda la lectura en este archivo")
    args = p.parse_args()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Falta ANTHROPIC_API_KEY.", file=sys.stderr)
        return 2
    datos = args.archivo.read_bytes()
    mime = validar_archivo(datos, maximo_bytes=8 * 1024 * 1024, maximo_paginas=10)
    datos, mime = reducir(datos, mime, args.max_lado)
    cliente = anthropic.Anthropic(timeout=120.0, max_retries=2)
    extractor = ExtractorClaude(cliente, modelo=args.modelo, effort=args.effort, max_tokens=16_000)
    try:
        resultado = extractor.extraer(datos, mime)
    except ErrorLectura as exc:
        print(f"Error: {exc.mensaje} ({exc.codigo}) uso={exc.uso}", file=sys.stderr)
        return 1
    # Igual que el servidor: aplica las reglas de la aplicación (unitario × cantidad).
    texto = json.dumps(completar(resultado.datos).model_dump(mode="json"), ensure_ascii=False, indent=2)
    print(texto)
    if args.json:
        args.json.write_text(texto, encoding="utf-8")
    uso = resultado.uso
    entrada, salida = PRECIOS_POR_MILLON.get(uso.modelo, (0.0, 0.0))
    costo = (uso.tokens_entrada or 0) * entrada / 1e6 + (uso.tokens_salida or 0) * salida / 1e6
    print(
        f"\nmodelo={uso.modelo} tokens_entrada={uso.tokens_entrada} tokens_salida={uso.tokens_salida} "
        f"costo≈US${costo:.5f} request_id={uso.request_id}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
