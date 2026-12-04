"""Registro de jornada (privado): primera y ultima actividad de cada dia, con resumen mensual."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path


class Jornada:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        try:
            self.dias: dict[str, dict] = json.loads(self.ruta.read_text(encoding="utf-8"))
        except Exception:
            self.dias = {}
        self._escrito = datetime.min

    def actividad(self, momento: datetime, forzar_guardado: bool = False) -> None:
        k = momento.date().isoformat()
        hm = momento.strftime("%H:%M")
        d = self.dias.setdefault(k, {"entrada": hm, "salida": hm})
        if hm < d["entrada"]:
            d["entrada"] = hm
        if hm > d["salida"]:
            d["salida"] = hm
        if forzar_guardado or momento - self._escrito > timedelta(minutes=5):
            self.guardar()
            self._escrito = momento

    def guardar(self) -> None:
        limite = (date.today() - timedelta(days=400)).isoformat()
        self.dias = {k: v for k, v in self.dias.items() if k >= limite}
        try:
            self.ruta.write_text(json.dumps(self.dias, indent=0), encoding="utf-8")
        except OSError:
            pass

    def mes(self, anio: int, mes: int, almuerzo_min: int = 60) -> list[dict]:
        out = []
        d = date(anio, mes, 1)
        while d.month == mes:
            x = self.dias.get(d.isoformat())
            if x:
                e, s = datetime.strptime(x["entrada"], "%H:%M"), datetime.strptime(x["salida"], "%H:%M")
                bruto = max(0, int((s - e).total_seconds() // 60))
                neto = max(0, bruto - (almuerzo_min if bruto > 5 * 60 else 0))
                out.append({"fecha": d, "entrada": x["entrada"], "salida": x["salida"], "minutos": neto})
            d += timedelta(days=1)
        return out


def horas(m: int) -> str:
    return f"{m // 60} h {m % 60:02d}"


def exportar(filas: list[dict], ruta: str, titulo: str) -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Jornada"
    ws.append([titulo])
    ws["A1"].font = Font(bold=True, size=12, color="0D5A3C")
    ws.append(["Aproximado: primera y última actividad de teclado/mouse en el equipo, menos el almuerzo."])
    ws.append([])
    ws.append(["Fecha", "Día", "Entrada", "Salida", "Horas"])
    for c in ws[4]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="188A5C")
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    for f in filas:
        ws.append([f["fecha"], dias[f["fecha"].weekday()], f["entrada"], f["salida"], round(f["minutos"] / 60, 2)])
        ws.cell(row=ws.max_row, column=1).number_format = "dd/mm/yyyy"
    ws.append([])
    ws.append(["Total", "", "", "", round(sum(f["minutos"] for f in filas) / 60, 2)])
    ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    for col, w in zip("ABCDE", (12, 12, 10, 10, 10)):
        ws.column_dimensions[col].width = w
    final = Path(ruta)
    if final.suffix.lower() != ".xlsx":
        final = final.with_suffix(".xlsx")
    wb.save(final)
    return str(final)
