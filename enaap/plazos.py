"""
Detecta plazos escritos en un correo: «para el viernes», «antes del 30», «a más tardar mañana»,
«plazo: 15/12», «en 3 días hábiles», «fin de mes»… Devuelve la fecha y la frase encontrada.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta

from .priority import normalizar

DIAS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
MESES = {m: i + 1 for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                          "setiembre", "octubre", "noviembre", "diciembre"])}
MESES["septiembre"] = 9
_GATILLO = (r"(?:para(?: el| este| la| el dia)?|antes del?|hasta el?|a mas tardar(?: el)?|plazo(?: maximo)?:?(?: hasta)?"
            r"(?: el)?|fecha limite:?(?: el)?|vence(?: el)?|vencimiento:?(?: el)?|como maximo(?: el)?|"
            r"maximo(?: el)?|sin falta(?: el)?)")
_P_DIA = re.compile(_GATILLO + r" (lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b")
_P_FECHA = re.compile(_GATILLO + r" (\d{1,2})(?:/(\d{1,2})(?:/(\d{2,4}))?| de (" + "|".join(MESES) + r"))?\b")
_P_HOY = re.compile(r"\b(?:para hoy|hoy mismo|hoy sin falta|antes de (?:que termine el dia|las \d{1,2}(?::\d\d)? de hoy)"
                    r"|durante el dia de hoy)\b")
_P_MANANA = re.compile(_GATILLO + r" manana\b|\bmanana sin falta\b|\bmanana a primera hora\b")
_P_HABILES = re.compile(r"\ben (?:un plazo de )?(\d{1,2}|un|dos|tres|cuatro|cinco) dias? (habiles|utiles|calendario)?")
_P_FIN_MES = re.compile(_GATILLO + r" fin(?:al)? de(?:l)? mes\b")
_P_SEMANA = re.compile(r"\b(?:para|antes de|durante) (?:esta|la presente) semana\b")
_NUM = {"un": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}


def detectar(texto: str, base: datetime | date | None = None) -> tuple[date, str] | None:
    """Primer plazo futuro (desde `base`, normalmente la fecha de recepcion) que pide el texto."""
    if not texto:
        return None
    base_d = (base.date() if isinstance(base, datetime) else base) or date.today()
    orig = texto[:4000]
    t = "".join((normalizar(ch) or " ")[:1] for ch in orig)    # misma longitud: la frase sale del original
    hallados: list[tuple[int, date, str]] = []

    def agregar(m, d):
        if d and d >= base_d:
            hallados.append((m.start(), d, " ".join(orig[m.start():m.end()].split())))

    for m in _P_HOY.finditer(t):
        agregar(m, base_d)
    for m in _P_MANANA.finditer(t):
        agregar(m, base_d + timedelta(days=1))
    for m in _P_DIA.finditer(t):
        objetivo = DIAS[m.group(1)]
        agregar(m, base_d + timedelta(days=(objetivo - base_d.weekday()) % 7))
    for m in _P_FECHA.finditer(t):
        dia = int(m.group(1))
        mes = int(m.group(2)) if m.group(2) else (MESES[m.group(4)] if m.group(4) else None)
        anio = int(m.group(3)) if m.group(3) else None
        if anio and anio < 100:
            anio += 2000
        if mes is None:                                   # «antes del 30»: este mes o el siguiente
            if not 1 <= dia <= 31:
                continue
            mes, anio = base_d.month, base_d.year
            if dia < base_d.day:
                mes, anio = (1, anio + 1) if mes == 12 else (mes + 1, anio)
        anio = anio or base_d.year
        try:
            d = date(anio, mes, min(dia, calendar.monthrange(anio, mes)[1]) if 1 <= mes <= 12 else dia)
        except ValueError:
            continue
        if d < base_d and not m.group(3):                 # «hasta el 5 de enero» dicho en diciembre
            try:
                d = d.replace(year=d.year + 1)
            except ValueError:
                continue
        if (d - base_d).days <= 120:
            agregar(m, d)
    for m in _P_HABILES.finditer(t):
        n = int(m.group(1)) if m.group(1).isdigit() else _NUM[m.group(1)]
        if m.group(2) == "calendario":
            agregar(m, base_d + timedelta(days=n))
        else:
            from .feriados import sumar_habiles
            agregar(m, sumar_habiles(base_d, n))
    for m in _P_FIN_MES.finditer(t):
        agregar(m, base_d.replace(day=calendar.monthrange(base_d.year, base_d.month)[1]))
    for m in _P_SEMANA.finditer(t):
        agregar(m, base_d + timedelta(days=max(0, 4 - base_d.weekday())))
    if not hallados:
        return None
    _, d, frase = min(hallados)                           # el primero que aparece en el texto
    return d, frase


def texto_corto(fecha_iso: str, frase: str, hoy: date | None = None) -> str:
    from .compromiso import texto
    t = texto(fecha_iso, datetime.combine(hoy or date.today(), datetime.min.time()).replace(hour=8))
    return f"📅 pide «{frase}» ({t.replace('vence ', '')})"
