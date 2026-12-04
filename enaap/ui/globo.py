"""Globo de conversacion flotante que sigue al avatar."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .capas import BANDERAS_FONDO, fijar_capa

COLA = 14


class Globo(QWidget):
    accion = Signal(str)
    cerrado = Signal()

    def __init__(self):
        super().__init__(None, BANDERAS_FONDO)
        self.al_frente = False
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.cola_abajo = True
        self.cola_x = 0.5
        self.color_borde = QColor("#2FA876")

        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 12, 16, 12 + COLA)
        self.texto = QLabel(wordWrap=True)
        self.texto.setTextFormat(Qt.RichText)
        self.texto.setStyleSheet("color:#16301F; font-size:13px;")
        self.texto.setMaximumWidth(300)
        self.texto.setMinimumWidth(150)
        self.lay.addWidget(self.texto)
        self.botones = QHBoxLayout()
        self.botones.setSpacing(6)
        self.lay.addLayout(self.botones)

        self.t_ocultar = QTimer(self, singleShot=True, timeout=self.hide)

    def mostrar(self, html: str, segundos: int = 6, acciones: list[tuple[str, str]] | None = None,
                urgente: bool = False):
        self.texto.setText(html)
        while self.botones.count():
            w = self.botones.takeAt(0).widget()
            if w:
                w.deleteLater()
        for clave, etiqueta in acciones or []:
            b = QPushButton(etiqueta)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet("QPushButton{background:#0D5A3C;color:#FFFFFF;border:none;border-radius:13px;"
                            "padding:5px 12px;font-weight:700;font-family:'Archivo','Segoe UI';}"
                            " QPushButton:hover{background:#188A5C;}")
            b.clicked.connect(lambda _=False, k=clave: (self.accion.emit(k), self.hide()))
            self.botones.addWidget(b)
        self.color_borde = QColor("#C0433C" if urgente else "#2FA876")
        self.adjustSize()
        self.t_ocultar.stop()
        if segundos > 0:
            self.t_ocultar.start(segundos * 1000)
        self.show()
        fijar_capa(self, self.al_frente)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.cerrado.emit()

    def ubicar(self, ancla: QPoint, pantalla) -> None:
        """Coloca el globo sobre (o bajo) el punto ancla (cabeza del avatar)."""
        w, h = self.width(), self.height()
        geo = pantalla.availableGeometry()
        x = max(geo.left() + 4, min(ancla.x() - w // 2, geo.right() - w - 4))
        y = ancla.y() - h
        self.cola_abajo = True
        if y < geo.top():
            y = ancla.y() + 150
            self.cola_abajo = False
        self.cola_x = max(0.12, min(0.88, (ancla.x() - x) / max(1, w)))
        self.lay.setContentsMargins(16, 12 + (0 if self.cola_abajo else COLA), 16,
                                    12 + (COLA if self.cola_abajo else 0))
        self.move(x, y)
        self.update()

    def mousePressEvent(self, e):
        if not self.botones.count():
            self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self.cola_abajo:
            cuerpo = r.adjusted(0, 0, 0, -COLA)
        else:
            cuerpo = r.adjusted(0, COLA, 0, 0)
        path = QPainterPath()
        path.addRoundedRect(cuerpo, 16, 16)
        cx = r.left() + r.width() * self.cola_x
        cola = QPainterPath()
        if self.cola_abajo:
            cola.moveTo(cx - 10, cuerpo.bottom() - 1)
            cola.lineTo(cx + 2, r.bottom())
            cola.lineTo(cx + 12, cuerpo.bottom() - 1)
        else:
            cola.moveTo(cx - 10, cuerpo.top() + 1)
            cola.lineTo(cx + 2, r.top())
            cola.lineTo(cx + 12, cuerpo.top() + 1)
        path = path.united(cola)
        p.setPen(QPen(self.color_borde, 2))
        p.setBrush(QColor(255, 255, 255, 248))
        p.drawPath(path)
