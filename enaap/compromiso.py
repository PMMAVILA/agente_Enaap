"""
Fecha de compromiso: cuando te comprometes a entregar algo (una tarea o la respuesta a un
correo), distinta de la hora del aviso. Se guarda como fecha ISO («AAAA-MM-DD») o fecha y hora.
Una fecha sin hora vence al terminar ese dia.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def a_dt(valor: str | None) -> datetime | None:
    """Momento en que vence (fin del dia si no tiene hora)."""
    if not valor:
        return None
    try:
        if len(valor) <= 10:
            return datetime.combine(date.fromisoformat(valor), time(23, 59))
        return datetime.fromisoformat(valor).replace(tzinfo=None)
    except ValueError:
        return None


def vencido(valor: str | None, ahora: datetime | None = None) -> bool:
    d = a_dt(valor)
    return bool(d and d < (ahora or datetime.now()))


def texto(valor: str | None, ahora: datetime | None = None) -> str:
    """«vence hoy», «vence mañana», «vence vie 28/11», «vencido hace 2 d»."""
    d = a_dt(valor)
    if not d:
        return ""
    ahora = ahora or datetime.now()
    hoy = ahora.date()
    con_hora = len(valor) > 10
    hora = f" {d:%H:%M}" if con_hora else ""
    if d < ahora:
        dias = (hoy - d.date()).days
        return "vencido hoy" + hora if dias == 0 else f"vencido hace {dias} d"
    if d.date() == hoy:
        return "vence hoy" + hora
    if d.date() == hoy + timedelta(days=1):
        return "vence mañana" + hora
    if (d.date() - hoy).days < 7:
        return f"vence {DIAS[d.weekday()]} {d:%d/%m}" + hora
    return f"vence el {d:%d/%m}" + hora


def opciones(ahora: datetime | None = None) -> list[tuple[str, str]]:
    """Fechas rapidas: hoy, mañana, el viernes, la proxima semana (lunes)."""
    hoy = (ahora or datetime.now()).date()
    manana = hoy + timedelta(days=1)
    viernes = hoy + timedelta(days=(4 - hoy.weekday()) % 7 or 7)
    lunes = hoy + timedelta(days=(7 - hoy.weekday()) % 7 or 7)
    out = [("Hoy", hoy), ("Mañana", manana)]
    if viernes not in (hoy, manana):
        out.append((f"El viernes {viernes:%d/%m}", viernes))
    out.append((f"La próxima semana (lun {lunes:%d/%m})", lunes))
    return [(t, d.isoformat()) for t, d in out]
