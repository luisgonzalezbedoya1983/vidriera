"""Genera los íconos de la PWA a partir de public/img/logo.png (requiere Pillow, dependencia de desarrollo).

Uso: .venv/bin/python scripts/generar_iconos.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parents[1]
IMG = RAIZ / "public" / "img"
FONDO = (255, 255, 255, 255)

# nombre, lado, fracción del ancho ocupada por el logo (maskable: dentro de la zona segura del 80 %)
ICONOS = [
    ("icono-192.png", 192, 0.92),
    ("icono-512.png", 512, 0.92),
    ("icono-maskable-512.png", 512, 0.70),
    ("apple-touch-icon.png", 180, 0.88),
]


def generar() -> None:
    logo = Image.open(IMG / "logo.png").convert("RGBA")
    for nombre, lado, fraccion in ICONOS:
        ancho = round(lado * fraccion)
        alto = round(ancho * logo.height / logo.width)
        escalado = logo.resize((ancho, alto), Image.Resampling.LANCZOS)
        lienzo = Image.new("RGBA", (lado, lado), FONDO)
        lienzo.alpha_composite(escalado, ((lado - ancho) // 2, (lado - alto) // 2))
        lienzo.convert("RGB").save(IMG / nombre, optimize=True)
        print(f"{nombre}: {lado}x{lado}")


if __name__ == "__main__":
    generar()
