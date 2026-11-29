"""
Graficos animados con el estilo de Enaap:
  * GraficoLinea: linea suave con area, grilla tenue, meta punteada y una segunda serie opcional
    (punteada). Se dibuja de izquierda a derecha al cambiar; al pasar el mouse marca el punto.
  * GraficoBarras: barras redondeadas que suben al cambiar; la ultima (actual) en jade oscuro.
  * BarrasH: barras horizontales de porcentaje (p. ej. % dentro del plazo por tipo de caso).
Si Windows tiene las animaciones apagadas, aparecen sin animar.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .estilo import COLORS
from .modernos import movimiento_reducido

JADE, JADE_OSC = COLORS["accent"], COLORS["jade_dark"]
TINTA, TINTA2, TINTA3 = COLORS["text"], COLORS["text_dim"], COLORS["text_muted"]
GRILLA = "#E9F0EB"


def tope_bonito(m: float) -> tuple[float, float]:
    """(tope, paso) redondos para el eje: 4 divisiones."""
    if m <= 0:
        return 4.0, 1.0
    crudo = m / 4
    mag = 10 ** math.floor(math.log10(crudo))
    for f in (1, 2, 2.5, 5, 10):
        if f * mag >= crudo:
            paso = f * mag
            break
    return paso * 4, paso


def _fmt(v: float, sufijo: str = "") -> str:
    return (f"{v:.0f}" if abs(v - round(v)) < 1e-9 else f"{v:.1f}") + sufijo


class _Animado(QWidget):
    def __init__(self):
        super().__init__()
        self._avance = 1.0
        self._anim = None
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def _animar(self, ms: int = 750):
        if movimiento_reducido() or not self.isVisible():
            self._avance = 1.0
            self.update()
            return
        if self._anim:
            self._anim.stop()
        self._anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=ms,
                                       easingCurve=QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(lambda v: (setattr(self, "_avance", v), self.update()))
        self._anim.start()

    def showEvent(self, e):
        super().showEvent(e)
        if getattr(self, "_pendiente_animar", False):
            self._pendiente_animar = False
            self._animar()

    @staticmethod
    def _fuente(p: QPainter, px: int, peso=QFont.Normal):
        f = QFont()
        f.setPixelSize(px)
        f.setWeight(peso)
        p.setFont(f)

    def _globo(self, p: QPainter, x: float, y: float, texto: str):
        """Etiqueta oscura en pildora sobre el punto (como el aviso)."""
        self._fuente(p, 12, QFont.Bold)
        fm = p.fontMetrics()
        w, h = fm.horizontalAdvance(texto) + 20, 26
        bx = max(2, min(self.width() - w - 2, x - w / 2))
        by = max(2, y - h - 10)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(TINTA))
        p.drawRoundedRect(QRectF(bx, by, w, h), 13, 13)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(bx, by, w, h), Qt.AlignCenter, texto)


class GraficoLinea(_Animado):
    def __init__(self, color: str = JADE, alto: int = 240):
        super().__init__()
        self.color = QColor(color)
        self.setMinimumHeight(alto)
        self.valores: list[float] = []
        self.etiquetas: list[str] = []
        self.segunda: list[float] | None = None
        self.meta: float | None = None
        self.sufijo = ""
        self.nombre, self.nombre2 = "", ""
        self._hover: int | None = None
        self._pts: list[QPointF] = []

    def poner(self, valores, etiquetas, segunda=None, meta=None, sufijo="", nombre="", nombre2=""):
        nuevo = (list(valores), list(etiquetas), list(segunda) if segunda else None, meta)
        cambio = nuevo != (self.valores, self.etiquetas, self.segunda, self.meta)
        self.valores, self.etiquetas, self.segunda, self.meta = nuevo
        self.sufijo, self.nombre, self.nombre2 = sufijo, nombre, nombre2
        if cambio:
            if self.isVisible():
                self._animar()
            else:
                self._pendiente_animar = True
                self.update()

    def _curva(self, pts: list[QPointF]) -> QPainterPath:
        camino = QPainterPath(pts[0])
        for a, b in zip(pts, pts[1:]):
            cx = (a.x() + b.x()) / 2
            camino.cubicTo(QPointF(cx, a.y()), QPointF(cx, b.y()), b)
        return camino

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = len(self.valores)
        if n < 2:
            self._fuente(p, 13)
            p.setPen(QColor(TINTA3))
            p.drawText(self.rect(), Qt.AlignCenter, "Aún no hay suficientes días para el gráfico")
            return
        izq, der, arr, aba = 44, 14, 22, 28
        w, h = self.width() - izq - der, self.height() - arr - aba
        todos = [v for v in self.valores if v is not None] + [v for v in (self.segunda or []) if v is not None] + \
            ([self.meta] if self.meta else [])
        tope, paso = tope_bonito(max(todos or [1]) * 1.05)
        y = lambda v: arr + h - h * (v / tope)
        x = lambda k: izq + w * k / (n - 1)
        # grilla y eje Y
        self._fuente(p, 11)
        for k in range(5):
            val = paso * k
            yy = y(val)
            p.setPen(QPen(QColor(GRILLA), 1))
            p.drawLine(QPointF(izq, yy), QPointF(izq + w, yy))
            p.setPen(QColor(TINTA3))
            p.drawText(QRectF(0, yy - 8, izq - 8, 16), Qt.AlignRight | Qt.AlignVCenter, _fmt(val, self.sufijo))
        # etiquetas X (como mucho 7)
        cada = max(1, math.ceil(n / 7))
        for k, t in enumerate(self.etiquetas):
            if k % cada == 0 or k == n - 1:
                p.setPen(QColor(TINTA2 if k == n - 1 else TINTA3))
                p.drawText(QRectF(x(k) - 40, arr + h + 8, 80, 16), Qt.AlignCenter, t)
        # meta
        if self.meta:
            p.setPen(QPen(QColor(COLORS["warning"]), 1.4, Qt.DashLine))
            p.drawLine(QPointF(izq, y(self.meta)), QPointF(izq + w, y(self.meta)))
            self._fuente(p, 11, QFont.Bold)
            p.setPen(QColor(COLORS["warning"]))
            p.drawText(QRectF(izq + 4, y(self.meta) - 18, 120, 16), Qt.AlignLeft, f"meta {_fmt(self.meta)}")
        corte = izq + w * self._avance
        p.save()
        p.setClipRect(QRectF(0, 0, corte + 1, self.height()))
        # segunda serie punteada
        if self.segunda and len(self.segunda) == n:
            pts2 = [QPointF(x(k), y(v or 0)) for k, v in enumerate(self.segunda)]
            p.setPen(QPen(QColor(TINTA2), 1.6, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawPath(self._curva(pts2))
        pts = [QPointF(x(k), y(v or 0)) for k, v in enumerate(self.valores)]
        self._pts = pts
        linea = self._curva(pts)
        area = QPainterPath(linea)
        area.lineTo(QPointF(pts[-1].x(), arr + h))
        area.lineTo(QPointF(pts[0].x(), arr + h))
        area.closeSubpath()
        relleno = QColor(self.color)
        relleno.setAlpha(38)
        p.fillPath(area, relleno)
        p.setPen(QPen(self.color, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(linea)
        p.restore()
        if self._avance >= 0.99:
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.setBrush(self.color)
            p.drawEllipse(pts[-1], 5, 5)
        # hover
        if self._hover is not None and 0 <= self._hover < n and self._avance >= 0.99:
            k = self._hover
            p.setPen(QPen(QColor("#B8CEC0"), 1, Qt.DashLine))
            p.drawLine(QPointF(pts[k].x(), arr), QPointF(pts[k].x(), arr + h))
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.setBrush(QColor(JADE_OSC))
            p.drawEllipse(pts[k], 5.5, 5.5)
            texto = f"{self.etiquetas[k]} · {_fmt(self.valores[k] or 0, self.sufijo)}"
            if self.segunda and len(self.segunda) == n and self.nombre2:
                texto += f" · {self.nombre2} {_fmt(self.segunda[k] or 0)}"
            self._globo(p, pts[k].x(), pts[k].y(), texto)

    def mouseMoveEvent(self, e):
        if not self._pts:
            return
        xs = [abs(pt.x() - e.position().x()) for pt in self._pts]
        k = xs.index(min(xs))
        if k != self._hover:
            self._hover = k
            self.update()

    def leaveEvent(self, e):
        self._hover = None
        self.update()
        super().leaveEvent(e)


class GraficoBarras(_Animado):
    def __init__(self, alto: int = 240):
        super().__init__()
        self.setMinimumHeight(alto)
        self.valores: list[float] = []
        self.etiquetas: list[str] = []
        self.sufijo = ""
        self._hover: int | None = None
        self._rects: list[QRectF] = []

    def poner(self, valores, etiquetas, sufijo=""):
        nuevo = (list(valores), list(etiquetas))
        cambio = nuevo != (self.valores, self.etiquetas)
        self.valores, self.etiquetas = nuevo
        self.sufijo = sufijo
        if cambio:
            if self.isVisible():
                self._animar(650)
            else:
                self._pendiente_animar = True
                self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n = len(self.valores)
        if not n:
            return
        izq, der, arr, aba = 40, 8, 22, 28
        w, h = self.width() - izq - der, self.height() - arr - aba
        tope, paso = tope_bonito(max([v or 0 for v in self.valores] + [1]) * 1.05)
        y = lambda v: arr + h - h * (v / tope)
        self._fuente(p, 11)
        for k in range(5):
            yy = y(paso * k)
            p.setPen(QPen(QColor(GRILLA), 1))
            p.drawLine(QPointF(izq, yy), QPointF(izq + w, yy))
            p.setPen(QColor(TINTA3))
            p.drawText(QRectF(0, yy - 8, izq - 8, 16), Qt.AlignRight | Qt.AlignVCenter, _fmt(paso * k, self.sufijo))
        hueco = w / n
        ancho = max(6.0, min(34.0, hueco * 0.58))
        self._rects = []
        for k, v in enumerate(self.valores):
            v = v or 0
            # cada barra arranca un poco despues de la anterior (escalonado)
            fr = max(0.0, min(1.0, (self._avance * (1 + 0.4) - 0.4 * k / max(1, n - 1))))
            alto = (h * (v / tope)) * QEasingCurve(QEasingCurve.OutCubic).valueForProgress(fr)
            cx = izq + hueco * (k + 0.5)
            r = QRectF(cx - ancho / 2, arr + h - alto, ancho, max(alto, 0.0))
            self._rects.append(QRectF(cx - hueco / 2, arr, hueco, h))
            actual = k == n - 1
            color = QColor(JADE_OSC if actual else ("#7FBF9E" if self._hover == k else "#A9D4BC"))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            rad = min(8.0, ancho / 2, r.height() / 2) if r.height() > 0 else 0
            p.drawRoundedRect(r, rad, rad)
            p.setPen(QColor(TINTA if actual else TINTA3))
            self._fuente(p, 11, QFont.Bold if actual else QFont.Normal)
            p.drawText(QRectF(cx - hueco / 2, arr + h + 8, hueco, 16), Qt.AlignCenter, self.etiquetas[k])
        if self._hover is not None and self._avance >= 0.99 and 0 <= self._hover < n:
            k = self._hover
            cx = izq + hueco * (k + 0.5)
            self._globo(p, cx, y(self.valores[k] or 0), f"{self.etiquetas[k]} · {_fmt(self.valores[k] or 0, self.sufijo)}")

    def mouseMoveEvent(self, e):
        for k, r in enumerate(self._rects):
            if r.contains(e.position()):
                if k != self._hover:
                    self._hover = k
                    self.update()
                return

    def leaveEvent(self, e):
        self._hover = None
        self.update()
        super().leaveEvent(e)


class BarrasH(_Animado):
    """Filas «etiqueta ▬▬▬▬ 92 %»; en rojo si baja del umbral."""

    def __init__(self, umbral: float = 80.0):
        super().__init__()
        self.umbral = umbral
        self.filas: list[tuple[str, float | None, str]] = []      # (etiqueta, porcentaje, detalle)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def poner(self, filas):
        self.filas = list(filas)
        self.setFixedHeight(max(40, 40 * len(self.filas)))
        if self.isVisible():
            self._animar(600)
        else:
            self._pendiente_animar = True
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.filas:
            self._fuente(p, 13)
            p.setPen(QColor(TINTA3))
            p.drawText(self.rect(), Qt.AlignCenter, "Sin casos en el periodo")
            return
        izq, der = 170, 120
        w = self.width() - izq - der
        for k, (et, pct, det) in enumerate(self.filas):
            top = 40 * k + 10
            self._fuente(p, 13, QFont.Bold)
            p.setPen(QColor(TINTA))
            p.drawText(QRectF(0, top, izq - 12, 20), Qt.AlignLeft | Qt.AlignVCenter, et)
            pista = QRectF(izq, top + 5, w, 10)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#EDF3EE"))
            p.drawRoundedRect(pista, 5, 5)
            if pct is not None:
                malo = pct < self.umbral
                p.setBrush(QColor(COLORS["danger"] if malo else JADE))
                p.drawRoundedRect(QRectF(izq, top + 5, max(10.0, w * pct / 100 * self._avance), 10), 5, 5)
                self._fuente(p, 13, QFont.Bold)
                p.setPen(QColor(COLORS["danger"] if malo else JADE_OSC))
                p.drawText(QRectF(izq + w + 10, top, der - 10, 20), Qt.AlignLeft | Qt.AlignVCenter,
                           f"{pct:.0f} %" + (f"  {det}" if det else ""))
