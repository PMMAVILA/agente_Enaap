"""Checklist de las preguntas y pedidos que te hacen en un correo."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout)

from .estilo import QSS


class DialogoPreguntas(QDialog):
    def __init__(self, nucleo, correo, parent=None):
        super().__init__(parent)
        self.n, self.c = nucleo, correo
        self.setWindowTitle("Preguntas del correo")
        self.setStyleSheet(QSS)
        self.resize(600, 420)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"<b style='font-size:24px;font-weight:800;color:#16301F'>Lo que te preguntan o piden</b><br>"
                           f"<span style='color:#4A7560'>«{correo.asunto[:80]}» · {correo.remitente[:50]}</span>",
                           wordWrap=True))
        v.addWidget(QLabel("Márcalas a medida que las respondas, para no olvidar ninguna.", objectName="sub"))
        self.lista = QListWidget()
        self.lista.setWordWrap(True)
        hechas = nucleo.preguntas_hechas(correo)
        for i, p in enumerate(correo.preguntas or []):
            it = QListWidgetItem(p)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if i in hechas else Qt.Unchecked)
            it.setData(Qt.UserRole, i)
            self.lista.addItem(it)
        self.lista.itemChanged.connect(self._cambio)
        v.addWidget(self.lista, 1)
        self.l_estado = QLabel(objectName="sub")
        abajo = QHBoxLayout()
        abajo.addWidget(self.l_estado)
        abajo.addStretch(1)
        b_abrir = QPushButton("Abrir correo")
        b_abrir.setProperty("secundario", True)
        b_abrir.clicked.connect(lambda: self.n.abrir_correo(self.c))
        b_ok = QPushButton("Cerrar")
        b_ok.clicked.connect(self.accept)
        abajo.addWidget(b_abrir)
        abajo.addWidget(b_ok)
        v.addLayout(abajo)
        self._estado()

    def _cambio(self, it):
        self.n.marcar_pregunta(self.c, it.data(Qt.UserRole), it.checkState() == Qt.Checked)
        self._estado()

    def _estado(self):
        total = self.lista.count()
        hechas = sum(1 for i in range(total) if self.lista.item(i).checkState() == Qt.Checked)
        self.l_estado.setText("¡Respondiste todo! ✔" if total and hechas == total else f"{hechas} de {total} respondidas")
