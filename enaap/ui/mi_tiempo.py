"""Mi tiempo por proyecto (cronometro + reuniones) de una semana."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import tiempo_proyecto as TP
from ..tiempos import texto
from .estilo import QSS

COLORES = ["#188A5C", "#3E7CB1", "#C6821E", "#7A4FC9", "#C0433C", "#2F9C95", "#8AA597"]


class _Barras(QWidget):
    def __init__(self):
        super().__init__()
        self.items: list[tuple[str, int]] = []
        self.setMinimumHeight(120)

    def poner(self, items):
        self.items = items[:8]
        self.setFixedHeight(max(60, 20 + 34 * len(self.items)))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont("Archivo")
        f.setPixelSize(12)
        p.setFont(f)
        maximo = max([s for _, s in self.items] + [1])
        total = sum(s for _, s in self.items) or 1
        for i, (nombre, seg) in enumerate(self.items):
            y = 10 + i * 34
            p.setPen(QColor("#16301F"))
            p.drawText(QRectF(0, y, 190, 24), Qt.AlignVCenter | Qt.AlignLeft, nombre[:28])
            ancho = max(4.0, (self.width() - 330) * seg / maximo)
            camino = QPainterPath()
            camino.addRoundedRect(QRectF(200, y + 4, ancho, 16), 6, 6)
            p.fillPath(camino, QColor("#8AA597" if nombre == "Reuniones" else COLORES[i % len(COLORES)]))
            p.setPen(QColor("#4A7560"))
            p.drawText(QRectF(208 + ancho, y, 120, 24), Qt.AlignVCenter | Qt.AlignLeft,
                       f"{texto(seg)} · {round(100 * seg / total)}%")
        if not self.items:
            p.setPen(QColor("#6B8577"))
            p.drawText(self.rect(), Qt.AlignCenter, "Aún no hay tiempo registrado esta semana: usa ▶ Iniciar cronómetro.")
        p.end()


class DialogoMiTiempo(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Mi tiempo por proyecto")
        self.setStyleSheet(QSS)
        self.resize(760, 560)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>¿En qué se me fue la semana?</b><br><span style='color:#4A7560'>"
                           "Tiempo medido con el cronómetro, por proyecto, más tus reuniones.</span>", wordWrap=True))
        fila = QHBoxLayout()
        self.c_sem = QComboBox()
        hoy = date.today()
        for k in range(6):
            lunes, dom = TP.semana(hoy - timedelta(weeks=k))
            self.c_sem.addItem("Esta semana" if k == 0 else f"Semana del {lunes:%d/%m}", lunes)
        self.c_sem.currentIndexChanged.connect(lambda *_: self.refrescar())
        fila.addWidget(self.c_sem)
        fila.addStretch(1)
        self.l_total = QLabel()
        fila.addWidget(self.l_total)
        v.addLayout(fila)
        self.barras = _Barras()
        v.addWidget(self.barras)
        v.addSpacing(8)
        self.l_tareas = QLabel(wordWrap=True)
        self.l_tareas.setTextFormat(Qt.RichText)
        v.addWidget(self.l_tareas, 1)
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        b_xls = QPushButton("Exportar a Excel")
        b_xls.setProperty("secundario", True)
        b_xls.clicked.connect(self._excel)
        b = QPushButton("Cerrar")
        b.clicked.connect(self.accept)
        abajo.addWidget(b_xls)
        abajo.addWidget(b)
        v.addLayout(abajo)
        self.refrescar()

    def datos(self):
        lunes = self.c_sem.currentData()
        dom = lunes + timedelta(days=6)
        dias = (date.today() - lunes).days
        reuniones = [x for x in self.n.reuniones_proximas(dias=0, atras_horas=24 * (dias + 1), incluir_hechas=True)
                     if lunes <= x["inicio"].date() <= dom]
        return TP.calcular(self.n.agenda.mis_recordatorios(), reuniones, lunes, dom), lunes, dom

    def refrescar(self):
        d, _, _ = self.datos()
        self.barras.poner(d["proyectos"])
        self.l_total.setText(f"<b>{texto(d['total_seg'])}</b> registrados" if d["total_seg"] else "")
        filas = "".join(f"<tr><td>{t[:60]}</td><td style='color:#6B8577'>#{p}</td><td align='right'><b>{texto(s)}</b>"
                        f"</td></tr>" for t, p, s in d["tareas"][:10])
        self.l_tareas.setText(f"<b>Las tareas que más tiempo te tomaron</b><table width='100%' cellpadding='3'>"
                              f"{filas}</table>" if filas else "")

    def _excel(self):
        d, lunes, dom = self.datos()
        docs = Path.home() / "Documents"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar mi tiempo", str((docs if docs.is_dir() else Path.home())
                                              / f"Enaap_mi_tiempo_{lunes:%Y%m%d}.xlsx"), "Libro de Excel (*.xlsx)")
        if ruta:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(TP.exportar(d, ruta, lunes, dom, self.n.cfg.nombre_visible)))


def exportar_agenda_pdf(nucleo, parent=None) -> None:
    """Pide la ruta y genera la agenda semanal en PDF."""
    from .. import agenda_pdf as AP
    hoy = date.today()
    lunes = hoy - timedelta(days=hoy.weekday())
    if hoy.weekday() >= 5:                       # el fin de semana: la semana que viene
        lunes += timedelta(days=7)
    docs = Path.home() / "Documents"
    ruta, _ = QFileDialog.getSaveFileName(parent, "Agenda semanal en PDF", str((docs if docs.is_dir() else Path.home())
                                          / f"Enaap_agenda_{lunes:%Y%m%d}.pdf"), "PDF (*.pdf)")
    if not ruta:
        return
    dias = max(1, (lunes + timedelta(days=7) - hoy).days)
    eventos = nucleo.reuniones_proximas(dias=dias, atras_horas=24 * 7, incluir_hechas=True)
    datos = AP.armar(nucleo.agenda.mis_recordatorios(), eventos, lunes)
    final = AP.exportar(datos, lunes, nucleo.cfg.nombre_visible, ruta)
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl.fromLocalFile(final))
