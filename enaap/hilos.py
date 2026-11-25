"""
Conversaciones: varios correos del mismo hilo cuentan como un solo pendiente.

Se agrupan por, en este orden:
  * ConversationID de Outlook,
  * la cadena de respuestas de Thunderbird (References / In-Reply-To: el primer mensaje del hilo),
  * y, si el hilo no se puede seguir, el mismo asunto sin «RE:/RV:/FW:» (solo si hay respuestas).
"""

from __future__ import annotations

import re

from .seguimiento import asunto_base

_ID = re.compile(r"<[^>]+>")
_PREFIJO = re.compile(r"^\s*(re|rv|fw|fwd|rpta|res|aw)\s*:", re.I)


def _raiz(c) -> str:
    if c.hilo:
        return "o:" + c.hilo
    refs = _ID.findall(c.refs or "")
    if refs:
        return "m:" + refs[0].strip("<> ").lower()
    return "m:" + c.id.split("#")[0].strip("<> ").lower()


def agrupar(correos: list) -> list[list]:
    """[[correo mas reciente, ...los anteriores]] respetando el orden de la primera aparicion."""
    padre: dict[str, str] = {}

    def buscar(k):
        while padre.get(k, k) != k:
            k = padre[k]
        return k

    def unir(a, b):
        ra, rb = buscar(a), buscar(b)
        if ra != rb:
            padre[rb] = ra

    claves = []
    por_asunto: dict[str, str] = {}
    for c in correos:
        k = _raiz(c)
        padre.setdefault(k, k)
        base = asunto_base(c.asunto)
        es_resp = bool(_PREFIJO.match(c.asunto or "")) or bool(c.refs)
        if base and len(base) >= 6:
            if base in por_asunto and (es_resp or por_asunto[base][1]):
                unir(por_asunto[base][0], k)
            por_asunto.setdefault(base, (k, es_resp))
            if es_resp:
                por_asunto[base] = (buscar(por_asunto[base][0]), True)
        claves.append(k)
    grupos: dict[str, list] = {}
    orden = []
    for c, k in zip(correos, claves):
        r = buscar(k)
        if r not in grupos:
            grupos[r] = []
            orden.append(r)
        grupos[r].append(c)
    return [sorted(grupos[r], key=lambda c: c.recibido, reverse=True) for r in orden]
