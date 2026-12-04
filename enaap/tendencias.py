"""Tendencias del equipo: ultimas semanas por persona (completadas, correos, vencidos, cumplimiento)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

METRICAS = {"completados": ("Tareas completadas", True), "correos": ("Correos atendidos", True),
            "vencidos": ("Vencidos al cierre de la semana", False), "cumplimiento": ("Cumplimiento de la meta (%)", True)}


@dataclass
class Serie:
    usuario: str
    nombre: str
    soy_yo: bool
    semanas: list = field(default_factory=list)     # [{"semana", "completados", ...}]

    def valores(self, metrica: str) -> list:
        return [s.get(metrica) for s in self.semanas]


def series(usuarios: list[dict], yo: dict | None = None) -> list[Serie]:
    out = [Serie(u["usuario"], u.get("nombre") or u["usuario"], False, list((u.get("avance") or {}).get("semanas") or []))
           for u in usuarios]
    if yo:
        out.append(Serie(yo["usuario"], yo["nombre"], True, list(yo.get("semanas") or [])))
    return [s for s in out if s.semanas]


def semanas_comunes(ss: list[Serie]) -> list[str]:
    return sorted({x["semana"] for s in ss for x in s.semanas})[-8:]


def alinear(s: Serie, semanas: list[str], metrica: str) -> list:
    por = {x["semana"]: x.get(metrica) for x in s.semanas}
    return [por.get(k) for k in semanas]


def tendencia(vals: list, sube_es_bueno: bool = True) -> tuple[str, str]:
    """(flecha, tono) comparando la ultima semana con el promedio de las 3 anteriores."""
    xs = [v for v in vals if v is not None]
    if len(xs) < 2:
        return "", "neutro"
    ult, prev = xs[-1], xs[-4:-1] or xs[:-1]
    prom = sum(prev) / len(prev)
    if prom == 0 and ult == 0:
        return "→", "neutro"
    cambio = (ult - prom) / (abs(prom) or 1)
    if abs(cambio) < 0.1:
        return "→", "neutro"
    sube = cambio > 0
    return ("↑" if sube else "↓"), ("bueno" if sube == sube_es_bueno else "malo")


def etiqueta_semana(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%d/%m}"


def exportar(ss: list[Serie], ruta: str, nombre: str = "") -> str:
    from pathlib import Path

    from openpyxl import Workbook
    from openpyxl.chart import LineChart, Reference
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    wb.remove(wb.active)
    semanas = semanas_comunes(ss)
    for clave, (titulo, _) in METRICAS.items():
        ws = wb.create_sheet(titulo[:28])
        ws.append([f"Agente Enaap · {titulo}" + (f" · {nombre}" if nombre else "")])
        ws["A1"].font = Font(bold=True, size=12, color="0D5A3C")
        ws.append([])
        ws.append(["Persona"] + [f"Sem. {etiqueta_semana(k)}" for k in semanas])
        for c in ws[3]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="188A5C")
        for s in ss:
            ws.append([s.nombre + (" (yo)" if s.soy_yo else "")] + alinear(s, semanas, clave))
        ws.column_dimensions["A"].width = 28
        if ss and semanas:
            ch = LineChart()
            ch.title, ch.height, ch.width = titulo, 8, 18
            datos = Reference(ws, min_col=1, max_col=1 + len(semanas), min_row=4, max_row=3 + len(ss))
            ch.add_data(datos, from_rows=True, titles_from_data=True)
            ch.set_categories(Reference(ws, min_col=2, max_col=1 + len(semanas), min_row=3))
            ws.add_chart(ch, f"A{len(ss) + 6}")
    final = Path(ruta)
    if final.suffix.lower() != ".xlsx":
        final = final.with_suffix(".xlsx")
    wb.save(final)
    return str(final)
