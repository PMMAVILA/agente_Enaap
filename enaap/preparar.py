"""
Preparar reunion: unos minutos antes de una reunion (propia o de Google / Outlook / Thunderbird)
Enaap junta los correos relacionados con su asunto para que llegues con todo a mano.

Un correo esta relacionado si:
  * es la convocatoria de esa reunion (mismo uid o mismo titulo), o
  * su asunto o el inicio del texto comparten las palabras clave del titulo de la reunion
    (sin palabras vacias como «reunión», «de», «con», «sesión»…).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .models import Correo
from .priority import normalizar

VACIAS = {
    "reunion", "reuniones", "sesion", "sesiones", "comite", "junta", "llamada", "videollamada", "meet", "teams",
    "zoom", "call", "meeting", "invitacion", "convocatoria", "evento", "con", "para", "sobre", "del", "las", "los",
    "una", "unos", "unas", "que", "por", "entre", "semanal", "mensual", "diaria", "hoy", "manana", "equipo",
    "the", "and", "for", "with", "re", "rv", "fw", "fwd",
}


def palabras_clave(titulo: str) -> list[str]:
    out = []
    for p in normalizar(titulo or "").replace("/", " ").replace("-", " ").split():
        p = p.strip(".,:;()[]«»\"'¿?¡!")
        if (len(p) >= 4 or p.isdigit() and len(p) >= 3) and p not in VACIAS and p not in out:
            out.append(p)
    return out


@dataclass
class Preparacion:
    id: str
    titulo: str
    inicio: datetime
    lugar: str = ""
    fuente: str = ""
    correos: list = field(default_factory=list)    # Correo, del mas relevante al menos
    claves: list = field(default_factory=list)
    acta_anterior: dict | None = None               # ultima acta de esta misma reunion
    tareas_abiertas: list = field(default_factory=list)   # sus tareas aun sin cumplir

    @property
    def filtro(self) -> str:
        """Texto para filtrar la seccion Correos."""
        return " ".join(self.claves[:2])


def relacionados(titulo: str, correos: list[Correo], uid: str = "", tope: int = 8) -> tuple[list[Correo], list[str]]:
    claves = palabras_clave(titulo)
    base = normalizar(titulo or "")
    puntuados = []
    for c in correos:
        puntos = 0
        conv = c.convocatoria or {}
        if uid and conv.get("uid") == uid:
            puntos += 10
        elif conv and normalizar(conv.get("titulo", "")) == base:
            puntos += 8
        if claves:
            asunto = normalizar(c.asunto)
            texto = normalizar((c.cuerpo or "")[:600])
            en_asunto = sum(1 for k in claves if k in asunto)
            en_texto = sum(1 for k in claves if k in texto and k not in asunto)
            necesarias = 1 if len(claves) <= 2 else 2
            if en_asunto + en_texto >= necesarias and en_asunto:
                puntos += en_asunto * 3 + en_texto
        if puntos:
            puntuados.append((puntos, c.recibido, c))
    puntuados.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [c for _, _, c in puntuados[:tope]], claves


def proximas(reuniones: list[dict], correos: list[Correo], ahora: datetime, minutos: int,
             ya: set) -> list[Preparacion]:
    """reuniones: dicts con id, titulo, inicio, lugar, fuente, uid. Devuelve las que empiezan en
    los proximos `minutos`, no se prepararon antes y tienen al menos un correo relacionado."""
    out = []
    for r in reuniones:
        falta = (r["inicio"] - ahora).total_seconds() / 60
        if not (0 < falta <= minutos) or r["id"] in ya:
            continue
        lista, claves = relacionados(r["titulo"], correos, r.get("uid", ""))
        if lista:
            out.append(Preparacion(r["id"], r["titulo"], r["inicio"], r.get("lugar", ""), r.get("fuente", ""),
                                   lista, claves))
    return sorted(out, key=lambda p: p.inicio)
