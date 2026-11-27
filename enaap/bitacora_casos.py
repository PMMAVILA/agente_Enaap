"""Reporte (bitacora) de casos en Excel y PDF: solo para lideres autorizados."""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from . import casos as CA
from .models import parse_iso

COLUMNAS = [("Tipo", 18), ("N° caso", 12), ("Cliente", 22), ("Título", 46), ("Agente", 20), ("Líder", 20),
            ("Creado", 16), ("Vence", 16), ("Tomado", 16), ("Cerrado", 16), ("Estado", 12), ("Resultado", 12), ("Motivo", 20), ("A tiempo", 9),
            ("Informó al cliente", 10), ("Alertas", 8), ("Días con alerta", 9), ("Escalado al ejecutivo", 16),
            ("Rellamada", 10), ("Reasignaciones", 9), ("Detalle de reasignaciones", 46),
            ("Sin líder: aviso al ejecutivo", 16), ("Nota de cierre", 40)]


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
            _f(c.get("cerrado")), estado, c.get("resultado", ""), c.get("motivo", ""), a_tiempo, ("Sí" if c.get("informado") else "No") if c.get("cerrado") else "",
            len(c.get("alertas") or []), len(c.get("dias_alerta") or []),
            _f(c.get("escalado_ejecutivo")), "Sí" if c.get("rellamada_de") else "",
            len(c.get("reasignaciones") or []),
            " | ".join(f"{(x.get('fecha') or '')[8:10]}/{(x.get('fecha') or '')[5:7]} {(x.get('fecha') or '')[11:16]} "
                       f"{x.get('de', '')} → {x.get('a', '')} ({x.get('por', '')}: {x.get('motivo', '')})"
                       for x in c.get("reasignaciones") or []),
            _f(c.get("sin_lider_avisado")), c.get("nota_cierre", "")]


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
        for col in (7, 8, 9, 10, 18, 22):
            ws.cell(row=n, column=col).number_format = "dd/mm/yyyy hh:mm"
        if ws.cell(row=n, column=11).value == "vencido" or ws.cell(row=n, column=14).value == "No":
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
        reasig = c.get("reasignaciones") or []
        primero = reasig[0].get("de") if reasig else c.get("lider_nombre")
        eventos.append((c.get("creado", ""), r, c.get("creado_por_nombre", ""), "Caso registrado"
                        + (f" y derivado a {primero}" if primero and c.get("lider") != c.get("creado_por") else "")))
        for b in r.bitacora or []:
            eventos.append((b.get("fecha", ""), r, b.get("por_nombre", ""), b.get("texto", "")))
        for a in c.get("alertas") or []:
            eventos.append((a.get("fecha", ""), r, "Enaap", {"por_vencer": "Alerta: por vencer", "vencido": "Alerta: vencido"}
                            .get(a.get("nivel"), f"Alerta: {a.get('nivel')}")))
        if c.get("escalado_ejecutivo"):
            eventos.append((c["escalado_ejecutivo"], r, "Enaap", "Escalado al ejecutivo (vencido)"))
        textos_bit = {b.get("texto", "") for b in r.bitacora or []}
        fechas_bit = {(b.get("fecha", "")[:16]) for b in r.bitacora or []
                      if b.get("texto", "").startswith(("Reasignó", "Cobertura"))}
        for x in reasig:
            if (x.get("fecha", "")[:16]) in fechas_bit:       # ya esta en la bitacora
                continue
            eventos.append((x.get("fecha", ""), r, x.get("por", ""),
                            f"Reasignado de {x.get('de', '')} a {x.get('a', '')} ({x.get('motivo', '')})"))
        if c.get("sin_lider_avisado") and not any(t.startswith("Sin líder") for t in textos_bit):
            eventos.append((c["sin_lider_avisado"], r, "Enaap", "Sin líder disponible: se avisó al ejecutivo"))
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
    m = CA.metricas(recs)

    def hoja(nombre, cab, filas, anchos):
        w = wb.create_sheet(nombre)
        w.append(cab)
        for cel in w[1]:
            cel.font = Font(bold=True, color="FFFFFF")
            cel.fill = PatternFill("solid", fgColor="188A5C")
        for f_ in filas:
            w.append(f_)
        for i_, an in enumerate(anchos, start=1):
            w.column_dimensions[get_column_letter(i_)].width = an
    hoja("Líderes", ["Líder", "Casos", "Tomados", "Mediana hasta tomar (min)", "Promedio hasta tomar (min)",
                     "Vencidos", "Cerrados", "Cerrados a tiempo", "% retención (cancelaciones)"],
         [[k, v["casos"], v["tomados"], v["mediana_tomar"], v["promedio_tomar"], v["vencidos"], v["cerrados"],
           v["a_tiempo"], v["pct_retencion"]] for k, v in sorted(m["lideres"].items())],
         (24, 8, 9, 14, 14, 9, 9, 12, 14))
    hoja("Motivos", ["Tipo", "Resultado", "Motivo", "Casos"],
         [[t, r_, mo, n_] for (t, r_), d in sorted(m["motivos"].items()) for mo, n_ in sorted(d.items(), key=lambda x: -x[1])],
         (24, 14, 34, 8))
    hoja("Retención", ["Agente", "Cancelaciones", "Retenidas", "Ingresadas", "% retención"],
         [[k, v["retenidos"] + v["ingresados"], v["retenidos"], v["ingresados"], v["pct_retencion"]]
          for k, v in sorted(m["agentes"].items()) if v["retenidos"] + v["ingresados"]],
         (24, 14, 10, 10, 12))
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
            html.escape(f[11]) + (f" · {html.escape(f[12])}" if f[12] else ""), f[13], f[16] or "",
            (f"↪{f[19]}" if f[19] else "") + (" ⚠" if f[21] else "") + (" 🔁" if f[18] else "")]) + "</tr>")
    cab = "".join(f"<th style='background:#188A5C;color:white;padding:3px;text-align:left'>{x}</th>" for x in
                  ["Tipo", "N°", "Cliente", "Título", "Agente", "Líder", "Creado", "Vence", "Cerrado", "Estado",
                   "Resultado / motivo", "A tiempo", "Días alerta", ""])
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
            + _metricas_html(recs)
            + "<p style='color:#6B8577'>↪N = reasignado N veces · ⚠ = sin líder disponible, se avisó al ejecutivo · "
              "🔁 = rellamada</p>"
            + "<p style='color:#8AA597'>La bitácora completa (comentarios, alertas y escalamientos) está en el Excel.</p>"
            "</body></html>")


def _metricas_html(recs: list) -> str:
    m = CA.metricas(recs)
    partes = []
    if m["retencion"]["pct"] is not None:
        r = m["retencion"]
        partes.append(f"<b>Retención de cancelaciones:</b> {r['pct']}% ({r['retenidos']} retenidas, {r['ingresados']} ingresadas)")
    filas = "".join(f"<tr><td>{html.escape(k)}</td><td align='center'>{v['casos']}</td><td align='center'>"
                    f"{'' if v['mediana_tomar'] is None else v['mediana_tomar']}</td><td align='center'>{v['vencidos']}</td>"
                    f"<td align='center'>{'' if v['pct_retencion'] is None else str(v['pct_retencion']) + '%'}</td></tr>"
                    for k, v in sorted(m["lideres"].items()))
    tabla = ("<table cellspacing='0' cellpadding='3'><tr><th align='left'>Líder</th><th>Casos</th>"
             "<th>Mediana hasta tomar (min)</th><th>Vencidos</th><th>% retención</th></tr>" + filas + "</table>") if filas else ""
    top = sorted(((n_, mo, k) for k, d in m["motivos"].items() for mo, n_ in d.items()), reverse=True)[:8]
    mot = "".join(f"<li>{html.escape(mo)} — {html.escape(k[0])} / {html.escape(k[1])}: {n_}</li>" for n_, mo, k in top)
    return ("<h3 style='color:#0D5A3C'>Líderes, retención y motivos</h3>" + "<br>".join(partes) + tabla
            + (f"<p><b>Motivos más frecuentes</b></p><ul>{mot}</ul>" if mot else "")) if (partes or tabla or mot) else ""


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
