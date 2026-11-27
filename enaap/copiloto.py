"""Copiloto de llamada: lo que se escribe durante la llamada se analiza en vivo (tipo, N°, cliente, promesa)."""

from __future__ import annotations

import re
from datetime import datetime

from . import casos as CA
from .priority import normalizar

_VERBOS_PROMESA = re.compile(r"\b(llam\w*|devuelv\w*|contact\w*|respuesta|respond\w*|confirm\w*|aviso|avis\w*|"
                             r"escrib\w*|visita|pas\w* el tecnico)\b", re.I)
_CLIENTE = re.compile(r"\b(?i:cliente|sr\.?|sra\.?|señor(?:a)?|titular)\s*:?\s+([A-ZÁÉÍÓÚÑ][\wáéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+){0,2})")


def promesa(texto: str, ahora: datetime | None = None) -> tuple[datetime, str] | None:
    """La promesa hecha al cliente («lo llamo el jueves a las 10»): fecha y frase."""
    from .lenguaje import interpretar
    from .plazos import detectar
    ahora = ahora or datetime.now()
    for linea in re.split(r"[\n.;]+", texto or ""):
        if not _VERBOS_PROMESA.search(normalizar(linea)):
            continue
        i = interpretar(linea, ahora)
        if i.fecha and i.fecha > ahora:
            cuando = i.fecha if i.con_hora else i.fecha.replace(hour=10, minute=0)
            return cuando, linea.strip()
        p = detectar(linea, ahora)
        if p:
            return datetime.combine(p[0], datetime.min.time()).replace(hour=10), linea.strip()
    return None


def analizar(texto: str, tipos: list[dict], cliente: str = "", ahora: datetime | None = None) -> dict:
    """{"tipo": indice, "tipo_nombre", "numero", "cliente", "promesa": (datetime, frase) | None, "plazo"}"""
    t = texto or ""
    i = CA.adivinar_tipo(t, tipos) if t.strip() else 0
    pistas = sum(normalizar(t).count(x) for x in CA.PISTAS_TIPO.get(tipos[i]["nombre"], ())) if t.strip() and tipos else 0
    if not cliente:
        m = _CLIENTE.search(t)
        cliente = m.group(1) if m else ""
    return {"tipo": i, "tipo_nombre": tipos[i]["nombre"] if tipos else "", "seguro": pistas > 0,
            "numero": CA.detectar_numero(t), "cliente": cliente, "promesa": promesa(t, ahora)}


def historial_cliente(cliente: str, numero: str, recs: list, dias: int = 30) -> list:
    """Casos del mismo cliente o N° en los ultimos `dias` (abiertos primero)."""
    nuevo = {"cliente": cliente, "numero": numero, "creado": datetime.now().isoformat()}
    previos = CA.rellamadas(nuevo, recs, dias=dias) if (cliente or numero) else []
    vistos, out = set(), []
    for r in previos:
        if r.id not in vistos:
            vistos.add(r.id)
            out.append(r)
    return sorted(out, key=lambda r: (not r.pendiente, r.caso.get("creado", "")), reverse=False)


def texto_duracion(seg: int) -> str:
    return f"{seg // 60:02d}:{seg % 60:02d}" if seg < 3600 else f"{seg // 3600}:{(seg % 3600) // 60:02d}:{seg % 60:02d}"
