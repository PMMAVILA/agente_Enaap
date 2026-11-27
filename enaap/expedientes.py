"""
Expedientes y documentos: detecta «Exp. 2481», «Oficio N° 123-2026-GG», «Memorando 45-2026»,
«Informe N° 12», «Hoja de ruta 3345», «Resolución 078-2026»… en asuntos y textos, y junta por
expediente correos, tareas y actas aunque vengan de cadenas distintas.
"""

from __future__ import annotations

import re

from .priority import normalizar

TIPOS = [("expediente", r"exp(?:ediente)?\.?"), ("oficio", r"oficio"), ("memorando", r"memo(?:r[aá]ndum|r[aá]ndo)?\.?"),
         ("informe", r"informe"), ("carta", r"carta"), ("hoja de ruta", r"(?:hoja de ruta|h\.\s?r\.|hr)"),
         ("resolucion", r"resoluci[oó]n"), ("solicitud", r"solicitud"), ("contrato", r"contrato"),
         ("orden", r"orden de (?:compra|servicio)|o/[cs]")]
NOMBRE = {"expediente": "Exp.", "oficio": "Oficio", "memorando": "Memo", "informe": "Informe", "carta": "Carta",
          "hoja de ruta": "HR", "resolucion": "Resolución", "solicitud": "Solicitud", "contrato": "Contrato",
          "orden": "Orden"}
_NUM = r"(?:n[°ºo]\.?|nro\.?|n[uú]mero|#)?\s*(\d{1,7}(?:\s?[-/]\s?[0-9A-Za-z]{1,12}){0,4})"
_PATRONES = [(t, re.compile(rf"(?<![\w]){p}\s*{_NUM}\b", re.I)) for t, p in TIPOS]


def _normal(num: str) -> str:
    n = re.sub(r"\s+", "", num).upper().replace("/", "-")
    partes = n.split("-")
    partes[0] = partes[0].lstrip("0") or "0"
    return "-".join(partes)


def detectar(texto: str) -> list[str]:
    """Claves únicas «Tipo número» en orden de aparicion: ['Oficio 123-2026-GG', 'Exp. 2481']."""
    if not texto:
        return []
    t = " ".join(texto[:6000].split())
    hallados = []
    for tipo, pat in _PATRONES:
        for m in pat.finditer(t):
            num = m.group(1)
            if len(re.sub(r"\D", "", num)) < 2:              # «informe 1» es demasiado generico
                continue
            if re.fullmatch(r"\d{1,2}[-/]\d{1,2}(?:[-/]\d{2,4})?", num.strip()):   # es una fecha
                continue
            hallados.append((m.start(), f"{NOMBRE[tipo]} {_normal(num)}"))
    vistos, out = set(), []
    for _, k in sorted(hallados):
        if k not in vistos:
            vistos.add(k)
            out.append(k)
    return out[:6]


def clave_busqueda(k: str) -> str:
    return normalizar(k)


def agrupar(correos: list, recs: list, actas: list | None = None, registro: dict | None = None) -> dict[str, dict]:
    """{clave: {"correos": [...], "tareas": [...], "actas": [...], "atendidos": [...], "ultimo": datetime}}"""
    from datetime import datetime
    out: dict[str, dict] = {}

    def item(k):
        return out.setdefault(k, {"correos": [], "tareas": [], "actas": [], "atendidos": [], "ultimo": datetime.min})

    ids_correo = set()
    for c in correos:
        ids_correo.add(c.id)
        for k in getattr(c, "expedientes", None) or detectar(f"{c.asunto}\n{c.cuerpo[:3000]}"):
            g = item(k)
            g["correos"].append(c)
            g["ultimo"] = max(g["ultimo"], c.recibido)
    for r in recs:
        if r.estado == "reasignado":
            continue
        for k in detectar(f"{r.titulo}\n{r.detalle}"):
            g = item(k)
            g["tareas"].append(r)
            from .models import parse_iso
            d = parse_iso(r.actualizado) or datetime.min
            g["ultimo"] = max(g["ultimo"], d)
    for a in actas or []:
        texto = a.get("titulo", "") + " " + " ".join(t.get("titulo", "") for t in a.get("tareas", []))
        for k in detectar(texto):
            item(k)["actas"].append(a)
    for cid, d in (registro or {}).items():
        if cid in ids_correo:
            continue
        for k in detectar(d.get("asunto", "")):
            g = item(k)
            g["atendidos"].append(d)
            try:
                g["ultimo"] = max(g["ultimo"], datetime.fromisoformat(d.get("fecha", "")))
            except ValueError:
                pass
    return out
