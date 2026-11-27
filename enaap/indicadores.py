"""Indicadores del equipo para gerencia: una pagina en PDF con la semana."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta


def datos(nucleo, hoy: date | None = None) -> dict:
    from . import tablero as T
    from . import tendencias as TD
    hoy = hoy or date.today()
    filas = [f for f in T.filas(nucleo.equipo, nucleo.agendas_equipo) if not f.soy_yo]
    ss = {s.usuario: s for s in TD.series(nucleo.equipo)}
    lunes = (hoy - timedelta(days=hoy.weekday())).isoformat()
    personas = []
    for f in filas:
        s = ss.get(f.usuario)
        sem = {x["semana"]: x for x in (s.semanas if s else [])}
        actual = sem.get(lunes, {})
        previa = sem.get((date.fromisoformat(lunes) - timedelta(weeks=1)).isoformat(), {})
        av = next(((u.get("avance") or {}) for u in nucleo.equipo if u["usuario"] == f.usuario), {})
        personas.append({"nombre": f.nombre, "pendientes": len(f.pendientes), "vencidos": f.vencidos,
                         "criticos": f.criticos, "nivel": f.nivel, "cumplimiento": f.cumplimiento,
                         "completadas": actual.get("completados", 0), "completadas_prev": previa.get("completados", 0),
                         "correos": f.correos, "pulso": av.get("pulso", ""), "ausente": f.ausente,
                         "kudos": getattr(nucleo, "reconocimientos_semana", {}).get(f.usuario, 0)})
    cumpl = [p["cumplimiento"] for p in personas if p["cumplimiento"] is not None]
    tot = {"personas": len(personas), "pendientes": sum(p["pendientes"] for p in personas),
           "vencidos": sum(p["vencidos"] for p in personas), "criticos": sum(p["criticos"] for p in personas),
           "completadas": sum(p["completadas"] for p in personas),
           "completadas_prev": sum(p["completadas_prev"] for p in personas),
           "cumplimiento": round(sum(cumpl) / len(cumpl)) if cumpl else None,
           "rojo": [p["nombre"] for p in personas if p["nivel"] == "alta"],
           "ayuda": [p["nombre"] for p in personas if p["pulso"] == "ayuda"]}
    escalados = [r for r in nucleo.asignadas_por_mi() if r.vencido] if hasattr(nucleo, "asignadas_por_mi") else []
    casos = nucleo.resumen_casos(desde=datetime.combine(date.fromisoformat(lunes), datetime.min.time())) \
        if hasattr(nucleo, "resumen_casos") else None
    return {"personas": sorted(personas, key=lambda p: (-p["vencidos"], -p["pendientes"])), "total": tot,
            "escalados": escalados, "casos": casos, "hoy": hoy, "lunes": date.fromisoformat(lunes)}


def html_pagina(d: dict, nombre: str) -> str:
    t = d["total"]
    color = {"alta": "#C0433C", "media": "#C6821E", "ligera": "#188A5C"}
    nivel = {"alta": "Alta", "media": "Media", "ligera": "Ligera"}
    pulso = {"tranquilo": "😌", "a_tope": "😅", "ayuda": "🙋"}

    def tarjeta(titulo, valor, sub="", c="#0D5A3C"):
        return (f"<td style='border:1px solid #D6E3DA;padding:8px;text-align:center'><div style='color:#4A7560;"
                f"font-size:9pt'>{titulo}</div><div style='font-size:20pt;font-weight:bold;color:{c}'>{valor}</div>"
                f"<div style='color:#6B8577;font-size:8pt'>{sub}</div></td>")
    dif = t["completadas"] - t["completadas_prev"]
    tarjetas = "".join([
        tarjeta("Personas", t["personas"]),
        tarjeta("Completadas (semana)", t["completadas"], f"{'+' if dif >= 0 else ''}{dif} vs semana anterior"),
        tarjeta("Pendientes", t["pendientes"], f"{t['criticos']} críticas"),
        tarjeta("Vencidas", t["vencidos"], "", "#C0433C" if t["vencidos"] else "#0D5A3C"),
        tarjeta("Meta cumplida (7 días)", f"{t['cumplimiento']}%" if t["cumplimiento"] is not None else "—")])
    filas = []
    for p in d["personas"]:
        filas.append(
            "<tr>" + "".join(f"<td style='padding:4px 6px;border-bottom:1px solid #E3ECE6'>{x}</td>" for x in [
                html.escape(p["nombre"]) + (" (ausente)" if p["ausente"] else "") + (f" {pulso[p['pulso']]}" if p["pulso"] in pulso else ""),
                f"<b style='color:{color[p['nivel']]}'>{nivel[p['nivel']]}</b>", p["pendientes"],
                f"<b style='color:#C0433C'>{p['vencidos']}</b>" if p["vencidos"] else "0", p["criticos"],
                p["completadas"], f"{round(p['cumplimiento'])}%" if p["cumplimiento"] is not None else "—",
                "—" if p["correos"] is None else p["correos"], f"👏{p['kudos']}" if p["kudos"] else ""]) + "</tr>")
    cab = "".join(f"<th style='background:#188A5C;color:white;padding:5px;text-align:left'>{x}</th>" for x in
                  ["Persona", "Carga", "Pend.", "Venc.", "Crít.", "Hechas sem.", "Meta 7 d", "Correos", ""])
    alertas = []
    if t["rojo"]:
        alertas.append(f"🔴 Carga alta: {html.escape(', '.join(t['rojo']))}")
    if t["ayuda"]:
        alertas.append(f"🙋 Pidieron ayuda hoy: {html.escape(', '.join(t['ayuda']))}")
    for r in d["escalados"][:5]:
        alertas.append(f"⚠ Vencida y abierta: «{html.escape(r.titulo[:70])}» ({html.escape(r.asignado_a_nombre or r.asignado_a)})")
    return (f"<html><body style='font-family:Arial;font-size:10pt;color:#16301F'>"
            f"<h2 style='color:#0D5A3C;margin:0'>Indicadores del equipo · semana del {d['lunes']:%d/%m/%Y}</h2>"
            f"<div style='color:#4A7560'>{html.escape(nombre)} · al {datetime.now():%d/%m/%Y %H:%M}</div><br>"
            f"<table width='100%' cellspacing='4'><tr>{tarjetas}</tr></table><br>"
            + (f"<div style='background:#FBF0DA;padding:6px'>{'<br>'.join(alertas)}</div><br>" if alertas else "")
            + _casos_html(d.get("casos"))
            + f"<table width='100%' cellspacing='0'><tr>{cab}</tr>{''.join(filas)}</table>"
            f"<p style='color:#8AA597;font-size:8pt'>Fuente: Agente Enaap (carpeta compartida del equipo). Carga = pendientes "
            f"+ vencidas y críticas (doble) + correos y enviados sin respuesta (mitad).</p></body></html>")


def _casos_html(rc: dict | None) -> str:
    if not rc or not (rc["abiertos"] or rc["cerrados"]):
        return ""
    filas = "".join(
        f"<tr><td style='padding:3px 6px'>{html.escape(t)}</td><td align='center'>{x['abiertos']}</td>"
        f"<td align='center' style='color:#C0433C'>{x['vencidos'] or ''}</td><td align='center'>{x['cerrados']}</td>"
        f"<td align='center'>{round(100 * x['a_tiempo'] / x['cerrados']) if x['cerrados'] else '—'}%</td></tr>"
        for t, x in sorted(rc["por_tipo"].items()))
    cab = "".join(f"<th style='background:#3E7CB1;color:white;padding:4px'>{x}</th>"
                  for x in ["Tipo de caso", "Abiertos", "Vencidos", "Cerrados (semana)", "A tiempo"])
    pct = f"{rc['pct_a_tiempo']}%" if rc["pct_a_tiempo"] is not None else "—"
    return (f"<p><b style='color:#0D5A3C'>Casos:</b> {rc['abiertos']} abiertos · {rc['vencidos']} vencidos · "
            f"{rc['sin_tomar']} sin tomar · {rc['cerrados']} cerrados esta semana · <b>{pct} dentro del plazo</b></p>"
            f"<table cellspacing='0' width='70%'><tr>{cab}</tr>{filas}</table><br>")


def exportar(d: dict, nombre: str, ruta: str) -> str:
    from pathlib import Path

    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
    final = Path(ruta)
    if final.suffix.lower() != ".pdf":
        final = final.with_suffix(".pdf")
    w = QPdfWriter(str(final))
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(10, 10, 10, 10),
                                QPageLayout.Millimeter))
    w.setResolution(96)
    doc = QTextDocument()
    doc.setHtml(html_pagina(d, nombre))
    r = w.pageLayout().paintRectPixels(w.resolution())
    doc.setPageSize(QSizeF(r.width(), r.height()))
    doc.print_(w)
    return str(final)
