"""Reporte (bitacora) de casos en Excel y PDF: solo para lideres autorizados."""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from . import casos as CA
from .models import parse_iso

COLUMNAS = [("Tipo", 18), ("N° caso", 12), ("Cliente", 22), ("Título", 46), ("Agente", 20), ("Líder", 20),
            ("Creado", 16), ("Vence", 16), ("Tomado", 16), ("Cerrado", 16), ("Estado", 12), ("Resultado", 12), ("A tiempo", 9),
            ("Informó al cliente", 10), ("Alertas", 8), ("Días con alerta", 9), ("Escalado al ejecutivo", 16),
            ("Rellamada", 10), ("Nota de cierre", 40)]


def _f(iso: str | None) -> datetime | None:
    return parse_iso(iso) if iso else None


def fila(r) -> list:
    c = r.caso
    e, resta = CA.estado(c)
    estado = {"cerrado": "cerrado", "vencido": "vencido", "rojo": "por vencer", "ambar": "en plazo",
              "verde": "en plazo"}[e]
    a_tiempo = ("Sí" if c.get("a_tiempo") else "No") if c.get("cerrado") else ("No" if e == "vencido" else "")
    return [c.get("tipo", ""), c.get("numero", ""), c.get("cliente", ""), r.titulo, c.get("creado_por_nombre", ""),
            c.get("lider_nombre", ""), _f(c.get("creado")), _f(c.get("vence")), _f(c.get("tomado")),
            _f(c.get("cerrado")), estado, c.get("resultado", ""), a_tiempo, ("Sí" if c.get("informado") else "No") if c.get("cerrado") else "",
            len(c.get("alertas") or []), len(c.get("dias_alerta") or []),
            _f(c.get("escalado_ejecutivo")), "Sí" if c.get("rellamada_de") else "", c.get("nota_cierre", "")]


def filtrar(recs: list, desde: datetime | None = None, hasta: datetime | None = None, tipo: str = "",
            estado: str = "") -> list:
    out = []
    for r in recs:
        c = r.caso or {}
        cre = c.get("creado", "")
        if desde and cre < desde.isoformat():
            continue
        if hasta and cre > hasta.isoformat():
            continue
        if tipo and c.get("tipo") != tipo:
            continue
        e = CA.estado(c)[0]
        if estado == "abiertos" and e == "cerrado":
            continue
        if estado == "vencidos" and e != "vencido" and not (c.get("cerrado") and not c.get("a_tiempo")):
            continue
        if estado == "cerrados" and e != "cerrado":
            continue
        out.append(r)
    return sorted(out, key=lambda r: r.caso.get("creado", ""), reverse=True)


def exportar_excel(recs: list, ruta: str, titulo: str) -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Casos"
    ws.append([titulo])
    ws["A1"].font = Font(bold=True, size=12, color="0D5A3C")
    ws.append([f"Generado el {datetime.now():%d/%m/%Y %H:%M} · {len(recs)} caso(s)"])
    ws.append([])
    ws.append([c for c, _ in COLUMNAS])
    for i, (_, ancho) in enumerate(COLUMNAS, start=1):
        celda = ws.cell(row=4, column=i)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="188A5C")
        celda.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = ancho
    rojo = PatternFill("solid", fgColor="FBE7E5")
    for r in recs:
        ws.append(fila(r))
        n = ws.max_row
        for col in (7, 8, 9, 10, 17):
            ws.cell(row=n, column=col).number_format = "dd/mm/yyyy hh:mm"
        if ws.cell(row=n, column=11).value == "vencido" or ws.cell(row=n, column=13).value == "No":
            for col in range(1, len(COLUMNAS) + 1):
                ws.cell(row=n, column=col).fill = rojo
    ws.auto_filter.ref = f"A4:{get_column_letter(len(COLUMNAS))}{max(4, ws.max_row)}"
    ws.freeze_panes = "A5"
    # bitacora: cada comentario y cada alerta, en orden
    wb2 = wb.create_sheet("Bitácora")
    wb2.append(["Fecha", "Caso", "Tipo", "N°", "Quién", "Evento"])
    for c, w in zip("ABCDEF", (17, 46, 18, 12, 22, 70)):
        wb2.column_dimensions[c].width = w
    for cel in wb2[1]:
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = PatternFill("solid", fgColor="188A5C")
    eventos = []
    for r in recs:
        c = r.caso
        eventos.append((c.get("creado", ""), r, c.get("creado_por_nombre", ""), "Caso registrado"
                        + (f" y derivado a {c.get('lider_nombre')}" if c.get("lider_nombre") and c.get("lider") != c.get("creado_por") else "")))
        for b in r.bitacora or []:
            eventos.append((b.get("fecha", ""), r, b.get("por_nombre", ""), b.get("texto", "")))
        for a in c.get("alertas") or []:
            eventos.append((a.get("fecha", ""), r, "Enaap", {"por_vencer": "Alerta: por vencer", "vencido": "Alerta: vencido"}
                            .get(a.get("nivel"), f"Alerta: {a.get('nivel')}")))
        if c.get("escalado_ejecutivo"):
            eventos.append((c["escalado_ejecutivo"], r, "Enaap", "Escalado al ejecutivo (vencido)"))
    for f, r, quien, texto in sorted(eventos, key=lambda e: e[0]):
        wb2.append([_f(f), r.titulo, r.caso.get("tipo", ""), r.caso.get("numero", ""), quien, texto])
        wb2.cell(row=wb2.max_row, column=1).number_format = "dd/mm/yyyy hh:mm"
    wb2.freeze_panes = "A2"
    # resumen por tipo
    wb3 = wb.create_sheet("Resumen")
    res = CA.resumen({"x": recs})
    todos_res = sorted({k for x in res["por_tipo"].values() for k in x.get("resultados", {})})
    wb3.append(["Tipo", "Abiertos", "Vencidos (abiertos)", "Cerrados", "Cerrados a tiempo", "% a tiempo"] + todos_res)
    for cel in wb3[1]:
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = PatternFill("solid", fgColor="188A5C")
    for t, x in sorted(res["por_tipo"].items()):
        wb3.append([t, x["abiertos"], x["vencidos"], x["cerrados"], x["a_tiempo"],
                    round(100 * x["a_tiempo"] / x["cerrados"]) if x["cerrados"] else None]
                   + [x.get("resultados", {}).get(k, 0) for k in todos_res])
    for c, w in zip("ABCDEF", (24, 10, 18, 10, 16, 10)):
        wb3.column_dimensions[c].width = w
    final = Path(ruta)
    if final.suffix.lower() != ".xlsx":
        final = final.with_suffix(".xlsx")
    wb.save(final)
    return str(final)


def html_reporte(recs: list, titulo: str) -> str:
    res = CA.resumen({"x": recs})
    pct = f"{res['pct_a_tiempo']}%" if res["pct_a_tiempo"] is not None else "—"
    color = {"vencido": "#C0433C", "por vencer": "#C6821E", "cerrado": "#188A5C", "en plazo": "#3E7CB1"}
    filas = []
    for r in recs[:400]:
        f = fila(r)
        est = f[10]
        filas.append("<tr>" + "".join(f"<td style='padding:2px 4px;border-bottom:1px solid #E3ECE6'>{x}</td>" for x in [
            html.escape(f[0]), html.escape(f[1]), html.escape(f[2][:22]), html.escape(f[3][:60]), html.escape(f[4][:18]),
            html.escape(f[5][:18]), f"{f[6]:%d/%m %H:%M}" if f[6] else "", f"{f[7]:%d/%m %H:%M}" if f[7] else "",
            f"{f[9]:%d/%m %H:%M}" if f[9] else "", f"<b style='color:{color.get(est, '#16301F')}'>{est}</b>",
            html.escape(f[11]), f[12], f[15] or "", "🔁" if f[17] else ""]) + "</tr>")
    cab = "".join(f"<th style='background:#188A5C;color:white;padding:3px;text-align:left'>{x}</th>" for x in
                  ["Tipo", "N°", "Cliente", "Título", "Agente", "Líder", "Creado", "Vence", "Cerrado", "Estado",
                   "Resultado", "A tiempo", "Días alerta", ""])
    tipos = "".join(f"<li>{html.escape(t)}: {x['abiertos']} abiertos · {x['vencidos']} vencidos · {x['cerrados']} cerrados"
                    f" · {round(100 * x['a_tiempo'] / x['cerrados']) if x['cerrados'] else '—'}% a tiempo"
                    + ("".join(f" · {html.escape(k)}: {v}" for k, v in sorted(x.get('resultados', {}).items())))
                    + "</li>"
                    for t, x in sorted(res["por_tipo"].items()))
    return (f"<html><body style='font-family:Arial;font-size:8pt;color:#16301F'>"
            f"<h2 style='color:#0D5A3C;margin:0'>{html.escape(titulo)}</h2>"
            f"<div style='color:#4A7560'>Generado el {datetime.now():%d/%m/%Y %H:%M} · {len(recs)} caso(s)</div>"
            f"<p style='font-size:10pt'><b>{res['abiertos']}</b> abiertos · <b style='color:#C0433C'>{res['vencidos']}"
            f"</b> vencidos · <b>{res['sin_tomar']}</b> sin tomar · <b>{res['cerrados']}</b> cerrados · "
            f"<b>{pct}</b> dentro del plazo</p><ul>{tipos}</ul>"
            f"<table width='100%' cellspacing='0'><tr>{cab}</tr>{''.join(filas)}</table>"
            + ("<p style='color:#6B8577'>(se muestran los primeros 400; el Excel trae todos)</p>" if len(recs) > 400 else "")
            + "<p style='color:#8AA597'>La bitácora completa (comentarios, alertas y escalamientos) está en el Excel.</p>"
            "</body></html>")


def exportar_pdf(recs: list, ruta: str, titulo: str) -> str:
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
    final = Path(ruta)
    if final.suffix.lower() != ".pdf":
        final = final.with_suffix(".pdf")
    w = QPdfWriter(str(final))
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(8, 8, 8, 8),
                                QPageLayout.Millimeter))
    w.setResolution(96)
    doc = QTextDocument()
    doc.setHtml(html_reporte(recs, titulo))
    r = w.pageLayout().paintRectPixels(w.resolution())
    doc.setPageSize(QSizeF(r.width(), r.height()))
    doc.print_(w)
    return str(final)
