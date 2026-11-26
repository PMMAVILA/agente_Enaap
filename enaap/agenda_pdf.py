"""Agenda semanal en PDF (una pagina, horizontal): reuniones, compromisos y tareas de lunes a viernes."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta

DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def armar(recs: list, eventos: list[dict], lunes: date) -> dict:
    """{dia(date): [(hora, tipo, texto)]} + "sin_fecha": [...]. eventos: dicts con inicio/fin/titulo/lugar."""
    from .compromiso import a_dt
    from .feriados import feriado
    dias = {lunes + timedelta(days=i): [] for i in range(7)}
    vistos = set()
    for e in eventos:
        d = e["inicio"].date()
        if d in dias and (e["titulo"], e["inicio"]) not in vistos:
            vistos.add((e["titulo"], e["inicio"]))
            fin = f"–{e['fin']:%H:%M}" if e.get("fin") else ""
            dias[d].append((f"{e['inicio']:%H:%M}{fin}", "reunion",
                            e["titulo"] + (f" · {e['lugar']}" if e.get("lugar") else "")))
    sin_fecha = []
    for r in recs:
        if not r.pendiente or r.estado == "reasignado":
            continue
        if r.es_reunion:
            ini = r.inicio_dt
            if ini and ini.date() in dias and (r.titulo, ini) not in vistos:
                vistos.add((r.titulo, ini))
                dias[ini.date()].append((f"{ini:%H:%M}" + (f"–{r.fin_dt:%H:%M}" if r.fin_dt else ""), "reunion",
                                         r.titulo + (f" · {r.lugar}" if r.lugar else "")))
            continue
        comp = a_dt(r.compromiso)
        cuando = comp or r.dt
        etiqueta = ("⛔ " if r.bloqueado_por else "") + r.titulo + (f"  #{r.proyecto}" if r.proyecto else "")
        if cuando and cuando.date() in dias:
            tipo = "compromiso" if comp else "tarea"
            hora = "" if (comp and len(r.compromiso or "") <= 10) else f"{cuando:%H:%M}"
            dias[cuando.date()].append((hora, tipo, etiqueta + (f" ({r.prioridad})" if r.prioridad in ("critica", "alta") else "")))
        elif not cuando or cuando.date() < lunes:
            sin_fecha.append(etiqueta + (" · vencida" if r.vencido else ""))
    for d in dias:
        dias[d].sort(key=lambda x: (x[0] == "", x[0]))
    return {"dias": dias, "sin_fecha": sin_fecha[:25], "feriados": {d: feriado(d) for d in dias if feriado(d)}}


def html_semana(datos: dict, lunes: date, nombre: str) -> str:
    color = {"reunion": "#3E7CB1", "compromiso": "#C6821E", "tarea": "#188A5C"}
    simbolo = {"reunion": "●", "compromiso": "◆", "tarea": "○"}
    dias = [d for d in datos["dias"] if d.weekday() < 5 or datos["dias"][d]]
    ancho = int(100 / max(1, len(dias)))
    cab = "".join(f"<th width='{ancho}%' style='background:#188A5C;color:white;padding:6px'>{DIAS[d.weekday()]} "
                  f"{d:%d/%m}</th>" for d in dias)
    celdas = []
    for d in dias:
        items = []
        if d in datos["feriados"]:
            items.append(f"<div style='color:#C0433C'><b>Feriado: {html.escape(datos['feriados'][d])}</b></div>")
        for hora, tipo, texto in datos["dias"][d]:
            items.append(f"<div style='margin-bottom:5px'><span style='color:{color[tipo]}'>{simbolo[tipo]}</span> "
                         + (f"<b>{hora}</b> " if hora else "") + html.escape(texto) + "</div>")
        celdas.append(f"<td valign='top' style='padding:6px;border:1px solid #D6E3DA'>{''.join(items) or '&nbsp;'}</td>")
    sin = "".join(f"<li>{html.escape(x)}</li>" for x in datos["sin_fecha"])
    return (f"<html><body style='font-family:Arial; font-size:10pt; color:#16301F'>"
            f"<h2 style='color:#0D5A3C;margin:0'>Agenda de la semana · {lunes:%d/%m} al {lunes + timedelta(days=4):%d/%m/%Y}</h2>"
            f"<div style='color:#4A7560'>{html.escape(nombre)} · generado el {datetime.now():%d/%m/%Y %H:%M} · "
            f"<span style='color:#3E7CB1'>● reunión</span> <span style='color:#C6821E'>◆ compromiso</span> "
            f"<span style='color:#188A5C'>○ tarea</span></div><br>"
            f"<table width='100%' cellspacing='0' style='border-collapse:collapse'><tr>{cab}</tr><tr>{''.join(celdas)}</tr></table>"
            + (f"<h3 style='color:#0D5A3C'>Pendientes sin fecha o atrasados</h3><ul>{sin}</ul>" if sin else "")
            + "</body></html>")


def exportar(datos: dict, lunes: date, nombre: str, ruta: str) -> str:
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
    from pathlib import Path
    final = Path(ruta)
    if final.suffix.lower() != ".pdf":
        final = final.with_suffix(".pdf")
    w = QPdfWriter(str(final))
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(10, 10, 10, 10),
                                QPageLayout.Millimeter))
    w.setResolution(96)
    doc = QTextDocument()
    doc.setHtml(html_semana(datos, lunes, nombre))
    r = w.pageLayout().paintRectPixels(w.resolution())
    doc.setPageSize(QSizeF(r.width(), r.height()))
    doc.print_(w)
    return str(final)
