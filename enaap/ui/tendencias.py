"""Tendencias del equipo: una fila por persona con sus ultimas 8 semanas (barras) y la direccion."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from .. import tendencias as TD
from .estilo import QSS

TONO = {"bueno": "#188A5C", "malo": "#C0433C", "neutro": "#6B8577"}


class _Barras(QWidget):
    """Mini grafico de barras: una barra por semana, la ultima resaltada; escala comun a todo el equipo."""

    def __init__(self, vals: list, maximo: float, etiquetas: list[str], bueno: bool):
        super().__init__()
        self.vals, self.maximo, self.etiquetas, self.bueno = vals, maximo or 1, etiquetas, bueno
        self.setMinimumSize(300, 56)
        self.setToolTip("\n".join(f"Semana del {e}: {'—' if v is None else v}" for e, v in zip(etiquetas, vals)))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = max(1, len(self.vals))
        alto = self.height() - 16
        paso = self.width() / n
        ancho = min(26.0, paso * 0.62)
        f = QFont("Archivo")
        f.setPixelSize(9)
        p.setFont(f)
        for i, v in enumerate(self.vals):
            x = i * paso + (paso - ancho) / 2
            p.setPen(QColor("#8AA597"))
            if paso >= 34 or (n - 1 - i) % 2 == 0:
                p.drawText(QRectF(i * paso, alto + 2, paso, 14), Qt.AlignCenter, self.etiquetas[i])
            if v is None:
                p.setPen(QColor("#C9D6CE"))
                p.drawLine(int(x), int(alto - 1), int(x + ancho), int(alto - 1))
                continue
            h = max(2.0, alto * min(1.0, float(v) / self.maximo))
            camino = QPainterPath()
            camino.addRoundedRect(QRectF(x, alto - h, ancho, h), 3, 3)
            ultima = i == n - 1
            color = QColor("#188A5C" if self.bueno else "#C0433C")
            if not ultima:
                color.setAlpha(110)
            p.fillPath(camino, color)
        p.end()


class DialogoTendencias(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Tendencias del equipo")
        self.setStyleSheet(QSS)
        self.resize(820, 620)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Tendencias del equipo</b><br><span style='color:#4A7560'>"
                           "Últimas 8 semanas por persona. La barra oscura es la semana actual; la flecha la compara "
                           "con el promedio de las 3 anteriores.</span>", wordWrap=True))
        fila = QHBoxLayout()
        self.c_met = QComboBox()
        for k, (t, _) in TD.METRICAS.items():
            self.c_met.addItem(t, k)
        self.c_met.currentIndexChanged.connect(lambda *_: self.refrescar())
        fila.addWidget(QLabel("Ver:"))
        fila.addWidget(self.c_met)
        fila.addStretch(1)
        b_xls = QPushButton("Exportar a Excel")
        b_xls.setProperty("secundario", True)
        b_xls.clicked.connect(self._excel)
        fila.addWidget(b_xls)
        v.addLayout(fila)
        self.area = QScrollArea(widgetResizable=True)
        self.area.setFrameShape(QScrollArea.NoFrame)
        v.addWidget(self.area, 1)
        b = QPushButton("Cerrar")
        b.setProperty("secundario", True)
        b.clicked.connect(self.accept)
        v.addWidget(b, alignment=Qt.AlignRight)
        self.refrescar()

    def series(self):
        cfg = self.n.cfg
        yo = {"usuario": cfg.usuario, "nombre": f"{cfg.nombre_visible} (tú)", "semanas": self.n.historial.semanas(8)}
        return TD.series(self.n.equipo, yo)

    def refrescar(self):
        met = self.c_met.currentData()
        sube_bueno = TD.METRICAS[met][1]
        ss = self.series()
        semanas = TD.semanas_comunes(ss)
        etiquetas = [TD.etiqueta_semana(s) for s in semanas]
        cont = QWidget()
        lv = QVBoxLayout(cont)
        lv.setSpacing(6)
        if not ss:
            lv.addWidget(QLabel("Todavía no hay historial semanal del equipo: aparece cuando cada persona usa la "
                                "versión nueva de Enaap unos días.", wordWrap=True, objectName="sub"))
        todos = [x for s in ss for x in TD.alinear(s, semanas, met) if x is not None]
        maximo = 100 if met == "cumplimiento" else max(todos + [1])
        for s in sorted(ss, key=lambda s: (s.soy_yo, s.nombre.lower())):
            vals = TD.alinear(s, semanas, met)
            flecha, tono = TD.tendencia(vals, sube_bueno)
            fila = QWidget()
            fila.setStyleSheet("background: #FFFFFF; border-radius: 12px;")
            h = QHBoxLayout(fila)
            h.setContentsMargins(14, 8, 14, 8)
            nombre = QLabel(f"<b>{s.nombre}</b>")
            nombre.setMinimumWidth(190)
            h.addWidget(nombre)
            h.addWidget(_Barras(vals, maximo, etiquetas, sube_bueno or met != "vencidos"), 1)
            ult = next((x for x in reversed(vals) if x is not None), None)
            txt = "—" if ult is None else (f"{ult}%" if met == "cumplimiento" else str(ult))
            lab = QLabel(f"<span style='font-size:18px; font-weight:800'>{txt}</span> "
                         f"<span style='font-size:18px; color:{TONO[tono]}'>{flecha}</span>")
            lab.setMinimumWidth(80)
            lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            h.addWidget(lab)
            lv.addWidget(fila)
        lv.addStretch(1)
        self.area.setWidget(cont)

    def _excel(self):
        ss = self.series()
        if not ss:
            return
        docs = Path.home() / "Documents"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar tendencias",
                                              str((docs if docs.is_dir() else Path.home()) / "Enaap_tendencias.xlsx"),
                                              "Libro de Excel (*.xlsx)")
        if not ruta:
            return
        try:
            final = TD.exportar(ss, ruta, self.n.cfg.nombre_visible)
        except PermissionError:
            QMessageBox.warning(self, "Tendencias", "No pude guardar: ¿el archivo está abierto en Excel?")
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(final))
