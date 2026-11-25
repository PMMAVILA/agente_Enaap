"""
Componentes del estilo B+C con animaciones cortas (150-700 ms):
barra lateral con indicador deslizante, transicion de secciones, avisos (toast) con
Deshacer, anillo de meta, racha de la semana, confeti y "+1" flotante.
Si Windows tiene "Mostrar animaciones" desactivado, todo aparece sin animar.
"""

from __future__ import annotations

import math
import random
import sys
from functools import lru_cache

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt,
                            QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from .estilo import COLORS
from .iconos import pixmap

JADE, JADE_OSC, TINTA, TINTA2 = COLORS["accent"], COLORS["jade_dark"], COLORS["text"], COLORS["text_dim"]
SUAVE = QEasingCurve.OutCubic


@lru_cache(maxsize=1)
def movimiento_reducido() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        valor = ctypes.c_bool(True)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(valor), 0)   # CLIENTAREAANIMATION
        return not valor.value
    except Exception:
        return False


def entrar(w: QWidget, desplazar: int = 10, ms: int = 220) -> None:
    """Fundido + subida leve al mostrar una seccion."""
    if movimiento_reducido() or not w.isVisible():
        return
    ef = QGraphicsOpacityEffect(w)
    w.setGraphicsEffect(ef)
    a = QVariantAnimation(w, startValue=0.0, endValue=1.0, duration=ms, easingCurve=SUAVE)
    base = w.pos()
    a.valueChanged.connect(lambda v: (ef.setOpacity(v), w.move(base.x(), base.y() + int(desplazar * (1 - v)))))
    a.finished.connect(lambda: (w.setGraphicsEffect(None), w.move(base)))
    a.start(QVariantAnimation.DeleteWhenStopped)


# --------------------------------------------------------------------------- barra lateral
class BarraLateral(QFrame):
    """Navegacion con iconos; la franja jade se desliza hasta la opcion elegida."""
    elegido = Signal(int)

    def __init__(self, cabecera: QWidget | None = None, pie: QWidget | None = None):
        super().__init__()
        self.setObjectName("lateral")
        self.setFixedWidth(236)
        self.setStyleSheet("QFrame#lateral { background: #FFFFFF; border-right: 1px solid #E3ECE6; }"
                           "QPushButton#nav { background: transparent; border: none; border-radius: 12px; "
                           "text-align: left; padding: 0 12px; height: 40px; color: #3D5F4C; font-size: 14px;"
                           " font-weight: 500; }"
                           "QPushButton#nav:hover { color: #0D5A3C; background: #F4F8F5; }"
                           "QPushButton#nav[activo=\"true\"] { color: #0D5A3C; font-weight: 700; background: transparent; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 18, 14, 16)
        v.setSpacing(14)
        if cabecera:
            v.addWidget(cabecera)
        self.zona = QWidget()
        self.zona_lay = QVBoxLayout(self.zona)
        self.zona_lay.setContentsMargins(0, 0, 0, 0)
        self.zona_lay.setSpacing(4)
        self.indicador = QFrame(self.zona)
        self.indicador.setStyleSheet("background: #E3F1E8; border-radius: 12px;")
        self.indicador.lower()
        v.addWidget(self.zona)
        v.addStretch(1)
        if pie:
            v.addWidget(pie)
        self.botones: list[QPushButton] = []
        self.insignias: dict[int, QLabel] = {}
        self.actual = 0
        self._anim = None

    def agregar(self, texto: str, icono: str, insignia: str = "") -> int:
        i = len(self.botones)
        b = QPushButton(f"  {texto}")
        b.setObjectName("nav")
        b.setCursor(Qt.PointingHandCursor)
        b.setIcon(_icono_nav(icono))
        b.setIconSize(pixmap(icono).size() / pixmap(icono).devicePixelRatio())
        b.setFixedHeight(40)
        b.clicked.connect(lambda _=False, k=i: self.elegir(k))
        h = QHBoxLayout(b)
        h.setContentsMargins(0, 0, 10, 0)
        h.addStretch(1)
        etq = QLabel(insignia)
        etq.setStyleSheet("background: #188A5C; color: #FFFFFF; border-radius: 9px; padding: 0 7px;"
                          " font-size: 11px; font-weight: 700;")
        etq.setFixedHeight(18)
        etq.setAlignment(Qt.AlignCenter)
        etq.setVisible(bool(insignia))
        h.addWidget(etq)
        self.insignias[i] = etq
        self.zona_lay.addWidget(b)
        self.botones.append(b)
        if i == 0:
            self._marcar(0)
        return i

    def limpiar(self) -> None:
        for b in self.botones:
            self.zona_lay.removeWidget(b)
            b.deleteLater()
        self.botones, self.insignias, self.actual = [], {}, 0

    def poner_insignia(self, i: int, texto: str) -> None:
        if i in self.insignias:
            self.insignias[i].setText(texto)
            self.insignias[i].setVisible(bool(texto))

    def _marcar(self, i: int) -> None:
        for k, b in enumerate(self.botones):
            b.setProperty("activo", k == i)
            b.style().unpolish(b)
            b.style().polish(b)

    def elegir(self, i: int, emitir: bool = True) -> None:
        if not (0 <= i < len(self.botones)):
            return
        destino = self.botones[i].geometry()
        if self._anim:
            self._anim.stop()
        if movimiento_reducido() or not self.isVisible():
            self.indicador.setGeometry(destino)
        else:
            self._anim = QPropertyAnimation(self.indicador, b"geometry", self, duration=280, easingCurve=SUAVE,
                                            startValue=self.indicador.geometry(), endValue=destino)
            self._anim.start()
        self.actual = i
        self._marcar(i)
        if emitir:
            self.elegido.emit(i)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._reubicar)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._reubicar)

    def _reubicar(self):
        if self.botones:
            self.indicador.setGeometry(self.botones[self.actual].geometry())


def _icono_nav(nombre: str):
    from .iconos import icono
    return icono(nombre, "#3D5F4C", 18)


# --------------------------------------------------------------------------- aviso (toast)
class Aviso(QFrame):
    """Aviso oscuro abajo a la derecha, con accion opcional (Deshacer). Se va solo."""

    def __init__(self, padre: QWidget):
        super().__init__(padre)
        self.setObjectName("aviso")
        self.setStyleSheet("QFrame#aviso { background: #16301F; border-radius: 14px; }"
                           "QLabel { color: #FFFFFF; font-size: 14px; font-weight: 600; background: transparent; }"
                           "QPushButton { background: transparent; color: #7FE0B0; font-weight: 700; font-size: 14px;"
                           " border: none; padding: 6px 8px; border-radius: 8px; }"
                           "QPushButton:hover { background: rgba(255,255,255,0.1); }")
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 10, 10, 10)
        h.setSpacing(12)
        self.ic = QLabel()
        self.ic.setPixmap(pixmap("check", "#7FE0B0", 18, 2.4))
        self.texto = QLabel()
        self.boton = QPushButton("Deshacer")
        self.boton.setCursor(Qt.PointingHandCursor)
        self.boton.clicked.connect(self._accion_click)
        h.addWidget(self.ic)
        h.addWidget(self.texto)
        h.addWidget(self.boton)
        self._accion = None
        self.t = QTimer(self, singleShot=True, timeout=self.ocultar)
        self.hide()

    def mostrar(self, texto: str, accion=None, etiqueta: str = "Deshacer", segundos: float = 5):
        self.texto.setText(texto)
        self._accion = accion
        self.boton.setText(etiqueta)
        self.boton.setVisible(accion is not None)
        self.adjustSize()
        p = self.parentWidget()
        fin = QPoint(p.width() - self.width() - 28, p.height() - self.height() - 28)
        self.raise_()
        self.show()
        if movimiento_reducido():
            self.move(fin)
        else:
            a = QPropertyAnimation(self, b"pos", self, duration=280, easingCurve=SUAVE,
                                   startValue=fin + QPoint(0, 24), endValue=fin)
            a.start(QPropertyAnimation.DeleteWhenStopped)
        self.t.start(int(segundos * 1000))

    def _accion_click(self):
        fn, self._accion = self._accion, None
        self.ocultar()
        if fn:
            fn()

    def ocultar(self):
        self.t.stop()
        self.hide()


# --------------------------------------------------------------------------- anillo de meta
class Anillo(QWidget):
    def __init__(self, tam: int = 120, grosor: int = 12, color: str = "#FFFFFF", pista: str = "#38FFFFFF",
                 tinta: str = "#FFFFFF", tinta2: str = "#D4F0E0"):
        super().__init__()
        self.setFixedSize(tam, tam)
        self.tam, self.grosor = tam, grosor
        self.color, self.pista, self.tinta, self.tinta2 = color, pista, tinta, tinta2
        self.valor, self._mostrado = 0.0, 0.0
        self.texto, self.subtexto = "", ""
        self._a = None

    def poner(self, valor: float, texto: str, subtexto: str = ""):
        self.texto, self.subtexto = texto, subtexto
        valor = max(0.0, min(1.0, valor))
        if self._a:
            self._a.stop()
        if movimiento_reducido():
            self._mostrado = valor
            self.update()
        else:
            self._a = QVariantAnimation(self, startValue=self._mostrado, endValue=valor, duration=700,
                                        easingCurve=SUAVE)
            self._a.valueChanged.connect(self._paso)
            self._a.start()
        self.valor = valor

    def _paso(self, v):
        self._mostrado = v
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        m = self.grosor / 2 + 1
        r = QRectF(m, m, self.tam - 2 * m, self.tam - 2 * m)
        p.setPen(QPen(QColor(self.pista), self.grosor, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 0, 360 * 16)
        if self._mostrado > 0.001:
            p.setPen(QPen(QColor(self.color), self.grosor, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, 90 * 16, -int(360 * 16 * self._mostrado))
        f = QFont("Archivo")
        f.setPixelSize(int(self.tam * 0.23))
        f.setWeight(QFont.ExtraBold)
        p.setFont(f)
        p.setPen(QColor(self.tinta))
        alto = self.tam * 0.3
        p.drawText(QRectF(0, self.tam / 2 - alto * 0.75, self.tam, alto), Qt.AlignCenter, self.texto)
        if self.subtexto:
            f.setPixelSize(max(10, int(self.tam * 0.1)))
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(QColor(self.tinta2))
            p.drawText(QRectF(0, self.tam / 2 + alto * 0.3, self.tam, alto * 0.6), Qt.AlignCenter, self.subtexto)


# --------------------------------------------------------------------------- racha de la semana
class RachaSemana(QWidget):
    """Una burbuja por dia: llama = cumplido, punteada que late = hoy pendiente, tenue = libre."""

    def __init__(self):
        super().__init__()
        self.dias: list[tuple[str, str]] = []      # (letra, estado: hecho|hoy|libre|falta|futuro)
        self.setFixedHeight(56)
        self._fase = 0.0
        self.t = QTimer(self, interval=60, timeout=self._latir)

    def poner(self, dias):
        self.dias = dias
        self.setFixedWidth(len(dias) * 44)
        if any(e == "hoy" for _, e in dias) and not movimiento_reducido():
            self.t.start()
        else:
            self.t.stop()
        self.update()

    def _latir(self):
        self._fase = (self._fase + 0.06) % 1.0
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont("Archivo")
        f.setPixelSize(11)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        llama = pixmap("llama", "", 18)
        for i, (letra, estado) in enumerate(self.dias):
            cx, cy, r = i * 44 + 20, 18, 17
            if estado == "hecho":
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QPointF(cx, cy), r, r)
                p.drawPixmap(int(cx - 9), int(cy - 9), llama)
            elif estado == "hoy":
                esc = 1 + 0.06 * math.sin(self._fase * 2 * math.pi)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor("#FFFFFF"), 2.5, Qt.DashLine))
                p.drawEllipse(QPointF(cx, cy), r * esc - 1, r * esc - 1)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 40 if estado == "libre" else 26))
                p.drawEllipse(QPointF(cx, cy), r, r)
            p.setPen(QColor("#D4F0E0"))
            p.drawText(QRectF(cx - 20, 40, 40, 14), Qt.AlignCenter, letra)


# --------------------------------------------------------------------------- confeti y "+1"
class Confeti(QWidget):
    """Capa transparente que deja caer confeti sobre su padre durante ~1,6 s."""

    def __init__(self, padre: QWidget):
        super().__init__(padre)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.piezas = []
        self.t = QTimer(self, interval=16, timeout=self._paso)
        self.hide()

    def lanzar(self):
        if movimiento_reducido():
            return
        p = self.parentWidget()
        self.setGeometry(0, 0, p.width(), p.height())
        colores = ["#FFFFFF", "#F2994A", "#F0B9C8", "#7FE0B0", "#FFD9A8"]
        self.piezas = [{"x": random.uniform(0, p.width()), "y": random.uniform(-40, -5), "vx": random.uniform(-40, 40),
                        "vy": random.uniform(60, 140), "rot": random.uniform(0, 360), "vr": random.uniform(-400, 400),
                        "c": QColor(random.choice(colores)), "vida": 1.0} for _ in range(46)]
        self.raise_()
        self.show()
        self.t.start()

    def _paso(self):
        dt = 0.016
        vivos = False
        for q in self.piezas:
            q["vy"] += 260 * dt
            q["x"] += q["vx"] * dt
            q["y"] += q["vy"] * dt
            q["rot"] += q["vr"] * dt
            q["vida"] -= dt / 1.6
            vivos = vivos or q["vida"] > 0
        if not vivos:
            self.t.stop()
            self.hide()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for q in self.piezas:
            if q["vida"] <= 0:
                continue
            c = QColor(q["c"])
            c.setAlphaF(max(0.0, min(1.0, q["vida"] * 1.4)))
            p.save()
            p.translate(q["x"], q["y"])
            p.rotate(q["rot"])
            p.setBrush(c)
            p.drawRoundedRect(QRectF(-4, -7, 8, 14), 2, 2)
            p.restore()


def flotar_texto(padre: QWidget, texto: str, punto: QPoint, color: str = JADE) -> None:
    """Texto que sube y se desvanece (p. ej. "+1 a la meta")."""
    if movimiento_reducido():
        return
    l = QLabel(texto, padre)
    l.setStyleSheet(f"color: {color}; font-weight: 800; font-size: 14px; background: transparent;")
    l.adjustSize()
    l.setAttribute(Qt.WA_TransparentForMouseEvents)
    ef = QGraphicsOpacityEffect(l)
    l.setGraphicsEffect(ef)
    l.move(punto)
    l.show()
    a = QVariantAnimation(l, startValue=0.0, endValue=1.0, duration=900, easingCurve=QEasingCurve.OutQuad)

    def paso(v):
        l.move(punto.x(), int(punto.y() - 26 * v))
        ef.setOpacity(min(1.0, v * 4) if v < 0.25 else max(0.0, 1 - (v - 0.25) / 0.75))
    a.valueChanged.connect(paso)
    a.finished.connect(l.deleteLater)
    a.start(QVariantAnimation.DeleteWhenStopped)


class Mosaico(QFrame):
    """Tarjeta de estadistica: icono en cuadro de color + etiqueta + cifra."""

    def __init__(self, icono: str, fondo: str, color: str, etiqueta: str):
        super().__init__()
        self.setObjectName("tarjeta")
        self.setStyleSheet("QFrame#tarjeta { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 18px; }")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 14, 16, 14)
        h.setSpacing(14)
        cuadro = QLabel()
        cuadro.setFixedSize(44, 44)
        cuadro.setAlignment(Qt.AlignCenter)
        cuadro.setStyleSheet(f"background: {fondo}; border-radius: 14px;")
        cuadro.setPixmap(pixmap(icono, color, 22, 2.2))
        col = QVBoxLayout()
        col.setSpacing(0)
        self.l_et = QLabel(etiqueta)
        self.l_et.setStyleSheet(f"color: {TINTA2}; font-size: 12px; background: transparent;")
        self.l_val = QLabel("—")
        self.l_val.setStyleSheet(f"color: {TINTA}; font-size: 22px; font-weight: 800; background: transparent;")
        col.addWidget(self.l_et)
        col.addWidget(self.l_val)
        h.addWidget(cuadro)
        h.addLayout(col, 1)

    def poner(self, valor: str):
        self.l_val.setText(valor)



# --------------------------------------------------------------------------- pestañas (segmentos)
class Segmentos(QFrame):
    """Pestañas tipo «píldora» con contador: Pendientes 12 | Opcionales 4 | Ocultos 9 | Todos 80."""
    elegido = Signal(str)

    def __init__(self, opciones: list[tuple[str, str, str]]):
        """opciones: (clave, texto, color del contador)."""
        super().__init__()
        self.setObjectName("segmentos")
        self.setStyleSheet(
            "QFrame#segmentos { background: #EDF3EE; border-radius: 14px; }"
            "QPushButton#seg { background: transparent; border: none; border-radius: 11px; padding: 7px 14px;"
            " color: #3D5F4C; font-weight: 600; }"
            "QPushButton#seg:hover { color: #0D5A3C; background: #E3EEE6; }"
            "QPushButton#seg:checked { background: #FFFFFF; color: #0D5A3C; }")
        h = QHBoxLayout(self)
        h.setContentsMargins(4, 4, 4, 4)
        h.setSpacing(2)
        self.botones: dict[str, QPushButton] = {}
        self.textos = {}
        self.colores = {}
        for clave, texto, color in opciones:
            b = QPushButton(texto)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=clave: self.elegir(k, True))
            h.addWidget(b)
            self.botones[clave], self.textos[clave], self.colores[clave] = b, texto, color
        self.actual = opciones[0][0]
        self.elegir(self.actual, False)

    def elegir(self, clave: str, emitir: bool = True):
        if clave not in self.botones:
            return
        self.actual = clave
        for k, b in self.botones.items():
            b.setChecked(k == clave)
        if emitir:
            self.elegido.emit(clave)

    def poner_cuentas(self, cuentas: dict):
        for k, b in self.botones.items():
            n = cuentas.get(k)
            b.setText(self.textos[k] if n is None else f"{self.textos[k]}  {n}")
            b.setMinimumWidth(b.sizeHint().width())
