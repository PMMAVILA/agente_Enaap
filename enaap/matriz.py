"""Matriz urgente / importante: hacer ya · planificar · delegar · descartar."""

from __future__ import annotations

from datetime import datetime, timedelta

CUADRANTES = [("hacer", "Hacer ya", "urgente e importante", "#C0433C"),
              ("planificar", "Planificar", "importante, no urgente", "#188A5C"),
              ("delegar", "Delegar", "urgente, no tan importante", "#C6821E"),
              ("descartar", "Descartar o dejar para después", "ni urgente ni importante", "#8AA597")]


def urgente(r, ahora: datetime | None = None) -> bool:
    from .compromiso import a_dt
    ahora = ahora or datetime.now()
    limite = ahora + timedelta(days=1)
    fechas = [d for d in (r.dt, a_dt(r.compromiso)) if d]
    return bool(r.vencido or any(d <= limite for d in fechas))


def importante(r) -> bool:
    return r.prioridad in ("critica", "alta") or bool(getattr(r, "proyecto", ""))


def cuadrante(r, ahora: datetime | None = None) -> str:
    manual = getattr(r, "cuadrante", "")
    if manual:
        return manual
    u, i = urgente(r, ahora), importante(r)
    return "hacer" if u and i else "planificar" if i else "delegar" if u else "descartar"
