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

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QSize, Qt,
                            QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from .estilo import COLORS
from .iconos import pixmap

JADE, JADE_OSC, TINTA, TINTA2 = COLORS["accent"], COLORS["jade_dark"], COLORS["text"], COLORS["text_dim"]
SUAVE = QEasingCurve.OutCubic


PREFERENCIA = {"animaciones": "siempre"}          # siempre | windows | nunca (Configuracion → Avatar)


def poner_animaciones(valor: str) -> None:
    PREFERENCIA["animaciones"] = valor if valor in ("siempre", "windows", "nunca") else "siempre"


@lru_cache(maxsize=1)
def _windows_sin_animaciones() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        valor = ctypes.c_bool(True)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(valor), 0)   # CLIENTAREAANIMATION
        return not valor.value
    except Exception:
        return False


def movimiento_reducido() -> bool:
    """¿Mostrar todo sin animar? Por defecto se anima siempre (muchos equipos de oficina o de escritorio
    remoto tienen apagadas las animaciones de Windows y la app se veia «a saltos»)."""
    p = PREFERENCIA["animaciones"]
    if p == "nunca":
        return True
    if p == "windows":
        return _windows_sin_animaciones()
    return False


class _Transicion(QWidget):
    """Capa que desliza y funde la imagen de la vista que sale y la de la que entra."""

    def __init__(self, padre: QWidget, antes, despues, dx: int, dy: int = 0):
        super().__init__(padre)
        self.antes, self.despues, self.dx, self.dy, self.v = antes, despues, dx, dy, 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(padre.rect())
        self.show()
        self.raise_()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        v = self.v
        p.fillRect(self.rect(), QColor(COLORS["bg"]))          # tapa la vista real mientras anima
        if self.antes is not None and v < 1:
            p.setOpacity(1 - v)
            p.drawPixmap(int(-self.dx * 0.35 * v), int(-self.dy * 0.35 * v), self.antes)
        p.setOpacity(v)
        p.drawPixmap(int(self.dx * (1 - v)), int(self.dy * (1 - v)), self.despues)


def transicion(contenedor: QWidget, antes, ms: int = 280, dx: int = 36, dy: int = 0) -> None:
    """Cambio de vista suave: `antes` es la imagen (grab) de la vista anterior (o None); la nueva ya esta
    puesta. Se anima una imagen, asi que es fluido aunque la vista sea pesada."""
    if movimiento_reducido() or not contenedor.isVisible() or contenedor.width() < 10:
        return
    despues = contenedor.grab()
    capa = _Transicion(contenedor, antes, despues, dx, dy)
    a = QVariantAnimation(capa, startValue=0.0, endValue=1.0, duration=ms, easingCurve=QEasingCurve.OutCubic)
    a.valueChanged.connect(lambda v: (setattr(capa, "v", v), capa.update()))
    a.finished.connect(capa.deleteLater)
    a.start(QVariantAnimation.DeleteWhenStopped)


def entrar(w: QWidget, desplazar: int = 10, ms: int = 220) -> None:
    """Fundido + subida leve al mostrar una vista (sobre su imagen: fluido aunque sea pesada)."""
    if movimiento_reducido() or not w.isVisible():
        return
    transicion(w, None, ms=ms, dx=0, dy=desplazar)


def deslizar_entrada(w: QWidget, fin: QPoint, desde_x: int = 40, ms: int = 320) -> None:
    """Muestra una ventana flotante entrando desde la derecha con fundido (popups de casos)."""
    if movimiento_reducido():
        w.move(fin)
        w.show()
        return
    w.move(fin + QPoint(desde_x, 0))
    w.setWindowOpacity(0.0)
    w.show()
    a = QVariantAnimation(w, startValue=0.0, endValue=1.0, duration=ms, easingCurve=SUAVE)
    a.valueChanged.connect(lambda v: (w.setWindowOpacity(v), w.move(fin.x() + int(desde_x * (1 - v)), fin.y())))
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


# --------------------------------------------------------------------------- barra superior
class BarraSuperior(QFrame):
    """Menu horizontal en «pildora»: la seccion activa es una pildora jade oscura que se desliza.
    Misma interfaz que BarraLateral (agregar, elegir, poner_insignia, limpiar, elegido).
    Si no cabe, los botones quedan solo con icono (el nombre va en el tooltip)."""
    elegido = Signal(int)

    def __init__(self, izquierda: QWidget | None = None, derecha: QWidget | None = None):
        super().__init__()
        self.setObjectName("superior")
        self.setStyleSheet(
            "QFrame#superior { background: transparent; }"
            "QFrame#pildora { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 22px; }"
            "QPushButton#navtop { background: transparent; border: none; border-radius: 17px; padding: 0 12px;"
            " color: #3D5F4C; font-size: 13px; font-weight: 600; }"
            "QPushButton#navtop:hover { background: #EDF3EE; color: #0D5A3C; }"
            "QPushButton#navtop[activo=\"true\"] { color: #FFFFFF; background: transparent; }"
            "QPushButton#navtop[activo=\"true\"]:hover { background: transparent; }")
        from .tema import actual as _tema
        self._paisaje = _tema() == "paisaje"
        if self._paisaje:                # vidrio sobre paisaje: cada seccion es su propia pildora de vidrio
            self.setStyleSheet(
                "QFrame#superior { background: transparent; }"
                "QFrame#pildora { background: transparent; border: none; }"
                "QPushButton#navtop { background: rgba(255,255,255,0.16); border: 1px solid rgba(255,255,255,0.26);"
                " border-radius: 17px; padding: 0 14px; color: rgb(255,255,255); font-size: 13px; font-weight: 600;"
                " min-height: 34px; max-height: 34px; }"
                "QPushButton#navtop:hover { background: rgba(255,255,255,0.26); }"
                "QPushButton#navtop[activo=\"true\"] { background: transparent; border-color: rgba(255,255,255,0.10); }")
        h = QHBoxLayout(self)
        h.setContentsMargins(22, 14, 22, 6)
        h.setSpacing(14)
        self.izquierda, self.derecha = izquierda, derecha
        if izquierda:
            h.addWidget(izquierda)
        h.addStretch(1)
        self.pildora = QFrame(objectName="pildora")
        self.pildora.setFixedHeight(44)
        hp = QHBoxLayout(self.pildora)
        hp.setContentsMargins(4, 4, 4, 4)
        hp.setSpacing(2)
        self.zona = QWidget(self.pildora)
        self.zona.setStyleSheet("background: transparent;")
        self.zona_lay = QHBoxLayout(self.zona)
        self.zona_lay.setContentsMargins(0, 0, 0, 0)
        self.zona_lay.setSpacing(8 if self._paisaje else 2)
        hp.addWidget(self.zona)
        self.indicador = QFrame(self.zona)
        self.indicador.setStyleSheet("background: rgba(20,16,12,0.62); border-radius: 17px;" if self._paisaje
                                     else "background: #0D5A3C; border-radius: 17px;")
        self.indicador.lower()
        h.addWidget(self.pildora)
        h.addStretch(1)
        if derecha:
            h.addWidget(derecha)
        self.botones: list[QPushButton] = []
        self.textos: list[str] = []
        self.iconos: list[str] = []
        self.insignias: dict[int, QLabel] = {}
        self.actual = 0
        self.compacto = False
        self._anim = None
        self.al_elegir = None            # gancho opcional (p. ej. sonido de clic)

    def agregar(self, texto: str, icono: str, insignia: str = "") -> int:
        i = len(self.botones)
        b = QPushButton(f" {texto}")
        b.setObjectName("navtop")
        b.setCursor(Qt.PointingHandCursor)
        b.setIcon(_icono_nav(icono))
        b.setIconSize(QSize(16, 16))
        b.setFixedHeight(34)
        b.setToolTip(texto)
        b.clicked.connect(lambda _=False, k=i: self._clic(k))
        etq = QLabel(insignia, b)
        etq.setStyleSheet("background: #C0433C; color: #FFFFFF; border-radius: 8px; padding: 0 5px;"
                          " font-size: 10px; font-weight: 800; border: 2px solid #FFFFFF;")
        etq.setFixedHeight(18)
        etq.setAlignment(Qt.AlignCenter)
        etq.setVisible(bool(insignia))
        self.insignias[i] = etq
        self.zona_lay.addWidget(b)
        self.botones.append(b)
        self.textos.append(texto)
        self.iconos.append(icono)
        self._marcar(self.actual if self.botones else 0)
        QTimer.singleShot(0, self._ajustar)
        return i

    def limpiar(self) -> None:
        for b in self.botones:
            self.zona_lay.removeWidget(b)
            b.deleteLater()
        self.botones, self.textos, self.iconos, self.insignias, self.actual = [], [], [], {}, 0

    def poner_insignia(self, i: int, texto: str) -> None:
        if i in self.insignias:
            e = self.insignias[i]
            e.setText(texto)
            e.adjustSize()
            e.setVisible(bool(texto))
            self._ubicar_insignia(i)

    def _ubicar_insignia(self, i: int) -> None:
        e, b = self.insignias[i], self.botones[i]
        e.move(max(0, b.width() - e.width() + 2), -1)
        e.raise_()

    def _clic(self, i: int) -> None:
        if self.al_elegir:
            self.al_elegir(i)
        self.elegir(i)

    def _marcar(self, i: int) -> None:
        for k, b in enumerate(self.botones):
            activo = k == i
            b.setProperty("activo", activo)
            b.setIcon(icono_nav_color(self.iconos[k], "#FFFFFF" if activo or self._paisaje else "#3D5F4C"))
            # en modo compacto solo la seccion activa muestra su nombre
            b.setText(f" {self.textos[k]}" if (activo or not self.compacto) else "")
            b.setMinimumWidth(b.sizeHint().width() if b.text() else 34)
            b.style().unpolish(b)
            b.style().polish(b)

    def elegir(self, i: int, emitir: bool = True) -> None:
        if not (0 <= i < len(self.botones)):
            return
        self.actual = i
        self._marcar(i)
        self.indicador.setVisible(not self.botones[i].isHidden())
        self.zona_lay.activate()
        destino = self.botones[i].geometry()
        if self._anim:
            self._anim.stop()
        if movimiento_reducido() or not self.isVisible() or self.indicador.width() < 4:
            self.indicador.setGeometry(destino)
        else:
            self._anim = QPropertyAnimation(self.indicador, b"geometry", self, duration=340,
                                            easingCurve=_curva_pildora(), startValue=self.indicador.geometry(),
                                            endValue=destino)
            self._anim.start()
        if emitir:
            self.elegido.emit(i)

    # --- tamaño: modo compacto si no cabe
    def _ancho_necesario(self, compacto: bool) -> int:
        fm = self.fontMetrics()
        total = 8 + 2 * max(0, len(self.botones) - 1)
        for b, t in zip(self.botones, self.textos):
            if not b.isHidden():
                total += (16 + 24) if compacto else (16 + 24 + fm.horizontalAdvance(" " + t) + 4)
        otros = sum(w.sizeHint().width() for w in (self.izquierda, self.derecha) if w) + 44 + 14 * 2
        return total + otros

    def _ajustar(self) -> None:
        self.compacto = self._ancho_necesario(False) > self.width()
        self._marcar(self.actual)
        QTimer.singleShot(0, self._reubicar)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._ajustar()

    def showEvent(self, e):
        super().showEvent(e)
        self._ajustar()

    def _reubicar(self):
        if self.botones and (not self._anim or self._anim.state() != QPropertyAnimation.Running):
            self.indicador.setGeometry(self.botones[self.actual].geometry())
        if self.botones:
            for i in self.insignias:
                self._ubicar_insignia(i)


def _curva_pildora() -> QEasingCurve:
    c = QEasingCurve(QEasingCurve.OutBack)
    c.setOvershoot(0.9)
    return c


def icono_nav_color(nombre: str, color: str):
    from .iconos import icono
    return icono(nombre, color, 16)


def _icono_nav(nombre: str):
    from .iconos import icono
    return icono(nombre, "#3D5F4C", 18)


# --------------------------------------------------------------------------- aviso (toast)
class Aviso(QFrame):
    """Aviso en pildora oscura, centrado abajo, con accion opcional (Deshacer). Sube con un fundido
    y se va solo. `al_mostrar` es un gancho opcional (p. ej. un sonido suave)."""

    def __init__(self, padre: QWidget):
        super().__init__(padre)
        self.setObjectName("aviso")
        self.setStyleSheet("QFrame#aviso { background: #16301F; border-radius: 20px; }"
                           "QLabel { color: #FFFFFF; font-size: 13px; font-weight: 600; background: transparent; }"
                           "QPushButton { background: rgba(255,255,255,0.12); color: #FFFFFF; font-weight: 700;"
                           " font-size: 13px; border: none; padding: 6px 14px; border-radius: 13px; }"
                           "QPushButton:hover { background: rgba(127,224,176,0.28); }")
        sombra = QGraphicsDropShadowEffect(self, blurRadius=28, offset=QPointF(0, 8), color=QColor(13, 90, 60, 70))
        self.setGraphicsEffect(sombra)
        h = QHBoxLayout(self)
        h.setContentsMargins(18, 8, 8, 8)
        h.setSpacing(12)
        self.ic = QLabel()
        self.ic.setPixmap(pixmap("check", "#7FE0B0", 16, 2.6))
        self.texto = QLabel()
        self.boton = QPushButton("Deshacer")
        self.boton.setCursor(Qt.PointingHandCursor)
        self.boton.clicked.connect(self._accion_click)
        h.addWidget(self.ic)
        h.addWidget(self.texto)
        h.addWidget(self.boton)
        self._accion = None
        self._anim = None
        self.al_mostrar = None
        self.t = QTimer(self, singleShot=True, timeout=self.ocultar)
        self.hide()

    def _destino(self) -> QPoint:
        p = self.parentWidget()
        return QPoint((p.width() - self.width()) // 2, p.height() - self.height() - 26)

    def mostrar(self, texto: str, accion=None, etiqueta: str = "Deshacer", segundos: float = 5):
        self.texto.setText(texto)
        self._accion = accion
        self.boton.setText(etiqueta)
        self.boton.setVisible(accion is not None)
        self.setFixedHeight(44)
        self.adjustSize()
        fin = self._destino()
        self.raise_()
        ya_visible = self.isVisible()
        self.show()
        if self.al_mostrar:
            self.al_mostrar()
        if movimiento_reducido() or ya_visible:
            self.move(fin)
        else:
            if self._anim:
                self._anim.stop()
            self._anim = QPropertyAnimation(self, b"pos", self, duration=360, easingCurve=_curva_pildora(),
                                            startValue=fin + QPoint(0, 30), endValue=fin)
            self._anim.start()
        self.t.start(int(segundos * 1000))

    def _accion_click(self):
        fn, self._accion = self._accion, None
        self.ocultar()
        if fn:
            fn()

    def ocultar(self):
        self.t.stop()
        if not self.isVisible():
            return
        if movimiento_reducido():
            self.hide()
            return
        if self._anim:
            self._anim.stop()
        self._anim = QPropertyAnimation(self, b"pos", self, duration=220, easingCurve=QEasingCurve.InCubic,
                                        startValue=self.pos(), endValue=self.pos() + QPoint(0, 40))
        self._anim.finished.connect(self.hide)
        self._anim.start()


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


class Sparkline(QWidget):
    """Linea suave con area debajo y punto final resaltado. Se dibuja de izquierda a derecha al cambiar."""

    def __init__(self, color: str = JADE, relleno: str = "#33188A5C", ancho: int = 92, alto: int = 34):
        super().__init__()
        self.setFixedSize(ancho, alto)
        self.color, self.relleno = QColor(color), QColor(relleno)
        self.valores: list[float] = []
        self._avance = 1.0
        self.setAttribute(Qt.WA_TranslucentBackground)

    def poner(self, valores: list[float]) -> None:
        valores = [float(v) for v in valores]
        if valores == self.valores:
            return
        self.valores = valores
        if movimiento_reducido() or not self.isVisible():
            self._avance = 1.0
            self.update()
            return
        a = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=700, easingCurve=SUAVE)
        a.valueChanged.connect(lambda v: (setattr(self, "_avance", v), self.update()))
        a.start(QVariantAnimation.DeleteWhenStopped)

    def paintEvent(self, _):
        if len(self.valores) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, m = self.width(), self.height(), 4
        hi = max(self.valores) or 1
        n = len(self.valores)
        pts = [QPointF(m + (w - 2 * m) * k / (n - 1), h - m - (h - 2 * m) * v / hi) for k, v in enumerate(self.valores)]
        corte = m + (w - 2 * m) * self._avance
        linea = QPainterPath(pts[0])
        for a, b in zip(pts, pts[1:]):
            cx = (a.x() + b.x()) / 2
            linea.cubicTo(QPointF(cx, a.y()), QPointF(cx, b.y()), b)
        area = QPainterPath(linea)
        area.lineTo(QPointF(pts[-1].x(), h))
        area.lineTo(QPointF(pts[0].x(), h))
        area.closeSubpath()
        p.setClipRect(QRectF(0, 0, corte, h))
        p.fillPath(area, self.relleno)
        p.setPen(QPen(self.color, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(linea)
        if self._avance >= 0.99:
            p.setPen(Qt.NoPen)
            p.setBrush(self.color)
            p.drawEllipse(pts[-1], 3.2, 3.2)


def contar(etiqueta: QLabel, desde: int, hasta: int, sufijo: str = "", ms: int = 650) -> None:
    """Los numeros suben (o bajan) contando hasta su valor."""
    if movimiento_reducido() or desde == hasta or not etiqueta.isVisible():
        etiqueta.setText(f"{hasta}{sufijo}")
        return
    etiqueta.setText(f"{desde}{sufijo}")               # parte de su valor (no de «—»)
    a = QVariantAnimation(etiqueta, startValue=float(desde), endValue=float(hasta), duration=ms, easingCurve=SUAVE)
    a.valueChanged.connect(lambda v: etiqueta.setText(f"{int(round(v))}{sufijo}"))
    a.start(QVariantAnimation.DeleteWhenStopped)


class Mosaico(QFrame):
    """Tarjeta de indicador: icono y etiqueta arriba, cifra grande que cuenta al cambiar, nota abajo y
    mini grafico opcional. `oscuro=True` es la tarjeta destacada (jade oscuro). Se eleva al pasar el mouse."""

    def __init__(self, icono: str, fondo: str, color: str, etiqueta: str, oscuro: bool = False):
        super().__init__()
        self.setObjectName("tarjeta")
        self.oscuro = oscuro
        tinta, tinta2 = ("#FFFFFF", "#BFE3CF") if oscuro else (TINTA, TINTA2)
        fondo_tarjeta = ("QFrame#tarjeta { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #13704B,"
                         " stop:1 #0D5A3C); border: none; border-radius: 20px; }") if oscuro else \
            "QFrame#tarjeta { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 20px; }"
        self.setStyleSheet(fondo_tarjeta + "QLabel { background: transparent; }")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(104)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 16, 14)
        v.setSpacing(4)
        arriba = QHBoxLayout()
        arriba.setSpacing(8)
        cuadro = QLabel()
        cuadro.setFixedSize(26, 26)
        cuadro.setAlignment(Qt.AlignCenter)
        cuadro.setStyleSheet(f"background: {'rgba(255,255,255,0.14)' if oscuro else fondo}; border-radius: 9px;")
        cuadro.setPixmap(pixmap(icono, "#7FE0B0" if oscuro else color, 15, 2.4))
        self.l_et = QLabel(etiqueta)
        self.l_et.setStyleSheet(f"color: {tinta2}; font-size: 12px; font-weight: 600;")
        arriba.addWidget(cuadro)
        arriba.addWidget(self.l_et, 1)
        v.addLayout(arriba)
        medio = QHBoxLayout()
        medio.setSpacing(8)
        self.l_val = QLabel("—")
        self.l_val.setStyleSheet(f"color: {tinta}; font-size: 26px; font-weight: 800;")
        medio.addWidget(self.l_val, 1, Qt.AlignBottom)
        self.grafico = Sparkline("#7FE0B0" if oscuro else color, "#337FE0B0" if oscuro else "#26" + color.lstrip("#"))
        self.grafico.hide()
        medio.addWidget(self.grafico, 0, Qt.AlignBottom)
        v.addLayout(medio)
        self.l_nota = QLabel()
        self.l_nota.setStyleSheet(f"color: {tinta2}; font-size: 11px;")
        self.l_nota.hide()
        v.addWidget(self.l_nota)
        self._num: int | None = None
        self._sombra = QGraphicsDropShadowEffect(self, blurRadius=0, offset=QPointF(0, 0),
                                                 color=QColor(13, 90, 60, 60))
        self.setGraphicsEffect(self._sombra)
        self._anim_sombra = None

    def poner(self, valor: str, nota: str | None = None):
        import re
        m = re.match(r"^(\d+)(.*)$", valor or "")
        if m:
            nuevo, suf = int(m.group(1)), m.group(2)
            desde = self._num if self._num is not None else 0
            self._num = nuevo
            contar(self.l_val, desde, nuevo, suf)
        else:
            self._num = None
            self.l_val.setText(valor)
        if nota is not None:
            self.l_nota.setText(nota)
            self.l_nota.setVisible(bool(nota))

    def compactar(self):
        """Version baja (para Hoy): menos relleno y cifra algo menor."""
        self.setMinimumHeight(82)
        self.layout().setContentsMargins(16, 10, 14, 10)
        self.layout().setSpacing(2)
        tinta = "#FFFFFF" if self.oscuro else TINTA
        self.l_val.setStyleSheet(f"color: {tinta}; font-size: 22px; font-weight: 800;")
        self.grafico.setFixedSize(84, 28)

    def poner_serie(self, valores: list[float]):
        self.grafico.setVisible(len(valores) >= 2 and any(valores))
        self.grafico.poner(valores)

    # elevacion al pasar el mouse
    def _elevar(self, arriba: bool):
        if movimiento_reducido():
            return
        if self._anim_sombra:
            self._anim_sombra.stop()
        ini = self._sombra.blurRadius()
        fin = 26.0 if arriba else 0.0
        a = QVariantAnimation(self, startValue=ini, endValue=fin, duration=180, easingCurve=SUAVE)
        a.valueChanged.connect(lambda r: (self._sombra.setBlurRadius(r), self._sombra.setOffset(0, r / 4)))
        a.start()
        self._anim_sombra = a

    def enterEvent(self, e):
        self._elevar(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._elevar(False)
        super().leaveEvent(e)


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
