"""Mi tiempo por proyecto: en que se fue la semana segun el cronometro y las reuniones."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from .models import parse_iso


def semana(d: date | None = None) -> tuple[date, date]:
    d = d or date.today()
    lunes = d - timedelta(days=d.weekday())
    return lunes, lunes + timedelta(days=6)


def calcular(recs: list, reuniones: list[dict], desde: date, hasta: date) -> dict:
    """{"proyectos": [(nombre, seg)], "tareas": [(titulo, proyecto, seg)], "reuniones_seg", "total_seg"}.
    Cuenta las tareas trabajadas en el periodo (terminadas en el, o en curso)."""
    por: dict[str, int] = {}
    tareas = []
    ini, fin = datetime.combine(desde, datetime.min.time()), datetime.combine(hasta, datetime.max.time())
    for r in recs:
        seg = r.segundos_trabajados
        if seg < 60 or r.es_reunion:
            continue
        hecho = parse_iso(r.hecho_en)
        if hecho and not (ini <= hecho <= fin):
            continue
        if not hecho and not r.pendiente:
            continue
        p = r.proyecto or "Sin proyecto"
        por[p] = por.get(p, 0) + seg
        tareas.append((r.titulo, p, seg))
    reu = 0
    for x in reuniones:
        a, b = x.get("inicio"), x.get("fin") or (x["inicio"] + timedelta(hours=1) if x.get("inicio") else None)
        if a and b and ini <= a <= fin and b > a:
            reu += int((min(b, a + timedelta(hours=8)) - a).total_seconds())
    if reu:
        por["Reuniones"] = por.get("Reuniones", 0) + reu
    return {"proyectos": sorted(por.items(), key=lambda kv: -kv[1]),
            "tareas": sorted(tareas, key=lambda t: -t[2])[:15],
            "reuniones_seg": reu, "total_seg": sum(por.values())}


def exportar(datos: dict, ruta: str, desde: date, hasta: date, nombre: str = "") -> str:
    from pathlib import Path

    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Por proyecto"
    ws.append([f"Agente Enaap · mi tiempo del {desde:%d/%m} al {hasta:%d/%m/%Y}" + (f" · {nombre}" if nombre else "")])
    ws["A1"].font = Font(bold=True, size=12, color="0D5A3C")
    ws.append([])
    ws.append(["Proyecto", "Horas", "%"])
    for c in ws[3]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="188A5C")
    total = datos["total_seg"] or 1
    for p, s in datos["proyectos"]:
        ws.append([p, round(s / 3600, 2), round(100 * s / total)])
    ws.column_dimensions["A"].width = 34
    if datos["proyectos"]:
        ch = BarChart()
        ch.type, ch.title, ch.height, ch.width = "bar", "Horas por proyecto", 7, 16
        ch.add_data(Reference(ws, min_col=2, min_row=3, max_row=3 + len(datos["proyectos"])), titles_from_data=True)
        ch.set_categories(Reference(ws, min_col=1, min_row=4, max_row=3 + len(datos["proyectos"])))
        ws.add_chart(ch, "E3")
    ws2 = wb.create_sheet("Tareas")
    ws2.append(["Tarea", "Proyecto", "Horas"])
    for c in ws2[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="188A5C")
    for t, p, s in datos["tareas"]:
        ws2.append([t, p, round(s / 3600, 2)])
    ws2.column_dimensions["A"].width = 50
    ws2.column_dimensions["B"].width = 24
    final = Path(ruta)
    if final.suffix.lower() != ".xlsx":
        final = final.with_suffix(".xlsx")
    wb.save(final)
    return str(final)
