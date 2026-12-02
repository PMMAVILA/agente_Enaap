"""Piezas del tema «Cristal oscuro»: menu vertical flotante (dock), medidor semicircular de la meta y
tarjetas del equipo (una por persona, con su avance en anillo)."""

from __future__ import annotations

import html

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QConicalGradient, QFont, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from .modernos import movimiento_reducido


def _icono(nombre: str, color: str, tam: int = 18):
    from .iconos import icono
    return icono(nombre, color, tam)


# --------------------------------------------------------------------------- dock lateral
class Dock(QFrame):
    """Menu vertical flotante con iconos: la seccion activa es un circulo jade que se desliza; los
    nombres salen al pasar el mouse y los avisos van en globitos. Misma interfaz que BarraSuperior."""
    elegido = Signal(int)

    def __init__(self):
        super().__init__()
        self.setObjectName("dock")
        self.setFixedWidth(64)
        self.setStyleSheet(
            "QFrame#dock { background: transparent; }"
            "QFrame#pista { background: rgba(8,16,13,0.55); border: 1px solid rgba(255,255,255,0.10);"
            " border-radius: 28px; }"
            "QPushButton#doc { background: transparent; border: none; border-radius: 21px; padding: 0;"
            " min-height: 42px; max-height: 42px; }"
            "QPushButton#doc:hover { background: rgba(255,255,255,0.10); }"
            "QPushButton#doc[activo=\"true\"]:hover { background: transparent; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        self.pista = QFrame(objectName="pista")
        self.pista.setFixedWidth(56)
        sombra = QGraphicsDropShadowEffect(self.pista, blurRadius=30, offset=QPointF(0, 10), color=QColor(0, 0, 0, 120))
        self.pista.setGraphicsEffect(sombra)
        v.addWidget(self.pista, 0, Qt.AlignHCenter | Qt.AlignTop)
        v.addStretch(1)
        self.zona = QVBoxLayout(self.pista)
        self.zona.setContentsMargins(7, 10, 7, 10)
        self.zona.setSpacing(6)
        self.indicador = QFrame(self.pista)
        self.indicador.setStyleSheet("background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #3CC78B,"
                                     " stop:1 #1E9E6A); border-radius: 21px;")
        self.indicador.lower()
        self.botones: list[QPushButton] = []
        self.textos: list[str] = []
        self.iconos: list[str] = []
        self.insignias: dict[int, QLabel] = {}
        self.actual = 0
        self._anim = None
        self.al_elegir = None

    def agregar(self, texto: str, icono: str, insignia: str = "") -> int:
        i = len(self.botones)
        b = QPushButton(objectName="doc")
        b.setFixedSize(42, 42)
        b.setIconSize(QSize(19, 19))
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(texto)
        b.clicked.connect(lambda _=False, k=i: self._clic(k))
        etq = QLabel(insignia, b)
        etq.setStyleSheet("background: #E5534B; color: #FFFFFF; border-radius: 8px; padding: 0 4px;"
                          " font-size: 10px; font-weight: 800; border: 2px solid #0E1814;")
        etq.setFixedHeight(17)
        etq.setAlignment(Qt.AlignCenter)
        etq.setVisible(bool(insignia))
        self.insignias[i] = etq
        self.zona.addWidget(b, 0, Qt.AlignHCenter)
        self.botones.append(b)
        self.textos.append(texto)
        self.iconos.append(icono)
        self._marcar(self.actual)
        QTimer.singleShot(0, self._reubicar)
        return i

    def limpiar(self) -> None:
        for b in self.botones:
            self.zona.removeWidget(b)
            b.deleteLater()
        self.botones, self.textos, self.iconos, self.insignias, self.actual = [], [], [], {}, 0

    def poner_insignia(self, i: int, texto: str) -> None:
        if i in self.insignias:
            e = self.insignias[i]
            e.setText(texto)
            e.adjustSize()
            e.setMinimumWidth(17)
            e.setVisible(bool(texto))
            e.move(max(0, 42 - e.width() + 3), -3)
            e.raise_()

    def _clic(self, i: int) -> None:
        if self.al_elegir:
            self.al_elegir(i)
        self.elegir(i)

    def _marcar(self, i: int) -> None:
        for k, b in enumerate(self.botones):
            activo = k == i
            b.setProperty("activo", activo)
            b.setIcon(_icono(self.iconos[k], "#FFFFFF" if activo else "#A7BEB1", 19))
            b.style().unpolish(b)
            b.style().polish(b)

    def elegir(self, i: int, emitir: bool = True) -> None:
        if not (0 <= i < len(self.botones)):
            return
        self.actual = i
        self._marcar(i)
        self.zona.activate()
        destino = self.botones[i].geometry()
        self.indicador.setVisible(not self.botones[i].isHidden())
        if self._anim:
            self._anim.stop()
        if movimiento_reducido() or not self.isVisible() or self.indicador.width() < 4:
            self.indicador.setGeometry(destino)
        else:
            c = QEasingCurve(QEasingCurve.OutBack)
            c.setOvershoot(0.8)
            self._anim = QPropertyAnimation(self.indicador, b"geometry", self, duration=320, easingCurve=c,
                                            startValue=self.indicador.geometry(), endValue=destino)
            self._anim.start()
        if emitir:
            self.elegido.emit(i)

    def _reubicar(self):
        if self.botones and (not self._anim or self._anim.state() != QPropertyAnimation.Running):
            self.indicador.setGeometry(self.botones[self.actual].geometry())
        for i in self.insignias:
            if self.insignias[i].isVisible():
                self.poner_insignia(i, self.insignias[i].text())

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._reubicar)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._reubicar)


# --------------------------------------------------------------------------- medidor de meta
class Medidor(QWidget):
    """Medidor semicircular (240°) con degradado jade→turquesa, perilla y el porcentaje grande.
    Misma interfaz que Anillo: poner(valor 0..1, texto, subtexto)."""

    def __init__(self, ancho: int = 170, alto: int = 120):
        super().__init__()
        self.setFixedSize(ancho, alto)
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
            self._a = QVariantAnimation(self, startValue=self._mostrado, endValue=valor, duration=900,
                                        easingCurve=QEasingCurve.OutCubic)
            self._a.valueChanged.connect(lambda v: (setattr(self, "_mostrado", v), self.update()))
            self._a.start()
        self.valor = valor

    def paintEvent(self, _):
        import math
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        grosor = 11
        lado = min(w - 2 * grosor, (h - 6) * 1.35)
        r = QRectF((w - lado) / 2, 8, lado, lado)
        inicio, barrido = 210, -240                      # de abajo-izquierda a abajo-derecha
        p.setPen(QPen(QColor(255, 255, 255, 38), grosor, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, inicio * 16, barrido * 16)
        if self._mostrado > 0.002:
            g = QConicalGradient(r.center(), inicio)
            g.setColorAt(0.0, QColor("#2FB57C"))
            g.setColorAt(0.35, QColor("#5FD3E0"))
            g.setColorAt(0.67, QColor("#7FB0FF"))
            g.setColorAt(1.0, QColor("#2FB57C"))
            p.setPen(QPen(g, grosor, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, inicio * 16, int(barrido * 16 * self._mostrado))
            ang = math.radians(inicio + barrido * self._mostrado)
            cx = r.center().x() + math.cos(ang) * r.width() / 2
            cy = r.center().y() - math.sin(ang) * r.height() / 2
            p.setPen(QPen(QColor("#0E1814"), 3))
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(cx, cy), 7.5, 7.5)
        f = QFont("Archivo")
        f.setPixelSize(int(lado * 0.24))
        f.setWeight(QFont.ExtraBold)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        centro = QRectF(r.left(), r.center().y() - lado * 0.2, r.width(), lado * 0.3)
        p.drawText(centro, Qt.AlignCenter, self.texto)
        if self.subtexto:
            f.setPixelSize(11)
            f.setWeight(QFont.DemiBold)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
            p.setFont(f)
            p.setPen(QColor(255, 255, 255, 165))
            p.drawText(QRectF(r.left(), centro.bottom(), r.width(), 18), Qt.AlignCenter, self.subtexto.upper())


# --------------------------------------------------------------------------- tarjetas del equipo
_TONOS = [("#E5534B", "#8E2B6B"), ("#4C7BF3", "#3A3F9E"), ("#2FB57C", "#1A6E7E"), ("#F3A53C", "#B4532A"),
          ("#9B6BF3", "#5B3AA8"), ("#3CB8C7", "#1E6E9E")]


def iniciales(nombre: str) -> str:
    partes = [x for x in nombre.replace("(tú)", "").split() if x[:1].isalpha()]
    return ((partes[0][0] + (partes[1][0] if len(partes) > 1 else "")) if partes else "?").upper()


class _Avatar(QWidget):
    def __init__(self, nombre: str, estado_color: str, tam: int = 44):
        super().__init__()
        self.setFixedSize(tam + 4, tam + 4)
        self.ini = iniciales(nombre)
        self.tono = _TONOS[sum(map(ord, nombre)) % len(_TONOS)]
        self.estado = estado_color
        self.tam = tam

    def paintEvent(self, _):
        from PySide6.QtGui import QLinearGradient
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0, 0, self.tam, self.tam)
        g.setColorAt(0, QColor(self.tono[0]))
        g.setColorAt(1, QColor(self.tono[1]))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QRectF(1, 1, self.tam, self.tam))
        f = QFont("Archivo")
        f.setPixelSize(int(self.tam * 0.36))
        f.setWeight(QFont.ExtraBold)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(1, 1, self.tam, self.tam), Qt.AlignCenter, self.ini)
        p.setPen(QPen(QColor("#13201A"), 3))
        p.setBrush(QColor(self.estado))
        p.drawEllipse(QPointF(self.tam - 4, self.tam - 4), 6.5, 6.5)


class _Aro(QWidget):
    def __init__(self, valor: float | None, color: str, tam: int = 84):
        super().__init__()
        self.setFixedSize(tam, tam)
        self.valor, self.color = valor, color

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(6, 6, self.width() - 12, self.height() - 12)
        p.setPen(QPen(QColor(255, 255, 255, 30), 7, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 0, 360 * 16)
        if self.valor:
            p.setPen(QPen(QColor(self.color), 7, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, 90 * 16, -int(360 * 16 * min(1.0, self.valor)))
        f = QFont("Archivo")
        f.setPixelSize(17)
        f.setWeight(QFont.ExtraBold)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(r, Qt.AlignCenter, f"{round(self.valor * 100)}%" if self.valor is not None else "—")


QSS_TARJETA = """
QFrame#persona { background: rgba(255,255,255,0.065); border: 1px solid rgba(255,255,255,0.10); border-radius: 22px; }
QFrame#persona:hover { background: rgba(255,255,255,0.10); border-color: rgba(111,221,168,0.35); }
QFrame#dato { background: rgba(0,0,0,0.22); border-radius: 12px; }
QLabel { background: transparent; }
QPushButton#msj { background: rgba(255,255,255,0.08); color: #ECF3EF; border: 1px solid rgba(255,255,255,0.10);
    border-radius: 15px; padding: 7px 10px; font-weight: 700; }
QPushButton#msj:hover { background: rgba(47,181,124,0.30); border-color: rgba(111,221,168,0.5); }
"""


class TarjetaPersona(QFrame):
    avisar = Signal(object)
    agenda = Signal(object)

    def __init__(self, f):
        super().__init__(objectName="persona")
        self.f = f
        self.setStyleSheet(QSS_TARJETA)
        self.setMinimumWidth(250)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        if f.ausente:
            estado, color, fondo = "Ausente", "#F3B562", "rgba(243,181,98,0.18)"
        elif "concentrado" in f.estado:
            estado, color, fondo = "Concentrado", "#8DBEF0", "rgba(141,190,240,0.18)"
        elif f.en_linea:
            estado, color, fondo = "En línea", "#6FDDA8", "rgba(47,181,124,0.20)"
        else:
            estado, color, fondo = f.estado.capitalize() or "Sin conexión", "#8FA89A", "rgba(255,255,255,0.08)"
        arriba = QHBoxLayout()
        arriba.setSpacing(10)
        arriba.addWidget(_Avatar(f.nombre, color if estado != "Sin conexión" else "#6E8579"))
        col = QVBoxLayout()
        col.setSpacing(0)
        n = QLabel(html.escape(f.nombre))
        n.setStyleSheet("color: #FFFFFF; font-size: 14px; font-weight: 800;")
        rol = QLabel(html.escape({"supervisor": "Supervisor", "ejecutivo": "Ejecutivo", "agente": "Agente"}.get(
            f.perfil, f.perfil.capitalize())))
        rol.setStyleSheet("color: #8FA89A; font-size: 12px;")
        col.addWidget(n)
        col.addWidget(rol)
        arriba.addLayout(col, 1)
        chip = QLabel(estado)
        chip.setStyleSheet(f"background: {fondo}; color: {color}; border-radius: 10px; padding: 0 9px;"
                           " font-size: 11px; font-weight: 700;")
        chip.setFixedHeight(20)
        arriba.addWidget(chip, 0, Qt.AlignTop)
        v.addLayout(arriba)
        avance = (f.hoy / f.meta) if f.meta else (f.cumplimiento / 100 if f.cumplimiento is not None else None)
        tono = "#E5534B" if f.vencidos else "#F3B562" if f.nivel == "alta" else "#5FD3A0"
        aro = _Aro(avance, tono)
        v.addWidget(aro, 0, Qt.AlignHCenter)
        meta = QLabel(f"{f.hoy} de {f.meta} hoy" if f.meta else f"{f.hoy} completadas hoy")
        meta.setAlignment(Qt.AlignCenter)
        meta.setStyleSheet("color: #A7BEB1; font-size: 12px;")
        v.addWidget(meta)
        datos = QHBoxLayout()
        datos.setSpacing(6)
        for t, val, alerta in (("Pendientes", len(f.pendientes), False), ("Vencidos", f.vencidos, f.vencidos > 0),
                               ("Correos", "—" if f.correos is None else f.correos, False)):
            caja = QFrame(objectName="dato")
            cv = QVBoxLayout(caja)
            cv.setContentsMargins(6, 6, 6, 6)
            cv.setSpacing(0)
            a = QLabel(t)
            a.setAlignment(Qt.AlignCenter)
            a.setStyleSheet("color: #8FA89A; font-size: 10px;")
            b = QLabel(str(val))
            b.setAlignment(Qt.AlignCenter)
            b.setStyleSheet(f"color: {'#FF8A80' if alerta else '#FFFFFF'}; font-size: 15px; font-weight: 800;")
            cv.addWidget(a)
            cv.addWidget(b)
            datos.addWidget(caja)
        v.addLayout(datos)
        botones = QHBoxLayout()
        botones.setSpacing(6)
        for texto, ic, senal in (("Aviso", "enviado", self.avisar), ("Agenda", "agenda", self.agenda)):
            b = QPushButton(f" {texto}", objectName="msj")
            b.setIcon(_icono(ic, "#ECF3EF", 14))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, s=senal: s.emit(self.f))
            botones.addWidget(b)
        if f.soy_yo:
            botones.itemAt(0).widget().hide()
        v.addLayout(botones)


class _Ranking(QFrame):
    """Tabla de posiciones de la semana (cumplimiento de la meta)."""

    def __init__(self, filas):
        super().__init__(objectName="persona")
        self.setStyleSheet(QSS_TARJETA)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(8)
        t = QLabel("Ranking de la semana")
        t.setStyleSheet("color: #FFFFFF; font-size: 15px; font-weight: 800;")
        s = QLabel("Cumplimiento de la meta, últimos 7 días")
        s.setStyleSheet("color: #8FA89A; font-size: 12px;")
        v.addWidget(t)
        v.addWidget(s)
        orden = sorted([f for f in filas if f.cumplimiento is not None], key=lambda f: -f.cumplimiento)[:6]
        if not orden:
            vacio = QLabel("Todavía no hay datos de la semana.")
            vacio.setStyleSheet("color: #8FA89A;")
            v.addWidget(vacio)
        colores = ("#5FD3A0", "#7FB0FF", "#C9B3F5", "#F3B562", "#5FD3E0", "#FF8A80")
        for i, f in enumerate(orden):
            fila = QHBoxLayout()
            fila.setSpacing(10)
            pos = QLabel(str(i + 1))
            pos.setFixedWidth(14)
            pos.setStyleSheet("color: #8FA89A; font-weight: 700;")
            fila.addWidget(pos)
            fila.addWidget(_Avatar(f.nombre, "#00000000", 26))
            nom = QLabel(html.escape(f.nombre))
            nom.setFixedWidth(150)
            nom.setStyleSheet("color: #ECF3EF; font-weight: 600;")
            fila.addWidget(nom)
            barra = _Barra(f.cumplimiento / 100, colores[i % len(colores)])
            fila.addWidget(barra, 1)
            pct = QLabel(f"{round(f.cumplimiento)}%")
            pct.setFixedWidth(42)
            pct.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            pct.setStyleSheet("color: #ECF3EF; font-weight: 700;")
            fila.addWidget(pct)
            v.addLayout(fila)
        v.addStretch(1)


class _Barra(QWidget):
    def __init__(self, valor: float, color: str):
        super().__init__()
        self.setFixedHeight(8)
        self.valor, self.color = max(0.0, min(1.0, valor)), color
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))
        p.drawRoundedRect(QRectF(self.rect()), 4, 4)
        p.setBrush(QColor(self.color))
        p.drawRoundedRect(QRectF(0, 0, max(8.0, self.width() * self.valor), self.height()), 4, 4)


class VistaTarjetas(QWidget):
    """Una tarjeta por persona (3 por fila) y el ranking de la semana."""
    avisar = Signal(object)
    agenda = Signal(object)

    def __init__(self):
        super().__init__()
        self.setStyleSheet("background: transparent;")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(12)

    def poner(self, filas) -> None:
        while self.v.count():
            it = self.v.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        rejilla = QWidget()
        g = QGridLayout(rejilla)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(12)
        for c in range(3):
            g.setColumnStretch(c, 1)
        for i, f in enumerate(filas):
            t = TarjetaPersona(f)
            t.avisar.connect(self.avisar.emit)
            t.agenda.connect(self.agenda.emit)
            g.addWidget(t, i // 3, i % 3)
        self.v.addWidget(rejilla)
        self.v.addWidget(_Ranking(filas))
        self.v.addStretch(1)
