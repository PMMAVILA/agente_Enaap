"""Resumen del dia de los ultimos correos (heuristico, sin servicios externos)."""

from __future__ import annotations

import re
from collections import Counter
from email.utils import parseaddr

from .models import Correo, NOMBRE_PRIORIDAD

_SALUDOS = re.compile(r"^(hola|buen(os|as)\s+\w+|estimad[oa]s?|saludos|de:|from:|enviado|sent:|"
                      r"para:|to:|asunto:|subject:|cc:)", re.I)


def remitente_corto(r: str) -> str:
    nombre, dir_ = parseaddr(r or "")
    return (nombre or dir_ or r or "?").strip().strip('"')


def extracto(cuerpo: str, maximo: int = 140) -> str:
    for ln in (cuerpo or "").splitlines():
        ln = ln.strip(" >\t")
        if len(ln) < 12 or _SALUDOS.match(ln):
            continue
        return ln if len(ln) <= maximo else ln[:maximo - 1].rstrip() + "…"
    return ""


def resumir(correos: list[Correo], n: int = 20) -> dict:
    ult = sorted(correos, key=lambda c: c.recibido, reverse=True)[:n]
    por_prio = Counter(c.prioridad for c in ult)
    sin_leer = [c for c in ult if not c.leido]
    convoc = [c for c in ult if c.es_convocatoria]
    top = Counter(remitente_corto(c.remitente) for c in ult).most_common(3)
    urgentes = [c for c in ult if c.prioridad in ("critica", "alta")]

    partes = [f"Revisé tus últimos {len(ult)} correos: {len(sin_leer)} sin leer"]
    if convoc:
        partes.append(f"{len(convoc)} convocatoria{'s' if len(convoc) != 1 else ''}")
    if urgentes:
        partes.append(f"{len(urgentes)} requieren atención pronto")
    frase = ", ".join(partes) + "."
    if top:
        frase += " Más activos: " + ", ".join(f"{n} ({k})" for n, k in top) + "."

    items = [{
        "id": c.id,
        "hora": c.recibido.strftime("%d/%m %H:%M"),
        "de": remitente_corto(c.remitente),
        "cuenta": c.cuenta,
        "asunto": c.asunto,
        "prioridad": c.prioridad,
        "prioridad_txt": NOMBRE_PRIORIDAD[c.prioridad],
        "leido": c.leido,
        "convocatoria": c.es_convocatoria,
        "extracto": extracto(c.cuerpo),
    } for c in ult]
    return {"frase": frase, "por_prioridad": dict(por_prio), "items": items,
            "urgentes": [c.asunto for c in urgentes[:5]]}
