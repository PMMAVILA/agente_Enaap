"""Tiempos de respuesta: cuanto tardas en atender los correos por remitente o por area."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..respuesta import texto_horas
from .estilo import QSS


class DialogoRespuesta(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Tiempos de respuesta")
        self.setStyleSheet(QSS)
        self.resize(720, 560)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Tiempos de respuesta</b><br><span style='color:#4A7560'>"
                           "Desde que llega el correo hasta que lo marcas atendido. Si un remitente clave espera más "
                           "de 1,5 veces lo habitual, te aviso.</span>", wordWrap=True))
        fila = QHBoxLayout()
        self.c_por = QComboBox()
        self.c_por.addItem("Por remitente", "remitente")
        self.c_por.addItem("Por área (dominio)", "area")
        self.c_dias = QComboBox()
        for d in (30, 60, 90):
            self.c_dias.addItem(f"Últimos {d} días", d)
        self.c_dias.setCurrentIndex(1)
        for c in (self.c_por, self.c_dias):
            c.currentIndexChanged.connect(lambda *_: self.refrescar())
            fila.addWidget(c)
        fila.addStretch(1)
        v.addLayout(fila)
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels(["Remitente / área", "Correos", "Lo habitual", "Más lento"])
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for col, ancho in ((1, 90), (2, 120), (3, 110)):
            self.t.setColumnWidth(col, ancho)
        self.t.horizontalHeaderItem(2).setToolTip("La mediana: la mitad de las veces respondes más rápido que esto")
        self.t.verticalHeader().hide()
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        v.addWidget(self.t, 1)
        self.l_total = QLabel(objectName="sub")
        b = QPushButton("Cerrar")
        b.setProperty("secundario", True)
        b.clicked.connect(self.accept)
        v.addWidget(self.l_total)
        v.addWidget(b, alignment=Qt.AlignRight)
        self.refrescar()

    def refrescar(self):
        datos = self.n.tiempos_respuesta(self.c_por.currentData(), self.c_dias.currentData())
        claves = [x.lower() for x in self.n.cfg.remitentes_clave]
        self.t.setRowCount(len(datos))
        for i, x in enumerate(datos):
            es_clave = any(k and (k in x["clave"].lower() or x["clave"].lower() in k) for k in claves)
            vals = [("⭐ " if es_clave else "") + x["clave"], str(x["n"]), texto_horas(x["mediana_h"]),
                    texto_horas(x["max_h"])]
            for j, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if j:
                    it.setTextAlignment(Qt.AlignCenter)
                self.t.setItem(i, j, it)
        total = sum(x["n"] for x in datos)
        self.l_total.setText(f"{total} correo(s) atendido(s) con al menos 2 del mismo remitente/área."
                             if datos else "Aún no hay suficientes correos atendidos para calcular tiempos.")
