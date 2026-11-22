"""Barra rapida que aparece junto a Enaap con Ctrl+clic: crear, buscar, abrir el panel, etc."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from .estilo import COLORS
from .iconos import icono
from .modernos import movimiento_reducido


class BarraEnaap(QWidget):
    def __init__(self, acciones: list[tuple[str, str, object, str]]):
        """acciones: (texto, icono, funcion, color)."""
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        afuera = QVBoxLayout(self)
        afuera.setContentsMargins(16, 12, 16, 20)
        caja = QFrame(objectName="barra")
        caja.setStyleSheet(
            "QFrame#barra { background: #FFFFFF; border: 1px solid #DCE7DE; border-radius: 22px; }"
            "QToolButton { border: none; border-radius: 14px; padding: 6px 4px; background: transparent;"
            " color: #16301F; font-family: 'Archivo', 'Segoe UI'; font-size: 11px; font-weight: 600; }"
            "QToolButton:hover { background: #E3F1E8; color: #0D5A3C; }"
            "QLabel { background: transparent; color: #6B8A78; font-size: 11px; }")
        sombra = QGraphicsDropShadowEffect(caja, blurRadius=32, xOffset=0, yOffset=10)
        sombra.setColor(QColor(13, 90, 60, 70))
        caja.setGraphicsEffect(sombra)
        afuera.addWidget(caja)
        v = QVBoxLayout(caja)
        v.setContentsMargins(10, 8, 10, 8)
        v.setSpacing(2)
        h = QHBoxLayout()
        h.setSpacing(2)
        self.botones = []
        for texto, ic, fn, color in acciones:
            b = QToolButton()
            b.setText(texto)
            b.setIcon(icono(ic, color or COLORS["accent"], 22))
            b.setIconSize(QSize(22, 22))
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setFixedSize(78, 62)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, f=fn: self._ejecutar(f))
            h.addWidget(b)
            self.botones.append(b)
        v.addLayout(h)
        pista = QLabel("Ctrl+K busca desde el escritorio · Ctrl+Alt+K desde cualquier programa")
        pista.setAlignment(Qt.AlignCenter)
        v.addWidget(pista)
        self.adjustSize()

    def _ejecutar(self, fn):
        self.hide()
        QTimer.singleShot(0, fn)

    def mostrar_junto_a(self, zona: QRect):
        """Aparece arriba (o abajo) del avatar, dentro de la pantalla."""
        self.adjustSize()
        pant = QGuiApplication.screenAt(zona.center()) or QGuiApplication.primaryScreen()
        g = pant.availableGeometry()
        x = zona.center().x() - self.width() // 2
        y = zona.top() - self.height() + 10
        arriba = y >= g.top()
        if not arriba:
            y = zona.bottom() - 10
        x = max(g.left() + 4, min(x, g.right() - self.width() - 4))
        y = max(g.top() + 4, min(y, g.bottom() - self.height() - 4))
        fin = QPoint(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
        if movimiento_reducido():
            self.move(fin)
            return
        self.setWindowOpacity(0.0)
        a = QPropertyAnimation(self, b"windowOpacity", self, duration=150, startValue=0.0, endValue=1.0)
        a.start(QPropertyAnimation.DeleteWhenStopped)
        m = QPropertyAnimation(self, b"pos", self, duration=240, easingCurve=QEasingCurve.OutBack,
                               startValue=fin + QPoint(0, 14 if arriba else -14), endValue=fin)
        m.start(QPropertyAnimation.DeleteWhenStopped)

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.ActivationChange and not self.isActiveWindow() and self.isVisible():
            QTimer.singleShot(100, lambda: not self.isActiveWindow() and self.hide())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)
