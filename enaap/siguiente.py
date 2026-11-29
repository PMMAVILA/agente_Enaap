"""
«Lo siguiente»: que viene ahora en el dia de la persona, para el panel lateral de Hoy.

Junta reuniones propias, eventos de Outlook/Google/Thunderbird, tareas con hora, casos que lidera
y promesas al cliente. Lo urgente (un caso por vencer o vencido, una promesa a punto de cumplirse)
pasa delante de la reunion; si hay una reunion en curso, va primero; si no, lo mas proximo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import casos as CA

HORIZONTE = timedelta(hours=36)          # lo que mira hacia adelante
DURACION_DEFECTO = timedelta(minutes=60)


@dataclass
class Item:
    tipo: str                             # reunion | evento | tarea | caso | promesa
    titulo: str
    cuando: datetime                      # inicio, vencimiento, hora de la promesa o de la tarea
    fin: datetime | None = None
    detalle: str = ""
    rec: object = None                    # Recordatorio (si es de Enaap)
    evento: dict | None = None            # evento externo
    urgente: bool = False
    en_curso: bool = False
    extra: dict = field(default_factory=dict)

    @property
    def movible(self) -> bool:
        """+15 min mueve de verdad solo lo que es de Enaap (no las citas externas con invitados)."""
        return self.rec is not None and self.tipo in ("reunion", "tarea")


def _hora(d: datetime, ahora: datetime) -> str:
    if d.date() == ahora.date():
        return f"{d:%H:%M}"
    if d.date() == (ahora + timedelta(days=1)).date():
        return f"mañana {d:%H:%M}"
    return f"{d:%d/%m %H:%M}"


def _falta(d: datetime, ahora: datetime) -> str:
    seg = (d - ahora).total_seconds()
    if seg <= 0:
        return "ahora"
    m = int(seg // 60) + (1 if seg % 60 else 0)
    if m < 60:
        return f"en {m} min"
    h, m = divmod(m, 60)
    if d.date() != ahora.date():
        return _hora(d, ahora)
    return f"en {h} h {m:02d}" if m else f"en {h} h"


def cuenta(it: Item, ahora: datetime | None = None) -> str:
    """Texto corto de tiempo: «En 48 min», «Ahora · termina 16:00», «Vence en 25 min», «Venció hace 10 min»."""
    ahora = ahora or datetime.now()
    if it.tipo == "caso":
        resta = it.cuando - ahora
        return CA.texto_restante(resta).capitalize()
    if it.tipo == "promesa":
        return ("Prometida para " + _hora(it.cuando, ahora)) if it.cuando > ahora else \
            f"Prometida a las {it.cuando:%H:%M} · ya es hora"
    if it.en_curso and it.fin:
        return f"Ahora · termina {it.fin:%H:%M}"
    if it.cuando <= ahora:
        return f"Era a las {it.cuando:%H:%M}"
    return _falta(it.cuando, ahora).capitalize()


def items(recs: list, eventos: list[dict], ahora: datetime | None = None, usuario: str = "") -> list[Item]:
    ahora = ahora or datetime.now()
    hasta = ahora + HORIZONTE
    out: list[Item] = []
    for r in recs:
        if not getattr(r, "pendiente", False):
            continue
        c = r.caso or {}
        if c and not c.get("seguimiento") and not c.get("cerrado"):
            vence = _iso(c.get("vence"))
            if vence and vence <= hasta:
                est = CA.estado(c, ahora)[0]
                out.append(Item("caso", r.titulo, vence, detalle=" · ".join(
                    x for x in (c.get("tipo", ""), c.get("cliente", ""),
                                "sin tomar" if not c.get("tomado") else "") if x),
                                rec=r, urgente=est in ("rojo", "vencido"),
                                extra={"estado": est, "tomado": bool(c.get("tomado"))}))
        if c and c.get("promesa"):
            ep = CA.estado_promesa(c, ahora)
            cuando = _iso(c["promesa"])
            if cuando and ep in ("pronto", "ahora", "incumplida"):
                out.append(Item("promesa", r.titulo, cuando, detalle=c.get("cliente", "") or "Cliente",
                                rec=r, urgente=True, extra={"estado": ep}))
        if c:
            continue
        if r.es_reunion and r.inicio_dt:
            ini = r.inicio_dt
            fin = r.fin_dt or ini + DURACION_DEFECTO
            if fin > ahora and ini <= hasta:
                ext = getattr(r, "externo", None) or {}
                out.append(Item("evento" if ext else "reunion", r.titulo, ini, fin, r.lugar or "", rec=r,
                                en_curso=ini <= ahora < fin, extra={"fuente": ext.get("fuente", "")} if ext else {}))
        elif r.dt and r.dt.date() >= ahora.date() and r.dt <= hasta:
            out.append(Item("tarea", r.titulo, r.dt, detalle=r.lugar or "", rec=r, urgente=r.dt < ahora,
                            en_curso=bool(getattr(r, "en_curso", False))))
    for ev in eventos:
        if ev.get("todo_el_dia"):
            continue
        ini = ev["inicio"]
        fin = ev.get("fin") or ini + DURACION_DEFECTO
        if fin > ahora and ini <= hasta:
            out.append(Item("evento", ev.get("titulo", "(Reunión)"), ini, fin, ev.get("lugar", "") or "",
                            evento=ev, en_curso=ini <= ahora < fin,
                            extra={"fuente": ev.get("fuente", "")}))
    return out


def ordenar(lista: list[Item], ahora: datetime | None = None) -> tuple[Item | None, list[Item]]:
    """(principal, despues). Lo urgente primero; luego una reunion en curso; luego lo mas proximo."""
    ahora = ahora or datetime.now()
    if not lista:
        return None, []

    def clave(it: Item):
        if it.urgente:
            return (0, it.cuando)
        if it.en_curso and it.tipo in ("reunion", "evento"):
            return (1, it.cuando)
        return (2, it.cuando)

    orden = sorted(lista, key=clave)
    principal = orden[0]
    despues = sorted((x for x in orden[1:] if not (x.tipo == "tarea" and x.cuando < ahora)),
                     key=lambda x: x.cuando)
    return principal, despues[:4]


def _iso(v) -> datetime | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v)[:19])
    except ValueError:
        return None


def mover(rec, minutos: int) -> None:
    """Corre la reunion o tarea `minutos` (aviso, inicio y fin juntos)."""
    delta = timedelta(minutes=minutos)
    for campo in ("fecha", "inicio", "fin"):
        d = _iso(getattr(rec, campo, None))
        if d:
            setattr(rec, campo, (d + delta).replace(microsecond=0).isoformat())
