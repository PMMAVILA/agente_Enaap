"""Registro de jornada (privado): entradas y salidas aproximadas del mes."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..jornada import exportar, horas
from .estilo import QSS

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "setiembre", "octubre",
         "noviembre", "diciembre"]
DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


class DialogoJornada(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Mi jornada")
        self.setStyleSheet(QSS)
        self.resize(620, 620)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Mi jornada</b><br><span style='color:#4A7560'>Aproximada: "
                           "primera y última actividad de teclado o mouse en esta PC, menos el almuerzo. Solo la ves "
                           "tú.</span>", wordWrap=True))
        fila = QHBoxLayout()
        self.c_mes = QComboBox()
        hoy = date.today()
        a, m = hoy.year, hoy.month
        for _ in range(12):
            self.c_mes.addItem(f"{MESES[m - 1].capitalize()} {a}", (a, m))
            m -= 1
            if m == 0:
                a, m = a - 1, 12
        self.c_mes.currentIndexChanged.connect(lambda *_: self.refrescar())
        fila.addWidget(self.c_mes)
        fila.addStretch(1)
        self.l_total = QLabel()
        fila.addWidget(self.l_total)
        v.addLayout(fila)
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels(["Día", "Entrada", "Salida", "Horas"])
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t.verticalHeader().hide()
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        v.addWidget(self.t, 1)
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        b_x = QPushButton("Exportar a Excel")
        b_x.setProperty("secundario", True)
        b_x.clicked.connect(self._excel)
        b = QPushButton("Cerrar")
        b.clicked.connect(self.accept)
        abajo.addWidget(b_x)
        abajo.addWidget(b)
        v.addLayout(abajo)
        self.refrescar()

    def filas(self):
        a, m = self.c_mes.currentData()
        return self.n.jornada().mes(a, m, self.n.cfg.almuerzo_min)

    def refrescar(self):
        fs = self.filas()
        self.t.setRowCount(len(fs))
        for i, f in enumerate(fs):
            for j, val in enumerate([f"{DIAS[f['fecha'].weekday()]} {f['fecha']:%d/%m}", f["entrada"], f["salida"],
                                     horas(f["minutos"])]):
                it = QTableWidgetItem(val)
                if j:
                    it.setTextAlignment(Qt.AlignCenter)
                self.t.setItem(i, j, it)
        total = sum(f["minutos"] for f in fs)
        prom = total // len(fs) if fs else 0
        self.l_total.setText(f"<b>{horas(total)}</b> en {len(fs)} día(s) · promedio {horas(prom)}" if fs
                             else "Sin registros este mes")

    def _excel(self):
        fs = self.filas()
        if not fs:
            return
        a, m = self.c_mes.currentData()
        docs = Path.home() / "Documents"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar jornada", str((docs if docs.is_dir() else Path.home())
                                              / f"Enaap_jornada_{a}{m:02d}.xlsx"), "Libro de Excel (*.xlsx)")
        if ruta:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            final = exportar(fs, ruta, f"Jornada de {self.n.cfg.nombre_visible} · {MESES[m - 1]} {a}")
            QDesktopServices.openUrl(QUrl.fromLocalFile(final))
