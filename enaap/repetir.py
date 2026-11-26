"""
Recordatorios repetitivos. Reglas (texto corto que se guarda en Recordatorio.repetir):

  diario            todos los dias
  laborables        de lunes a viernes
  semanal:0,2       los dias de la semana indicados (0 = lunes ... 6 = domingo)
  mensual:15        el dia 15 de cada mes (si el mes es mas corto, su ultimo dia)
  fin_de_mes        el ultimo dia de cada mes
  anual             una vez al año, misma fecha

Al marcar como hecho un recordatorio repetitivo se crea solo el siguiente.
"""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
REGLAS = [("", "No se repite"), ("diario", "Todos los días"), ("laborables", "De lunes a viernes"),
          ("semanal", "Cada semana (mismo día)"), ("mensual", "Cada mes (mismo día)"),
          ("fin_de_mes", "Fin de cada mes"), ("anual", "Cada año")]


def _ultimo(anio: int, mes: int) -> int:
    return calendar.monthrange(anio, mes)[1]


def _sumar_meses(d: datetime, n: int, dia: int | None = None) -> datetime:
    mes = d.month - 1 + n
    anio, mes = d.year + mes // 12, mes % 12 + 1
    return d.replace(year=anio, month=mes, day=min(dia or d.day, _ultimo(anio, mes)))


def normalizar(regla: str, base: datetime | None) -> str:
    """«semanal» o «mensual» sin detalle toman el dia de `base`."""
    if regla == "semanal" and base:
        return f"semanal:{base.weekday()}"
    if regla == "mensual" and base:
        return f"mensual:{base.day}"
    return regla


def siguiente(regla: str, desde: datetime, ahora: datetime | None = None) -> datetime | None:
    """Proxima ocurrencia despues de `desde` (y, si se da, despues de `ahora`), misma hora."""
    if not regla:
        return None
    tipo, _, arg = regla.partition(":")
    d = desde
    for _ in range(800):                       # avanza hasta pasar `ahora` (si se atraso varias veces)
        if tipo == "diario":
            d = d + timedelta(days=1)
        elif tipo == "laborables":
            from .feriados import siguiente_habil
            d = siguiente_habil(d)
        elif tipo == "semanal":
            dias = {int(x) for x in arg.split(",") if x.strip().isdigit()} or {desde.weekday()}
            d = d + timedelta(days=1)
            while d.weekday() not in dias:
                d += timedelta(days=1)
        elif tipo == "mensual":
            dia = int(arg) if arg.isdigit() else desde.day
            d = _sumar_meses(d, 1, dia)
        elif tipo == "fin_de_mes":
            if d.day != _ultimo(d.year, d.month):
                d = d.replace(day=_ultimo(d.year, d.month))
            else:
                d = _sumar_meses(d.replace(day=1), 1)
                d = d.replace(day=_ultimo(d.year, d.month))
        elif tipo == "anual":
            d = d.replace(year=d.year + 1, day=min(d.day, _ultimo(d.year + 1, d.month)))
        else:
            return None
        if ahora is None or d > ahora:
            return d
    return None


def primera(regla: str, hora: tuple[int, int], ahora: datetime) -> datetime:
    """Primera ocurrencia desde ahora (incluye hoy si la hora aun no paso)."""
    hoy = ahora.replace(hour=hora[0], minute=hora[1], second=0, microsecond=0)
    candidato = hoy if hoy > ahora else None
    tipo, _, arg = regla.partition(":")
    if candidato:
        ok = (tipo == "diario" or (tipo == "laborables" and _habil(hoy))
              or (tipo == "semanal" and str(hoy.weekday()) in arg.split(","))
              or (tipo == "mensual" and arg.isdigit() and hoy.day == min(int(arg), _ultimo(hoy.year, hoy.month)))
              or (tipo == "fin_de_mes" and hoy.day == _ultimo(hoy.year, hoy.month)))
        if ok:
            return hoy
    return siguiente(regla, hoy - timedelta(days=0), ahora) or hoy


def describir(regla: str) -> str:
    tipo, _, arg = (regla or "").partition(":")
    if tipo == "diario":
        return "todos los días"
    if tipo == "laborables":
        return "de lunes a viernes"
    if tipo == "semanal":
        dias = sorted(int(x) for x in arg.split(",") if x.strip().isdigit())
        nombres = [DIAS[x] for x in dias]
        if not nombres:
            return "cada semana"
        return "cada " + (" y ".join([", ".join(nombres[:-1]), nombres[-1]]) if len(nombres) > 1 else nombres[0])
    if tipo == "mensual":
        return f"el {arg} de cada mes" if arg else "cada mes"
    if tipo == "fin_de_mes":
        return "fin de cada mes"
    if tipo == "anual":
        return "cada año"
    return ""


def _habil(d) -> bool:
    from .feriados import es_habil
    return es_habil(d)
