"""Modelo virtual para la tabla de correos: solo se dibujan las filas visibles,
asi miles de correos no traban la interfaz al refrescar."""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor, QFont

from ..models import NOMBRE_PRIORIDAD
from .estilo import COLOR_PRIORIDAD

COLUMNAS = ["Prioridad", "Asunto", "De", "Cuenta", "Recibido", "Estado", "Motivo"]


class ModeloCorreos(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.correos: list = []
        self.atendidos: set = set()
        self._negrita = QFont()
        self._negrita.setBold(True)

    def poner(self, correos: list, atendidos: set) -> None:
        self.beginResetModel()
        self.correos, self.atendidos = correos, atendidos
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.correos)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLUMNAS)

    def headerData(self, seccion, orientacion, rol=Qt.DisplayRole):
        if rol == Qt.DisplayRole and orientacion == Qt.Horizontal:
            return COLUMNAS[seccion]
        return None

    def correo(self, fila: int):
        return self.correos[fila] if 0 <= fila < len(self.correos) else None

    def data(self, indice, rol=Qt.DisplayRole):
        if not indice.isValid():
            return None
        c = self.correos[indice.row()]
        col = indice.column()
        if rol == Qt.DisplayRole:
            if col == 0:
                return NOMBRE_PRIORIDAD[c.prioridad]
            if col == 1:
                return ("📅 " if c.es_convocatoria else "") + c.asunto
            if col == 2:
                return c.remitente
            if col == 3:
                return c.cuenta
            if col == 4:
                return c.recibido.strftime("%d/%m/%y %H:%M")
            if col == 5:
                return "atendido" if c.id in self.atendidos else ("leído" if c.leido else "sin leer")
            return c.motivo
        if rol == Qt.ForegroundRole and col == 0:
            return QColor(COLOR_PRIORIDAD[c.prioridad])
        if rol == Qt.FontRole and (col == 0 or (col == 1 and not c.leido)):
            return self._negrita
        if rol == Qt.ToolTipRole and col in (1, 6):
            return c.asunto if col == 1 else c.motivo
        return None
