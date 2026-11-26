"""Tiempos reales por prioridad (cronometro) para que el Plan del dia sea realista."""

from __future__ import annotations

from .plan import DURACION

MIN_MUESTRAS = 3


def reales(recordatorios: list, ultimas: int = 30) -> dict:
    """prioridad -> minutos tipicos (mediana de las ultimas tareas cronometradas, 10-120, de 5 en 5).
    Solo para las prioridades con al menos MIN_MUESTRAS tareas medidas; el resto usa DURACION."""
    out = dict(DURACION)
    por = {}
    hechas = sorted([r for r in recordatorios if not r.pendiente and (r.tiempo_seg or 0) >= 60],
                    key=lambda r: r.hecho_en or "", reverse=True)
    for r in hechas:
        por.setdefault(r.prioridad, [])
        if len(por[r.prioridad]) < ultimas:
            por[r.prioridad].append(r.tiempo_seg / 60)
    for p, xs in por.items():
        if len(xs) >= MIN_MUESTRAS:
            xs = sorted(xs)
            med = xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2
            out[p] = int(min(120, max(10, round(med / 5) * 5)))
    return out


def texto(seg: int) -> str:
    m = int(seg // 60)
    if m < 60:
        return f"{m} min"
    return f"{m // 60} h {m % 60:02d} min"
