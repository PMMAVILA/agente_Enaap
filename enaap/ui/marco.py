"""Marco de las ventanas: sin la barra blanca de Windows.

* Ventana principal «integrada»: sin barra de titulo de Windows; minimizar, maximizar y cerrar van en la
  cabecera de Enaap con el estilo del tema. Se arrastra desde la cabecera (con el ajuste a media pantalla de
  Windows), doble clic maximiza o restaura y los bordes cambian el tamaño. Todo con las funciones nativas de Qt
  (startSystemMove / startSystemResize), que respetan Windows.
* Dialogos y la ventana principal «clasica»: la barra de Windows se pinta del color del tema (Windows 11 toma el
  color exacto; Windows 10, modo oscuro). Si Windows no lo permite, simplemente queda como estaba.
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

BORDE = 6                      # px sensibles para cambiar el tamaño
APLICADA = False               # la ventana principal se abrio integrada (para saber si hay que reiniciar)


# --------------------------------------------------------------------------- barra de Windows teñida
def _colorref(hex_color: str) -> int:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


def tenir_barra(w: QWidget) -> None:
    """Pinta la barra de titulo de Windows con el color del tema (sin efecto fuera de Windows)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        from . import tema
        hwnd = wintypes.HWND(int(w.winId()))
        dwm = ctypes.windll.dwmapi
        oscuro = ctypes.c_int(1 if tema.es_cristal() else 0)
        for atributo in (20, 19):                          # DWMWA_USE_IMMERSIVE_DARK_MODE (y el de 1809)
            if dwm.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(oscuro), ctypes.sizeof(oscuro)) == 0:
                break
        fondo = {"cristal": "#122019", "medianoche": "#0A1129", "paisaje": "#24211E"}.get(tema.actual(), "#F4F8F5")
        texto = "#16301F" if not tema.es_cristal() else "#ECF3EF"
        for atributo, valor in ((35, fondo), (36, texto), (34, fondo)):   # titulo, texto y borde (Windows 11)
            c = ctypes.c_uint(_colorref(valor))
            dwm.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(c), ctypes.sizeof(c))
    except Exception:
        pass


# --------------------------------------------------------------------------- ventana integrada
class BotonesVentana(QWidget):
    """Minimizar, maximizar/restaurar y cerrar, con el estilo de Enaap."""

    def __init__(self, ventana: "MarcoIntegrado"):
        super().__init__()
        self.marco = ventana
        h = QHBoxLayout(self)
        h.setContentsMargins(6, 0, 0, 0)
        h.setSpacing(2)
        self.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 10px; color: #3D5F4C;"
            " font-size: 15px; padding: 0; min-height: 32px; max-height: 32px; min-width: 38px; max-width: 38px; }"
            "QPushButton:hover { background: #EDF3EE; }"
            "QPushButton#cerrar:hover { background: rgb(229,83,75); color: rgb(255,255,255); }")
        self.b_min = QPushButton("—")
        self.b_max = QPushButton("☐")
        self.b_cerrar = QPushButton("✕", objectName="cerrar")
        for b, ayuda in ((self.b_min, "Minimizar"), (self.b_max, "Maximizar"), (self.b_cerrar, "Cerrar")):
            b.setToolTip(ayuda)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            h.addWidget(b)
        self.b_min.clicked.connect(lambda: self.marco.ventana.showMinimized())
        self.b_max.clicked.connect(self.marco.alternar_maximizado)
        self.b_cerrar.clicked.connect(lambda: self.marco.ventana.close())

    def actualizar(self, maximizado: bool) -> None:
        self.b_max.setText("❐" if maximizado else "☐")
        self.b_max.setToolTip("Restaurar" if maximizado else "Maximizar")


class MarcoIntegrado(QObject):
    """Quita la barra de Windows de `ventana` y le da arrastre, bordes y botones propios.
    `cabeceras`: widgets desde donde se arrastra la ventana (sus zonas vacias)."""

    def __init__(self, ventana: QWidget, raiz_layout, cabeceras: list[QWidget]):
        super().__init__(ventana)
        self.ventana = ventana
        self.raiz = raiz_layout
        self.cabeceras = list(cabeceras)
        self.maximizado = False
        self._normal: QRect | None = None
        ventana.setWindowFlags(ventana.windowFlags() | Qt.FramelessWindowHint | Qt.Window)
        ventana.setMouseTracking(True)
        ventana.installEventFilter(self)
        for c in self.cabeceras:
            c.installEventFilter(self)
        self.botones = BotonesVentana(self)
        self._margen(False)

    # --- maximizar propio: respeta la barra de tareas (Qt a veces la tapa con ventanas sin marco)
    def alternar_maximizado(self) -> None:
        v = self.ventana
        if self.maximizado:
            self.maximizado = False
            if self._normal is not None:
                v.setGeometry(self._normal)
        else:
            self._normal = v.geometry()
            pantalla = v.screen() or v.window().screen()
            if pantalla is not None:
                self.maximizado = True
                v.setGeometry(pantalla.availableGeometry())
        self._margen(self.maximizado)
        self.botones.actualizar(self.maximizado)

    def _margen(self, maximizado: bool) -> None:
        m = 0 if maximizado else BORDE                     # borde propio para cambiar el tamaño
        self.raiz.setContentsMargins(m, m, m, m)

    def _bordes(self, pos: QPoint) -> Qt.Edges:
        if self.maximizado:
            return Qt.Edges()
        r = self.ventana.rect()
        e = Qt.Edges()
        if pos.x() <= BORDE:
            e |= Qt.LeftEdge
        if pos.x() >= r.width() - BORDE:
            e |= Qt.RightEdge
        if pos.y() <= BORDE:
            e |= Qt.TopEdge
        if pos.y() >= r.height() - BORDE:
            e |= Qt.BottomEdge
        return e

    @staticmethod
    def _cursor(e) -> Qt.CursorShape:
        if e in (Qt.LeftEdge | Qt.TopEdge, Qt.RightEdge | Qt.BottomEdge):
            return Qt.SizeFDiagCursor
        if e in (Qt.RightEdge | Qt.TopEdge, Qt.LeftEdge | Qt.BottomEdge):
            return Qt.SizeBDiagCursor
        if e & (Qt.LeftEdge | Qt.RightEdge):
            return Qt.SizeHorCursor
        if e & (Qt.TopEdge | Qt.BottomEdge):
            return Qt.SizeVerCursor
        return Qt.ArrowCursor

    def eventFilter(self, obj, ev):
        t = ev.type()
        if obj is self.ventana:
            if t == QEvent.MouseMove and not ev.buttons():
                self.ventana.setCursor(self._cursor(self._bordes(ev.position().toPoint())))
            elif t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
                e = self._bordes(ev.position().toPoint())
                h = self.ventana.windowHandle()
                if e and h is not None:
                    h.startSystemResize(e)
                    return True
            elif t == QEvent.Leave:
                self.ventana.unsetCursor()
            return False
        # cabecera: arrastrar (con el ajuste a media pantalla de Windows) y doble clic para maximizar
        if t == QEvent.MouseButtonDblClick and ev.button() == Qt.LeftButton:
            self.alternar_maximizado()
            return True
        if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
            h = self.ventana.windowHandle()
            if h is None:
                return False
            if self.maximizado:                            # arrastrar desde maximizado: se restaura bajo el mouse
                g = ev.globalPosition().toPoint()
                ancho = self._normal.width() if self._normal else self.ventana.width() // 2
                prop = (g.x() - self.ventana.x()) / max(1, self.ventana.width())
                self.alternar_maximizado()
                self.ventana.move(int(g.x() - ancho * prop), max(0, g.y() - 20))
            h.startSystemMove()
            return True
        return False
