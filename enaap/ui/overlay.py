"""
Avatar Enaap como overlay del escritorio.

Interacciones:
  - arrastrar con clic izquierdo  -> lo levantas (cuelga, patalea); al soltar cae
    con un "plop". Si lo lanzas rapido sale volando con gravedad y rebota.
  - clic izquierdo corto           -> cosquillas (se alegra)
  - pasar el mouse de lado a lado  -> caricia (corazones)
  - clic derecho                   -> golpe (se marea; 3 seguidos = se enoja)
  - doble clic                     -> abre el panel
  - clic central / Ctrl+clic der.  -> menu
  - Ctrl + rueda                   -> cambia el tamaño
"""

from __future__ import annotations

import math
import sys
import random
import time

from PIL.ImageQt import ImageQt
from PySide6.QtCore import QPoint, QPointF, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from .capas import BANDERAS_FONDO, fijar_capa
from .globo import Globo
from .mascota import EnaapRender

GRAVEDAD = 2600.0       # px/s^2
UMBRAL_LANZAR = 900.0   # px/s

FRASES_CLIC = ["¡Jiji, cosquillas!", "¿Me necesitas? Doble clic y abro el panel.",
               "¡Aquí estoy!", "Sigo vigilando tus pendientes 👀", "¡Hola! 😊"]
FRASES_CARICIA = ["Mmm… qué rico 💗", "¡Gracias! Me encantan los mimos", "♥ ♥ ♥",
                  "Así da gusto trabajar"]
FRASES_GOLPE = ["¡Auch!", "¡Oye! Eso dolió", "¿Y eso por qué? 😵", "Ay, ay…"]
FRASES_ENOJO = ["¡Ya basta! 😠", "¡Me voy a enojar en serio!", "Grrr… respeto, por favor"]
FRASES_LEVANTAR = ["¡Wiii! ¡Bájame!", "¡Me mareo aquí arriba!", "¿A dónde vamos?"]
FRASES_LANZAR = ["¡Aaaaah!", "¡Vuelooo!", "¡Cuidadoooo!"]


class Overlay(QWidget):
    abrir_panel = Signal()
    pedir_menu = Signal(QPoint)
    pedir_barra = Signal()            # Ctrl+clic: barra rapida de opciones
    interaccion = Signal(str)

    def __init__(self, tam: int = 150):
        # Vive al fondo, sobre el escritorio: no tapa tus ventanas ni roba el foco.
        # Solo pasa al frente (llamar_atencion) cuando vence un recordatorio.
        super().__init__(None, BANDERAS_FONDO)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setCursor(Qt.OpenHandCursor)
        self.render_ = EnaapRender(tam)
        self.globo = Globo()
        self.globo.cerrado.connect(lambda: self.en_frente and self.al_fondo())
        self.en_frente = False
        self.t_volver = QTimer(self, singleShot=True, timeout=self.al_fondo)
        self._t_capa = 0.0
        self._pix: QPixmap | None = None
        self._aplicar_tam(tam)

        # arrastre / fisica
        self._presionado = False
        self._arrastrando = False
        self._off = QPoint()
        self._t_press = 0.0
        self._hist: list[tuple[float, QPointF]] = []
        self._vel = QPointF(0, 0)
        self._volando = False
        self._pos_f = QPointF(0, 0)
        self._t_ult = time.time()

        # caricias
        self._dir_x = 0
        self._cambios: list[float] = []
        self._ult_mouse = QPoint()
        self._ult_caricia = 0.0

        # ánimo / estado
        self._ult_interaccion = time.time()
        self._puede_dormir = True
        self._enojado_hasta = 0.0
        self._particulas: list[dict] = []
        self._ultimo_estado = "tranquilo"

        self.timer = QTimer(self, timeout=self._tick)
        self.timer.start(60)

    # ------------------------------------------------------------------ tamaño
    def _aplicar_tam(self, tam: int) -> None:
        tam = max(90, min(260, tam))
        viejo = self.render_
        self.render_ = EnaapRender(tam)
        for k in ("agit", "enojado", "triste", "dormido", "tema"):
            setattr(self.render_, k, getattr(viejo, k))
        self.tam = tam
        self.margen_sup = int(tam * 0.3)
        self.setFixedSize(tam, tam + self.margen_sup)

    def cambiar_tam(self, tam: int) -> None:
        centro_base = self.geometry().center().x(), self.geometry().bottom()
        self._aplicar_tam(tam)
        self.move(centro_base[0] - self.width() // 2, centro_base[1] - self.height())

    @property
    def cabeza(self) -> QPoint:
        return self.mapToGlobal(QPoint(self.width() // 2, self.margen_sup + int(self.tam * 0.2)))

    # ------------------------------------------------------------------ API
    def decir(self, texto: str, segundos: int = 6, acciones=None, urgente: bool = False) -> None:
        # no tapar un globo con botones (recordatorio pendiente de respuesta) con charla
        if not acciones and self.globo.isVisible() and self.globo.botones.count():
            return
        self.globo.mostrar(texto, segundos, acciones, urgente)
        self.globo.ubicar(self.cabeza, self.screen())

    def aplicar_animo(self, animo) -> None:
        r = self.render_
        r.agit = animo.agit
        r.triste = animo.estado == "triste"
        self._puede_dormir = animo.estado in ("feliz", "tranquilo")
        if animo.estado == "alerta" and self._ultimo_estado != "alerta":
            self._particula("!", 3)
        self._ultimo_estado = animo.estado

    def _capa(self, arriba: bool) -> None:
        self.en_frente = arriba
        self.globo.al_frente = arriba
        fijar_capa(self, arriba)
        fijar_capa(self.globo, arriba)

    def al_fondo(self) -> None:
        self.t_volver.stop()
        self._capa(False)

    def llamar_atencion(self, segundos: int = 90) -> None:
        """Recordatorio: salta al frente de todas las ventanas, salta y tiembla.
        Vuelve al fondo cuando se responde/cierra el globo o tras `segundos`."""
        self._despertar()
        self.show()
        self._capa(True)
        self.t_volver.start(segundos * 1000)
        self.render_.reaccion("sorpresa", 18)
        self._particula("!", 4)
        QTimer.singleShot(450, lambda: self.render_.reaccion("sorpresa", 14))
        QApplication.beep()

    def celebrar(self) -> None:
        self._despertar()
        self.render_.reaccion("feliz", 18)
        self._particula("★", 6)

    def posicion_inicial(self, pos: list | None) -> None:
        geo = QGuiApplication.primaryScreen().availableGeometry()
        if pos and len(pos) == 2 and any(s.availableGeometry().contains(QPoint(*pos))
                                         for s in QGuiApplication.screens()):
            self.move(*pos)
        else:
            self.move(geo.right() - self.width() - 40, geo.bottom() - self.height() - 10)
        self._pos_f = QPointF(self.pos())

    # ------------------------------------------------------------------ eventos mouse
    def mousePressEvent(self, e):
        self._despertar()
        if e.button() == Qt.LeftButton and e.modifiers() & Qt.ControlModifier:
            self.pedir_barra.emit()
            return
        if e.button() == Qt.LeftButton:
            self._presionado = True
            self._volando = False
            self._off = e.globalPosition().toPoint() - self.pos()
            self._t_press = time.time()
            self._hist = [(time.time(), e.globalPosition())]
            self.setCursor(Qt.ClosedHandCursor)
        elif e.button() == Qt.RightButton:
            if e.modifiers() & Qt.ControlModifier:
                self.pedir_menu.emit(e.globalPosition().toPoint())
            else:
                self._golpe()
        elif e.button() == Qt.MiddleButton:
            self.pedir_menu.emit(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        gp = e.globalPosition()
        if self._presionado:
            if not self._arrastrando:
                if (gp.toPoint() - self._hist[0][1].toPoint()).manhattanLength() > 6:
                    self._arrastrando = True
                    self.render_.levantado = True
                    self.interaccion.emit("levantar")
                    if random.random() < 0.5:
                        self.decir(random.choice(FRASES_LEVANTAR), 3)
            if self._arrastrando:
                nueva = gp.toPoint() - self._off
                dx = nueva.x() - self.x()
                self.render_.tilt_x = max(-1.0, min(1.0, self.render_.tilt_x + dx * 0.02))
                self.move(nueva)
                self._pos_f = QPointF(nueva)
                self._hist.append((time.time(), gp))
                self._hist = self._hist[-6:]
            return
        self._detectar_caricia(e.position().toPoint())

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self._presionado:
            return
        self._presionado = False
        self.setCursor(Qt.OpenHandCursor)
        if self._arrastrando:
            self._arrastrando = False
            self.render_.levantado = False
            v = self._velocidad()
            if math.hypot(v.x(), v.y()) > UMBRAL_LANZAR:
                self._vel = v
                self._volando = True
                self.decir(random.choice(FRASES_LANZAR), 2)
                self.interaccion.emit("lanzar")
            else:
                self.render_.aterrizar(0.7)       # plop
                self.interaccion.emit("soltar")
        elif time.time() - self._t_press < 0.3:
            QTimer.singleShot(260, self._clic_simple)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._doble = time.time()
            self.abrir_panel.emit()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.cambiar_tam(self.tam + (10 if e.angleDelta().y() > 0 else -10))
            self.interaccion.emit("tam")

    def enterEvent(self, e):
        self._despertar(suave=True)

    # ------------------------------------------------------------------ reacciones
    def _clic_simple(self):
        if time.time() - getattr(self, "_doble", 0) < 0.5:
            return
        self.render_.reaccion("feliz", 10)
        self._particula("♪", 2)
        if random.random() < 0.6:
            self.decir(random.choice(FRASES_CLIC), 3)
        self.interaccion.emit("clic")

    def _golpe(self):
        r = self.render_
        r.reaccion("golpe")
        self._particula("★", 3)
        self.interaccion.emit("golpe")
        if r.golpes_recientes >= 3:
            r.enojado = True
            self._enojado_hasta = time.time() + 8
            self.decir(random.choice(FRASES_ENOJO), 4, urgente=True)
        elif random.random() < 0.7:
            self.decir(random.choice(FRASES_GOLPE), 2)

    def _detectar_caricia(self, p: QPoint):
        dx = p.x() - self._ult_mouse.x()
        self._ult_mouse = p
        if abs(dx) < 3:
            return
        d = 1 if dx > 0 else -1
        ahora = time.time()
        if d != self._dir_x:
            self._dir_x = d
            self._cambios = [t for t in self._cambios if ahora - t < 1.6] + [ahora]
            if len(self._cambios) >= 4 and ahora - self._ult_caricia > 1.2:
                self._ult_caricia = ahora
                self._cambios.clear()
                self._despertar()
                self.render_.reaccion("caricia", 18)
                self.render_.enojado = False
                self._particula("♥", 4)
                if random.random() < 0.5:
                    self.decir(random.choice(FRASES_CARICIA), 3)
                self.interaccion.emit("caricia")

    def _despertar(self, suave: bool = False):
        self._ult_interaccion = time.time()
        if self.render_.dormido and not suave:
            self.render_.dormido = False
            self.render_.reaccion("sorpresa", 8)
        elif not suave:
            self.render_.dormido = False

    def _particula(self, simbolo: str, n: int = 3):
        for _ in range(n):
            self._particulas.append({
                "s": simbolo, "x": self.width() / 2 + random.uniform(-self.tam * .3, self.tam * .3),
                "y": self.margen_sup + self.tam * 0.25, "vx": random.uniform(-25, 25),
                "vy": random.uniform(-90, -50), "vida": 1.0})

    # ------------------------------------------------------------------ bucle
    def _velocidad(self) -> QPointF:
        if len(self._hist) < 2:
            return QPointF(0, 0)
        (t0, p0), (t1, p1) = self._hist[0], self._hist[-1]
        dt = max(0.016, t1 - t0)
        return QPointF((p1.x() - p0.x()) / dt, (p1.y() - p0.y()) / dt)

    def _fisica(self, dt: float):
        geo = self.screen().availableGeometry()
        self._vel.setY(self._vel.y() + GRAVEDAD * dt)
        self._pos_f += self._vel * dt
        x, y = self._pos_f.x(), self._pos_f.y()
        suelo = geo.bottom() - self.height() + 1
        if x < geo.left():
            x, self._vel = geo.left(), QPointF(-self._vel.x() * 0.6, self._vel.y())
        if x > geo.right() - self.width():
            x, self._vel = geo.right() - self.width(), QPointF(-self._vel.x() * 0.6, self._vel.y())
        if y < geo.top():
            y, self._vel = geo.top(), QPointF(self._vel.x(), -self._vel.y() * 0.5)
        if y >= suelo:
            y = suelo
            impacto = abs(self._vel.y())
            self.render_.aterrizar(min(1.0, impacto / 1500))
            if impacto > 350:
                self._vel = QPointF(self._vel.x() * 0.7, -impacto * 0.38)
            else:
                self._volando = False
                self._vel = QPointF(0, 0)
                if random.random() < 0.6:
                    self.decir("¡Uf! Aterricé 😵‍💫", 2)
        self._pos_f = QPointF(x, y)
        self.move(int(x), int(y))

    def _tick(self):
        ahora = time.time()
        # reafirmar la capa del fondo (otras ventanas pueden reordenar el z-order)
        if not self.en_frente and not self._arrastrando and ahora - self._t_capa > 3:
            self._t_capa = ahora
            if sys.platform == "win32":
                fijar_capa(self, False)
        dt = min(0.05, ahora - self._t_ult)
        self._t_ult = ahora
        r = self.render_
        if self._volando:
            self._fisica(dt)
        if r.enojado and ahora > self._enojado_hasta:
            r.enojado = False
        if self._puede_dormir and not r.dormido and ahora - self._ult_interaccion > 600:
            r.dormido = True
        if r.dormido and r.t % 30 == 0:
            self._particula("z", 1)

        # mirar al cursor
        c = QCursor.pos()
        centro = self.mapToGlobal(QPoint(self.width() // 2, self.margen_sup + self.tam // 2))
        dx, dy = c.x() - centro.x(), c.y() - centro.y()
        if abs(dx) < 500 and abs(dy) < 500:
            r.mirar(dx / self.tam, dy / self.tam)
        else:
            r.mirar(0, 0)

        r.avanzar()
        self._pix = QPixmap.fromImage(ImageQt(r.frame()))
        for p in self._particulas:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["vida"] -= dt * 0.7
        self._particulas = [p for p in self._particulas if p["vida"] > 0]
        if self.globo.isVisible():
            self.globo.ubicar(self.cabeza, self.screen())
        activo = self._arrastrando or self._volando or r.react or self._particulas
        # en reposo basta ~9 cuadros/s (la respiracion es lenta); rapido solo al interactuar
        self.timer.setInterval(40 if activo else (200 if r.dormido else 110))
        self.update()

    def poner_foco(self, fin) -> None:
        """Muestra la cuenta regresiva del bloque de concentracion (None la quita)."""
        self.foco_fin = fin
        self.update()

    def _pintar_foco(self, p: QPainter) -> None:
        import datetime as _dt
        resto = max(0, int((self.foco_fin - _dt.datetime.now()).total_seconds()))
        texto = f"Concentrado {resto // 60:02d}:{resto % 60:02d}"
        f = QFont("Archivo")
        f.setPixelSize(max(10, int(self.tam * 0.085)))
        f.setBold(True)
        p.setFont(f)
        ancho = p.fontMetrics().horizontalAdvance(texto) + int(self.tam * 0.12)
        alto = int(self.tam * 0.14)
        x = (self.width() - ancho) // 2
        y = self.margen_sup + int(self.tam * 0.93) - alto // 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(22, 48, 31, 225))
        p.drawRoundedRect(QRect(x, y, ancho, alto), alto / 2, alto / 2)
        p.setPen(QColor("#7FE0B0"))
        p.drawText(QRect(x, y, ancho, alto), Qt.AlignCenter, texto)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._pix:
            p.drawPixmap(0, self.margen_sup, self._pix)
        if getattr(self, "foco_fin", None):
            self._pintar_foco(p)
        colores = {"♥": "#E2557A", "★": "#F2B53A", "!": "#C0433C", "z": "#7A8590", "♪": "#8A6BD1"}
        for part in self._particulas:
            col = QColor(colores.get(part["s"], "#555"))
            col.setAlphaF(max(0.0, min(1.0, part["vida"])))
            p.setPen(col)
            f = QFont()
            f.setPixelSize(int(self.tam * (0.16 if part["s"] != "z" else 0.12)))
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRect(int(part["x"]) - 20, int(part["y"]) - 20, 40, 40), Qt.AlignCenter,
                       part["s"])
