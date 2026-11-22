"""
Interpreta lo que se escribe en Ctrl+K para crear recordatorios y reuniones:

  «Llamar a Juan mañana 10am»            -> recordatorio mañana 10:00
  «Reunión con TI el jueves a las 15:30» -> reunion jueves 15:30 (1 h)
  «Enviar informe en 2 horas urgente»    -> recordatorio en 2 h, prioridad critica
  «Revisar contrato hoy»                 -> recordatorio hoy (sin hora: queda en el checklist)
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta

DIAS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
_PALABRAS_REUNION = ("reunion", "sesion", "llamada con", "videollamada", "comite", "junta", "meet", "teams")


@dataclass
class Interpretacion:
    titulo: str
    fecha: datetime | None
    con_hora: bool
    es_reunion: bool
    prioridad: str
    descripcion: str            # texto para mostrar: «mañana 10:00 · reunión de 1 h»


def _sin_tildes(t: str) -> str:
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()


def interpretar(texto: str, ahora: datetime | None = None) -> Interpretacion:
    ahora = ahora or datetime.now()
    original = " ".join(texto.split())
    t = _sin_tildes(original.lower())
    quitar: list[tuple[int, int]] = []

    def marcar(m):
        quitar.append(m.span())

    # prioridad
    prioridad = "media"
    m = re.search(r"\b(urgente|critic[oa])\b", t)
    if m:
        prioridad = "critica"
        marcar(m)
    else:
        m = re.search(r"\bimportante\b", t)
        if m:
            prioridad = "alta"
            marcar(m)

    # dia
    dia = None
    m = re.search(r"\bpasado\s+manana\b", t)
    if m:
        dia, _ = ahora.date() + timedelta(days=2), marcar(m)
    else:
        m = re.search(r"\b(manana)\b(?!\s+(?:a\s+las\s+)?\d)", t) or re.search(r"\bmanana\b", t)
        if m and not re.search(r"\b(de|en)\s+la\s+manana\b", t[max(0, m.start() - 9):m.end()]):
            dia, _ = ahora.date() + timedelta(days=1), marcar(m)
        else:
            m = re.search(r"\bhoy\b", t)
            if m:
                dia, _ = ahora.date(), marcar(m)
    if dia is None:
        m = re.search(r"\b(?:el\s+|este\s+|proximo\s+)?(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b", t)
        if m:
            objetivo = DIAS[m.group(1)]
            delta = (objetivo - ahora.weekday()) % 7 or 7
            dia = ahora.date() + timedelta(days=delta)
            marcar(m)

    # hora
    hora = None
    m = re.search(r"\ben\s+(\d+)\s*(minutos?|mins?|m|horas?|hrs?|h)\b", t)
    if m:
        n = int(m.group(1))
        momento = ahora + (timedelta(hours=n) if m.group(2).startswith("h") else timedelta(minutes=n))
        dia, hora = momento.date(), (momento.hour, momento.minute)
        marcar(m)
    else:
        m = (re.search(r"\b(?:a\s+las|a\s+la|las)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.|hrs?|h)?\b", t)
             or re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm|hrs?|h)?\b", t)
             or re.search(r"\b(\d{1,2})()\s*(am|pm|a\.m\.|p\.m\.|hrs?|h)\b", t))
        if m:
            hh, mm, suf = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "")
            if suf == "pm" and hh < 12:
                hh += 12
            elif suf == "am" and hh == 12:
                hh = 0
            elif not suf and 1 <= hh <= 7:          # «a las 3» en horario de oficina = 15:00
                hh += 12
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                hora = (hh, mm)
                marcar(m)
        m = re.search(r"\b(?:al\s+)?mediodia\b", t)
        if hora is None and m:
            hora = (12, 0)
            marcar(m)
        # «de la mañana / de la tarde» ajusta la hora ya leida
        m = re.search(r"\b(de|en)\s+la\s+(manana|tarde|noche)\b", t)
        if m:
            if hora and m.group(2) in ("tarde", "noche") and hora[0] < 12:
                hora = (hora[0] + 12, hora[1])
            marcar(m)

    if hora is not None and dia is None:
        dia = ahora.date()
        if (hora[0], hora[1]) <= (ahora.hour, ahora.minute):
            dia += timedelta(days=1)                 # esa hora ya paso hoy: mañana
    fecha = datetime(dia.year, dia.month, dia.day, *(hora or (9, 0))) if dia else None
    es_reunion = any(p in t for p in _PALABRAS_REUNION)

    # titulo = texto original sin los fragmentos interpretados
    letras = list(original)
    for a, b in quitar:
        for i in range(a, min(b, len(letras))):
            letras[i] = " "
    titulo = re.sub(r"\s+", " ", "".join(letras)).strip(" ,.-")
    titulo = re.sub(r"\b(el|para el|a las|para)\s*$", "", titulo, flags=re.I).strip(" ,.-")
    titulo = titulo[:1].upper() + titulo[1:] if titulo else original

    partes = []
    if fecha:
        if fecha.date() == ahora.date():
            partes.append("hoy")
        elif fecha.date() == ahora.date() + timedelta(days=1):
            partes.append("mañana")
        else:
            nombres = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
            partes.append(f"{nombres[fecha.weekday()]} {fecha:%d/%m}")
        if hora:
            partes.append(f"{fecha:%H:%M}")
    if es_reunion:
        partes.append("reunión de 1 h")
    if prioridad != "media":
        partes.append({"critica": "prioridad crítica", "alta": "prioridad alta"}[prioridad])
    return Interpretacion(titulo, fecha, hora is not None, es_reunion, prioridad, " · ".join(partes))
