"""
Reporte semanal en Excel: tu semana (logros por dia, concentracion, racha) y, para supervisor y
ejecutivo, el equipo (carga, vencidos, correos, enviados sin respuesta), las actas de la semana
con el estado de sus tareas y los avisos enviados con quien los leyo.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

JADE, JADE_OSC = "188A5C", "0D5A3C"
NIVEL_COLOR = {"ligera": "188A5C", "media": "C6821E", "alta": "C0433C"}
DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def lunes_de(d: date) -> date:
    return d - timedelta(days=d.weekday())


def nombre_archivo(hoy: date | None = None) -> str:
    hoy = hoy or date.today()
    anio, semana, _ = hoy.isocalendar()
    return f"Enaap_reporte_{anio}-S{semana:02d}.xlsx"


def generar(nucleo, ruta: str | Path, hoy: date | None = None) -> Path:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    from . import tablero as T
    from .acta import estado_tareas

    hoy = hoy or date.today()
    lunes = lunes_de(hoy)
    cfg, h = nucleo.cfg, nucleo.historial
    wb = Workbook()

    def hoja(titulo: str, encabezados: list[tuple[str, int]], primera=False):
        ws = wb.active if primera else wb.create_sheet()
        ws.title = titulo
        ws.append([f"Agente Enaap · {titulo} · semana del {lunes:%d/%m} al {lunes + timedelta(days=6):%d/%m/%Y}"])
        ws["A1"].font = Font(bold=True, size=12, color=JADE_OSC)
        ws.append([f"{cfg.nombre_visible} · generado el {datetime.now():%d/%m/%Y %H:%M}"])
        ws["A2"].font = Font(color="4A7560")
        ws.append([])
        ws.append([e for e, _ in encabezados])
        for col, (_, ancho) in enumerate(encabezados, start=1):
            c = ws.cell(row=4, column=col)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=JADE)
            c.alignment = Alignment(vertical="center", horizontal="center")
            ws.column_dimensions[get_column_letter(col)].width = ancho
        ws.freeze_panes = "A5"
        return ws

    # ---------------------------------------------------------------- mi semana
    ws = hoja("Mi semana", [("Día", 12), ("Tareas hechas", 14), ("Correos atendidos", 18), ("Total", 10),
                            ("Meta", 8), ("¿Cumplida?", 12), ("Pendientes al cierre", 20), ("Vencidos", 10)], True)
    serie = {x["fecha"]: x for x in h.serie(14)}
    for i in range(7):
        d = lunes + timedelta(days=i)
        x = serie.get(d, {"completados": 0, "correos": 0, "logros": 0, "pendientes": None, "vencidos": 0,
                          "cumplido": None})
        cumplido = {True: "Sí", False: "No", None: "—"}[x["cumplido"]] if d <= hoy else ""
        ws.append([f"{DIAS[i]} {d:%d/%m}", x["completados"], x["correos"], x["logros"], h.meta, cumplido,
                   x["pendientes"] if x["pendientes"] is not None else "", x["vencidos"] or ""])
        if cumplido == "Sí":
            ws.cell(row=ws.max_row, column=6).font = Font(bold=True, color=JADE)
        elif cumplido == "No":
            ws.cell(row=ws.max_row, column=6).font = Font(bold=True, color="C0433C")
    fin = ws.max_row
    ws.append(["Total", f"=SUM(B5:B{fin})", f"=SUM(C5:C{fin})", f"=SUM(D5:D{fin})"])
    for c in range(1, 5):
        ws.cell(row=ws.max_row, column=c).font = Font(bold=True)
    foco = sum(int(h.dias.get((lunes + timedelta(days=i)).isoformat(), {}).get("foco_min", 0)) for i in range(7))
    ws.append([])
    for etiqueta, valor in (("Racha actual", f"{h.racha()} días"), ("Mejor racha", f"{h.mejor_racha()} días"),
                            ("Días con meta cumplida (7 días)", f"{h.cumplimiento(7) or 0}%"),
                            ("Tiempo concentrado", f"{foco // 60} h {foco % 60} min"),
                            ("Correos enviados sin respuesta", len(getattr(nucleo, "seguimientos", []))),
                            ("Pendientes ahora", sum(1 for r in nucleo.recordatorios() if r.pendiente))):
        ws.append([etiqueta, valor])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    graf = BarChart()
    graf.type, graf.style, graf.height, graf.width = "col", 10, 7, 16
    graf.title = "Logros por día"
    graf.add_data(Reference(ws, min_col=2, max_col=3, min_row=4, max_row=fin), titles_from_data=True)
    graf.set_categories(Reference(ws, min_col=1, min_row=5, max_row=fin))
    graf.grouping, graf.overlap = "stacked", 100
    ws.add_chart(graf, "J4")

    # ---------------------------------------------------------------- equipo
    if cfg.permisos["ver_agenda_de"]:
        ws = hoja("Equipo", [("Persona", 26), ("Perfil", 12), ("Carga", 10), ("Nivel", 10), ("Pendientes", 12),
                             ("Vencidos", 10), ("Críticos", 10), ("Correos", 10), ("Sin respuesta", 14),
                             ("Racha", 8), ("Meta 7 días", 12), ("Concentrado hoy", 16), ("Última conexión", 18)])
        filas = T.filas(nucleo.equipo, nucleo.agendas_equipo)
        for f in filas:
            ws.append([f.nombre, f.perfil, round(f.carga, 1), f.nivel.capitalize(), len(f.pendientes), f.vencidos,
                       f.criticos, "" if f.correos is None else f.correos, f.sin_respuesta, f.racha,
                       "" if f.cumplimiento is None else f"{round(f.cumplimiento)}%", f"{f.foco_min} min", f.estado])
            r = ws.max_row
            ws.cell(row=r, column=4).font = Font(bold=True, color=NIVEL_COLOR[f.nivel])
            if f.vencidos:
                ws.cell(row=r, column=6).font = Font(bold=True, color="C0433C")
        if not filas:
            ws.append(["(sin datos del equipo: revisa la carpeta compartida)"])
        ws.append([])
        ws.append(["Totales", "", "", "", sum(len(f.pendientes) for f in filas), sum(f.vencidos for f in filas),
                   sum(f.criticos for f in filas), sum(f.correos or 0 for f in filas),
                   sum(f.sin_respuesta for f in filas)])
        for c in range(1, 10):
            ws.cell(row=ws.max_row, column=c).font = Font(bold=True)

    # ---------------------------------------------------------------- actas
    ws = hoja("Actas", [("Fecha", 16), ("Reunión", 40), ("Acuerdos", 10), ("Tareas", 8), ("Cumplidas", 10),
                        ("Pendientes", 11), ("Tareas pendientes", 70)])
    desde = datetime.combine(lunes, datetime.min.time())
    actas = nucleo.indice_actas().de_la_semana(desde)
    for a in actas:
        tareas = estado_tareas(a, nucleo.agenda.mis_recordatorios(), nucleo.agendas_equipo)
        abiertas = [t for t in tareas if t["estado"] != "hecha"]
        ws.append([datetime.fromisoformat(a["inicio"]), a["titulo"], a.get("acuerdos", 0), len(tareas),
                   len(tareas) - len(abiertas), len(abiertas),
                   "; ".join(f"{t['titulo']} ({t.get('responsable_nombre', '')})" for t in abiertas)])
        ws.cell(row=ws.max_row, column=1).number_format = "dd/mm/yyyy hh:mm"
        if abiertas:
            ws.cell(row=ws.max_row, column=6).font = Font(bold=True, color="C6821E")
    if not actas:
        ws.append(["", "(no se registraron actas esta semana)"])

    # ---------------------------------------------------------------- avisos
    enviados = [a for a in getattr(nucleo, "avisos_enviados", []) if a.get("creado", "") >= desde.isoformat()]
    if cfg.permisos["ver_agenda_de"]:
        ws = hoja("Avisos", [("Enviado", 16), ("Aviso", 60), ("Para", 26), ("Urgente", 9), ("Leyeron", 9),
                             ("Quiénes", 50)])
        total = len(nucleo.equipo)
        for a in enviados:
            leidos = a.get("leidos", [])
            para = "todo el equipo" if "*" in a.get("para", []) else ", ".join(a.get("para", []))
            n_dest = total if "*" in a.get("para", []) else len(a.get("para", []))
            ws.append([datetime.fromisoformat(a["creado"]), a["texto"], para, "Sí" if a.get("urgente") else "",
                       f"{len(leidos)}/{n_dest}", ", ".join(x.get("nombre", "") for x in leidos)])
            ws.cell(row=ws.max_row, column=1).number_format = "dd/mm/yyyy hh:mm"
        if not enviados:
            ws.append(["", "(no enviaste avisos esta semana)"])

    # ---------------------------------------------------------------- objetivos de la semana
    if hasattr(nucleo, "objetivos"):
        from .objetivos import avance
        objs = nucleo.objetivos().de(lunes.isoformat())
        if objs:
            ws = hoja("Objetivos", [("Objetivo", 60), ("Avance", 10), ("Tareas", 10), ("Logrado", 10)])
            recs = nucleo.agenda.mis_recordatorios()
            for o in objs:
                h_, t_, pct = avance(o, recs)
                ws.append([o["texto"], f"{int(pct)}%", f"{h_}/{t_}", "Sí" if pct >= 100 else ""])

    ruta = Path(ruta)
    if ruta.suffix.lower() != ".xlsx":
        ruta = ruta.with_suffix(".xlsx")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    wb.save(ruta)
    return ruta
