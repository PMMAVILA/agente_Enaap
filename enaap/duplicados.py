"""Detecta tareas parecidas a una nueva (para no crear la misma dos veces)."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from .priority import normalizar

_VACIAS = {"a", "al", "de", "del", "la", "las", "el", "los", "en", "y", "o", "para", "por", "con", "un", "una",
           "que", "se", "su", "sus", "lo", "le", "les", "mi", "me", "re", "rv", "fw", "seguimiento"}


def _palabras(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9ñ]+", normalizar(t)) if w not in _VACIAS and len(w) > 2}


def parecido(a: str, b: str) -> float:
    pa, pb = _palabras(a), _palabras(b)
    if not pa or not pb:
        return 0.0
    jac = len(pa & pb) / len(pa | pb)
    sec = SequenceMatcher(None, " ".join(sorted(pa)), " ".join(sorted(pb))).ratio()
    return max(jac, sec * 0.9)


def similares(titulo: str, recs: list, umbral: float = 0.72, tope: int = 3) -> list:
    """Tareas pendientes (no reuniones) cuyo titulo se parece al nuevo."""
    candidatos = [(parecido(titulo, r.titulo), r) for r in recs
                  if r.pendiente and not r.es_reunion and r.estado != "reasignado"]
    return [r for p, r in sorted(candidatos, key=lambda x: -x[0]) if p >= umbral][:tope]
