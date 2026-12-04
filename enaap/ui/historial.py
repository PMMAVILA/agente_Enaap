"""Historial de atendidos: correos atendidos y tareas terminadas, dia por dia, con busqueda y Excel."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QComboBox, QDateEdit, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout)

from ..priority import normalizar
from .estilo import QSS
from .iconos import icono

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _boton(texto, sec=True, ic=None):
    b = QPushButton(f" {texto}" if ic else texto)
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    if ic:
        b.setIcon(icono(ic, "#12704A" if sec else "#FFFFFF", 16))
    return b


def rango(clave: str, hoy: date | None = None) -> tuple[date, date]:
    hoy = hoy or date.today()
    if clave == "ayer":
        return hoy - timedelta(days=1), hoy - timedelta(days=1)
    if clave == "semana":
        return hoy - timedelta(days=hoy.weekday()), hoy
    if clave == "semana_pasada":
        lunes = hoy - timedelta(days=hoy.weekday() + 7)
        return lunes, lunes + timedelta(days=6)
    if clave == "mes":
        return hoy.replace(day=1), hoy
    if clave == "30":
        return hoy - timedelta(days=29), hoy
    return hoy, hoy


class DialogoHistorial(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Historial de atendidos")
        self.setStyleSheet(QSS)
        self.resize(760, 640)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Historial de atendidos</b><br><span style='color:#4A7560'>"
                           "Correos atendidos y tareas terminadas, día por día.</span>"))
        fila = QHBoxLayout()
        self.c_rango = QComboBox()
        for k, t in (("hoy", "Hoy"), ("ayer", "Ayer"), ("semana", "Esta semana"), ("semana_pasada", "Semana pasada"),
                     ("mes", "Este mes"), ("30", "Últimos 30 días"), ("otro", "Elegir fechas…")):
            self.c_rango.addItem(t, k)
        self.c_rango.setCurrentIndex(2)
        hoy = QDate.currentDate()
        self.e_desde = QDateEdit(hoy, calendarPopup=True)
        self.e_hasta = QDateEdit(hoy, calendarPopup=True)
        for e in (self.e_desde, self.e_hasta):
            e.setDisplayFormat("dd/MM/yyyy")
            e.dateChanged.connect(lambda *_: self._manual())
        self.c_tipo = QComboBox()
        for k, t in (("todo", "Correos y tareas"), ("correo", "Solo correos"), ("tarea", "Solo tareas")):
            self.c_tipo.addItem(t, k)
        self.e_buscar = QLineEdit(placeholderText="Buscar por asunto o remitente…")
        self.e_buscar.setClearButtonEnabled(True)
        self.c_rango.currentIndexChanged.connect(lambda *_: self._preset())
        self.c_tipo.currentIndexChanged.connect(lambda *_: self.refrescar())
        self.e_buscar.textChanged.connect(lambda *_: self.refrescar())
        fila.addWidget(self.c_rango)
        fila.addWidget(self.e_desde)
        fila.addWidget(QLabel("a"))
        fila.addWidget(self.e_hasta)
        fila.addWidget(self.c_tipo)
        v.addLayout(fila)
        v.addWidget(self.e_buscar)
        self.l_total = QLabel()
        v.addWidget(self.l_total)
        self.lista = QListWidget()
        self.lista.setWordWrap(True)
        self.lista.setTextElideMode(Qt.ElideNone)
        self.lista.itemDoubleClicked.connect(self._abrir)
        v.addWidget(self.lista, 1)
        abajo = QHBoxLayout()
        abajo.addWidget(QLabel("Doble clic en un correo lo abre (si sigue en tu buzón).", objectName="sub"))
        abajo.addStretch(1)
        b_excel = _boton("Exportar a Excel", True, "avance")
        b_excel.clicked.connect(self._excel)
        b_cerrar = _boton("Cerrar")
        b_cerrar.clicked.connect(self.accept)
        abajo.addWidget(b_excel)
        abajo.addWidget(b_cerrar)
        v.addLayout(abajo)
        self._cambiando = False
        self._preset()

    # ------------------------------------------------------------------ datos
    def _preset(self):
        clave = self.c_rango.currentData()
        if clave != "otro":
            d, h = rango(clave)
            self._cambiando = True
            self.e_desde.setDate(QDate(d.year, d.month, d.day))
            self.e_hasta.setDate(QDate(h.year, h.month, h.day))
            self._cambiando = False
        self.refrescar()

    def _manual(self):
        if self._cambiando:
            return
        self.c_rango.blockSignals(True)
        self.c_rango.setCurrentIndex(self.c_rango.findData("otro"))
        self.c_rango.blockSignals(False)
        self.refrescar()

    def datos(self) -> list[dict]:
        desde, hasta = self.e_desde.date().toPython(), self.e_hasta.date().toPython()
        if hasta < desde:
            desde, hasta = hasta, desde
        items = self.n.historial_atendidos(desde, hasta)
        tipo = self.c_tipo.currentData()
        if tipo != "todo":
            items = [x for x in items if x["tipo"] == tipo]
        q = normalizar(self.e_buscar.text().strip())
        if q:
            items = [x for x in items if all(p in normalizar(f"{x['titulo']} {x['detalle']}") for p in q.split())]
        return items

    def refrescar(self):
        items = self.datos()
        self.lista.clear()
        correos = sum(1 for x in items if x["tipo"] == "correo")
        tareas = len(items) - correos
        dias = len({x["fecha"].date() for x in items})
        self.l_total.setText(f"<b>{correos}</b> correo(s) atendido(s) · <b>{tareas}</b> tarea(s) terminada(s)"
                             + (f" · en {dias} día(s)" if dias > 1 else ""))
        dia_actual = None
        for x in items:
            d = x["fecha"].date()
            if d != dia_actual:
                dia_actual = d
                del_dia = [y for y in items if y["fecha"].date() == d]
                nc = sum(1 for y in del_dia if y["tipo"] == "correo")
                cab = QListWidgetItem(f"{DIAS[d.weekday()].capitalize()} {d:%d/%m/%Y}  ·  {nc} correo(s) · "
                                      f"{len(del_dia) - nc} tarea(s)")
                f = QFont()
                f.setBold(True)
                cab.setFont(f)
                cab.setForeground(QColor("#0D5A3C"))
                cab.setBackground(QColor("#EDF3EE"))
                cab.setFlags(Qt.NoItemFlags)
                self.lista.addItem(cab)
            hora = "" if x.get("sin_hora") else f"{x['fecha']:%H:%M}  "
            marca = "✉" if x["tipo"] == "correo" else "✔"
            it = QListWidgetItem(f"{hora}{marca}  {x['titulo']}" + (f"   —   {x['detalle']}" if x["detalle"] else ""))
            it.setToolTip(f"{x['titulo']}\n{x['detalle']}")
            it.setData(Qt.UserRole, x)
            self.lista.addItem(it)
        if not items:
            vacio = QListWidgetItem("No hay nada atendido en ese periodo.")
            vacio.setFlags(Qt.NoItemFlags)
            self.lista.addItem(vacio)

    def _abrir(self, it):
        x = it.data(Qt.UserRole)
        if not x or x["tipo"] != "correo":
            return
        c = next((c for c in self.n.correos if c.id == x["id"]), None)
        if c:
            self.n.abrir_correo(c)
        else:
            QMessageBox.information(self, "Historial", "Ese correo ya no está entre los que leo (es más antiguo que el "
                                    "periodo configurado).")

    def _excel(self):
        items = self.datos()
        if not items:
            return
        desde, hasta = self.e_desde.date().toPython(), self.e_hasta.date().toPython()
        docs = Path.home() / "Documents"
        nombre = f"Enaap_atendidos_{desde:%Y%m%d}_{hasta:%Y%m%d}.xlsx"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar historial", str((docs if docs.is_dir() else Path.home())
                                                                             / nombre), "Libro de Excel (*.xlsx)")
        if not ruta:
            return
        try:
            final = exportar(items, ruta, desde, hasta, self.n.cfg.nombre_visible)
        except PermissionError:
            QMessageBox.warning(self, "Historial", "No pude guardar: ¿el archivo está abierto en Excel?")
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(final)))


def exportar(items: list[dict], ruta: str, desde: date, hasta: date, nombre: str) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Atendidos"
    ws.append([f"Agente Enaap · atendidos del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y} · {nombre}"])
    ws["A1"].font = Font(bold=True, size=12, color="0D5A3C")
    ws.append([f"Generado el {datetime.now():%d/%m/%Y %H:%M}"])
    ws.append([])
    ws.append(["Fecha", "Hora", "Tipo", "Asunto / tarea", "Remitente / detalle", "Cuenta"])
    for col, ancho in zip("ABCDEF", (12, 8, 10, 60, 40, 26)):
        ws.column_dimensions[col].width = ancho
        c = ws[f"{col}4"]
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="188A5C")
    for x in sorted(items, key=lambda x: x["fecha"]):
        ws.append([x["fecha"].date(), "" if x.get("sin_hora") else f"{x['fecha']:%H:%M}",
                   "Correo" if x["tipo"] == "correo" else "Tarea", x["titulo"], x["detalle"], x.get("cuenta", "")])
        ws.cell(row=ws.max_row, column=1).number_format = "dd/mm/yyyy"
    ws.auto_filter.ref = f"A4:F{max(4, ws.max_row)}"
    ws.freeze_panes = "A5"
    final = Path(ruta)
    if final.suffix.lower() != ".xlsx":
        final = final.with_suffix(".xlsx")
    wb.save(final)
    return final
