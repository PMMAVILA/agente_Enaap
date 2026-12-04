"""Exportar la lista de correos (filtrada o no) a Excel (.xlsx)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .models import NOMBRE_PRIORIDAD, Correo

COLOR_ENCABEZADO = "188A5C"     # jade
COLOR_PRIORIDAD = {"critica": "C0433C", "alta": "C6821E", "media": "188A5C", "baja": "8AA898"}
COLUMNAS = [("Prioridad", 11), ("Puntaje", 9), ("Asunto", 60), ("De", 34), ("Cuenta", 28),
            ("Recibido", 17), ("Horas esperando", 15), ("Estado", 11), ("Convocatoria", 13),
            ("Motivo", 45)]


def exportar_correos(correos: list[Correo], ruta: str | Path, atendidos: set,
                     descripcion: str = "", conversacion: dict | None = None) -> Path:
    """conversacion: id de correo -> etiqueta de su conversacion («3 (4 correos)») para agruparlos."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Correos"
    ws.append([f"Agente Enaap · correos exportados el {datetime.now():%d/%m/%Y %H:%M}"
               + (f" · {descripcion}" if descripcion else "")])
    ws["A1"].font = Font(bold=True, size=12, color="0D5A3C")
    ws.append([])
    columnas = COLUMNAS + ([("Conversación", 16)] if conversacion else [])
    ws.append([c for c, _ in columnas])
    fila_enc = 3
    for col, (_, ancho) in enumerate(columnas, start=1):
        celda = ws.cell(row=fila_enc, column=col)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor=COLOR_ENCABEZADO)
        celda.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(col)].width = ancho

    for c in correos:
        estado = "atendido" if c.id in atendidos else ("leído" if c.leido else "sin leer")
        ws.append([NOMBRE_PRIORIDAD.get(c.prioridad, c.prioridad), c.puntaje, c.asunto, c.remitente,
                   c.cuenta, c.recibido, round(c.horas_espera, 1), estado,
                   "Sí" if c.es_convocatoria else "", c.motivo]
                  + ([conversacion.get(c.id, "")] if conversacion else []))
        r = ws.max_row
        ws.cell(row=r, column=1).font = Font(bold=True, color=COLOR_PRIORIDAD.get(c.prioridad, "000000"))
        ws.cell(row=r, column=6).number_format = "dd/mm/yyyy hh:mm"
        if not c.leido:
            ws.cell(row=r, column=3).font = Font(bold=True)

    ultima = get_column_letter(len(columnas))
    ws.auto_filter.ref = f"A{fila_enc}:{ultima}{max(fila_enc, ws.max_row)}"   # filtros de Excel
    ws.freeze_panes = f"A{fila_enc + 1}"

    ruta = Path(ruta)
    if ruta.suffix.lower() != ".xlsx":
        ruta = ruta.with_suffix(".xlsx")
    wb.save(ruta)
    return ruta
