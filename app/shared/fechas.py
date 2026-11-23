"""Fechas: UTC para guardar, hora de Colombia para mostrar."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone

# Colombia no tiene horario de verano: UTC-5 fijo (evita depender de tzdata en la imagen).
ZONA_COLOMBIA = timezone(timedelta(hours=-5), "COT")
MESES_CORTOS = ("Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic")


def ahora_utc() -> datetime:
    return datetime.now(UTC)


def hoy_colombia() -> date:
    return datetime.now(ZONA_COLOMBIA).date()


def fecha_corta(fecha: date | None) -> str:
    """date(2026, 11, 14) -> '14 Nov 2026' (igual que el PDF)."""
    if fecha is None:
        return ""
    return f"{fecha.day} {MESES_CORTOS[fecha.month - 1]} {fecha.year}"


def sumar_dias_habiles(inicio: date, dias: int) -> date:
    """Suma días hábiles (lunes a viernes). No tiene en cuenta festivos."""
    fecha = inicio
    restantes = dias
    while restantes > 0:
        fecha += timedelta(days=1)
        if fecha.weekday() < 5:
            restantes -= 1
    return fecha


def a_hora_colombia(momento: datetime) -> datetime:
    return momento.astimezone(ZONA_COLOMBIA)
