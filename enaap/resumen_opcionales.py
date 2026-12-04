"""Resumen semanal de opcionales: lo importante resaltado (fechas, montos, tu nombre o el de tu equipo)."""

from __future__ import annotations

import html
import re
from datetime import datetime, timedelta

from .preguntas import texto_propio
from .priority import normalizar

_MONTO = re.compile(r"(?:S/\.?|US\$|\$|USD|PEN|soles)\s?\d[\d.,]*(?:\s?(?:mil|millones))?|\d[\d.,]*\s?(?:soles|d[oó]lares)",
                    re.I)
_FECHA = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{1,2} de (?:enero|febrero|marzo|abril|mayo|junio|julio|"
                    r"agosto|se?tiembre|octubre|noviembre|diciembre)\b|\b(?:lunes|martes|mi[eé]rcoles|jueves|viernes)"
                    r"\s+\d{1,2}\b", re.I)


def destacados(c, nombres: list[str], tope: int = 3) -> list[str]:
    """Fragmentos del correo con montos, fechas o menciones (nombres propios o del equipo)."""
    texto = " ".join(texto_propio(c.cuerpo or "").split())[:5000]
    if not texto:
        return []
    patrones = [re.compile(rf"\b{re.escape(normalizar(n))}\b") for n in nombres if n and len(n) >= 3]
    out = []
    for o in re.split(r"(?<=[.!?])\s+", texto):
        n = normalizar(o)
        motivo = ("💰" if _MONTO.search(o) else "") + ("📅" if _FECHA.search(o) else "") \
            + ("👤" if any(p.search(n) for p in patrones) else "")
        if motivo and 10 <= len(o) <= 300:
            out.append(f"{motivo} {o}")
        if len(out) >= tope:
            break
    return out


def de_la_semana(correos: list, ahora: datetime | None = None, dias: int = 7) -> list:
    ahora = ahora or datetime.now()
    return sorted([c for c in correos if c.recibido >= ahora - timedelta(days=dias)],
                  key=lambda c: c.recibido, reverse=True)


def resaltar(texto: str, nombres: list[str]) -> str:
    """HTML con montos, fechas y nombres en negrita."""
    t = html.escape(texto)
    t = _MONTO.sub(lambda m: f"<b style='color:#0D5A3C'>{m.group(0)}</b>", t)
    t = _FECHA.sub(lambda m: f"<b style='color:#3E7CB1'>{m.group(0)}</b>", t)
    for n in sorted({n for n in nombres if n and len(n) >= 3}, key=len, reverse=True):
        t = re.sub(rf"\b{re.escape(html.escape(n))}\b", lambda m: f"<b style='color:#C6821E'>{m.group(0)}</b>", t,
                   flags=re.I)
    return t
