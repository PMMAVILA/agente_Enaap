"""Tiempo de respuesta: cuanto tardas en atender los correos, por remitente o area (dominio)."""

from __future__ import annotations

import re
from datetime import datetime

from .priority import normalizar


def _correo(remitente: str) -> str:
    m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", remitente or "")
    return m.group(0).lower() if m else ""


def clave(remitente: str, por: str = "remitente") -> str:
    mail = _correo(remitente)
    if por == "area":
        return "@" + mail.split("@")[1] if mail else normalizar(remitente)
    nombre = (remitente or "").split("<")[0].strip().strip('"')
    return nombre or mail or remitente


def _mediana(xs: list[float]) -> float:
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def estadisticas(registro: dict, dias: int = 60, por: str = "remitente", ahora: datetime | None = None,
                 minimo: int = 2) -> list[dict]:
    """[{clave, n, mediana_h, promedio_h, max_h}] ordenado por cantidad. registro: _Registro.datos."""
    ahora = ahora or datetime.now()
    grupos: dict[str, list[float]] = {}
    for d in registro.values():
        try:
            at, rec = datetime.fromisoformat(d["fecha"]), datetime.fromisoformat(d["recibido"])
        except (KeyError, ValueError, TypeError):
            continue
        if (ahora - at).days > dias or at < rec:
            continue
        horas = (at - rec).total_seconds() / 3600
        if horas > 24 * 30:                         # atender algo de hace meses no es un «tiempo de respuesta»
            continue
        grupos.setdefault(clave(d.get("remitente", ""), por), []).append(horas)
    out = [{"clave": k, "n": len(v), "mediana_h": round(_mediana(v), 1), "promedio_h": round(sum(v) / len(v), 1),
            "max_h": round(max(v), 1)} for k, v in grupos.items() if len(v) >= minimo and k]
    return sorted(out, key=lambda x: (-x["n"], x["mediana_h"]))


def habitual(registro: dict, remitente: str, dias: int = 90) -> float | None:
    """Mediana de horas que sueles tardar con ese remitente (o su area si hay pocos datos)."""
    for por in ("remitente", "area"):
        k = clave(remitente, por)
        for x in estadisticas(registro, dias, por, minimo=3):
            if x["clave"] == k:
                return x["mediana_h"]
    return None


def texto_horas(h: float) -> str:
    if h < 1:
        return f"{max(1, round(h * 60))} min"
    if h < 48:
        return f"{h:.1f} h".replace(".0 h", " h")
    return f"{h / 24:.1f} días".replace(".0 días", " días")
