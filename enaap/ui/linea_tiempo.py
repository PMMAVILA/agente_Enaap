"""
Linea de tiempo del dia con arrastre (estilo «Today on the floor»).

LineaTiempo dibuja filas (personas o lideres) y bloques en pildora; se arrastra de lado para cambiar
la hora (pasos de 15 min) y a otra fila para reasignar. VistaLinea arma los datos, los filtros y
aplica los cambios con aviso y Deshacer.
"""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton, QScrollArea,
                               QSizePolicy, QToolTip, QVBoxLayout, QWidget)

from .. import linea as L
from .estilo import COLORS
from .iconos import icono as icono_svg

JADE, JADE_OSC = COLORS["accent"], COLORS["jade_dark"]
TINTA, TINTA2, TINTA3 = COLORS["text"], COLORS["text_dim"], COLORS["text_muted"]
COL_NOMBRES = 200
PX_HORA = 132          # ancho de una hora con zoom 100 % (30 min ≈ 66 px); las pildoras miden SIEMPRE su
PX_MIN, PX_MAX = 40, 720   # duracion real: para leer los titulos se acerca o aleja (zoom), no se deforma
CAB = 34
CARRIL = 36
PAD_FILA = 10

COLOR_CASO = {"verde": ("#E3F1E8", "#188A5C", TINTA), "ambar": ("#FBF0DA", "#C6821E", TINTA),
              "rojo": ("#FBE7E5", "#C0433C", TINTA), "vencido": ("#C0433C", "#C0433C", "#FFFFFF"),
              "cerrado": ("#EDF3EE", "#B8CEC0", TINTA3)}


def _iniciales(nombre: str) -> str:
    return "".join(p[0] for p in (nombre or "?").split()[:2]).upper() or "?"


class LineaTiempo(QWidget):
    movido = Signal(object, object, object)       # (Bloque, nuevo inicio, Fila destino)
    abrir = Signal(object)                         # Bloque

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.filas: list[L.Fila] = []
        self.dia = date.today()
        self.h_ini, self.h_fin = 7, 20
        self.sin_cobertura: list[int] = []
        self.yo, self.puede_reasignar, self.soy_lider, self.modo = "", False, False, "personas"
        self._arr = None             # arrastre: {"b", "fila", "dx", "x", "y", "ini", "destino"}
        self._off = 0                # desplazamiento horizontal (para fijar la columna de nombres)
        self.px_hora = float(PX_HORA)
        self._hover = None
        self._fase = 0.0
        self.t_pulso = QTimer(self, interval=80, timeout=self._pulso)   # casos sin tomar laten suave
        self.t_ahora = QTimer(self, interval=30_000, timeout=self.update)
        self.t_ahora.start()

    # ------------------------------------------------------------------ datos
    def poner(self, filas, dia, yo, puede_reasignar, soy_lider, modo, sin_cobertura=None, jornada=(8, 18)):
        self.filas, self.dia = filas, dia
        self.yo, self.puede_reasignar, self.soy_lider, self.modo = yo, puede_reasignar, soy_lider, modo
        self.sin_cobertura = sin_cobertura or []
        horas = [b.ini.hour for f in filas for b in f.bloques if b.ini.date() == dia] + \
                [min(23, b.fin.hour + (1 if b.fin.minute else 0)) for f in filas for b in f.bloques if b.fin.date() == dia]
        self.h_ini = max(0, min([jornada[0] - 1] + horas))
        self.h_fin = min(24, max([jornada[1] + 1] + horas))
        if self.h_fin - self.h_ini < 6:
            self.h_fin = min(24, self.h_ini + 6)
        late = any(b.tipo == "caso" and not (b.rec.caso or {}).get("tomado") and not b.hecho
                   for f in filas for b in f.bloques if b.rec is not None)
        (self.t_pulso.start() if late else self.t_pulso.stop())
        self.setMinimumWidth(self._ancho_zoom())
        self._distribuir()

    def _ancho_zoom(self) -> int:
        return int(COL_NOMBRES + 16 + (self.h_fin - self.h_ini) * self.px_hora)

    def poner_px_hora(self, px: float) -> None:
        self.px_hora = max(PX_MIN, min(PX_MAX, float(px)))
        self.setMinimumWidth(self._ancho_zoom())
        padre = self.parentWidget()
        ancho_visible = padre.width() if padre is not None else 0
        self.resize(max(self._ancho_zoom(), ancho_visible), self.height())   # para calcular ya las posiciones
        self.update()

    def px_para_titulos(self) -> float:
        """Zoom con el que los titulos caben dentro de su sesion (por su duracion real)."""
        from PySide6.QtGui import QFontMetrics
        f = QFont()
        f.setPixelSize(12)
        f.setWeight(QFont.Bold)
        fm = QFontMetrics(f)
        necesario = []
        for fila in self.filas:
            for b in fila.bloques:
                horas = max(1 / 12, (b.fin - b.ini).total_seconds() / 3600)
                necesario.append((fm.horizontalAdvance(b.titulo) + 46) / horas)
        if not necesario:
            return PX_HORA
        necesario.sort()
        # el 90 %: un evento de 5 minutos con titulo largo no debe estirar todo el dia
        return necesario[min(len(necesario) - 1, int(len(necesario) * 0.9))]

    def poner_desplazamiento(self, x: int) -> None:
        """La columna de nombres queda fija al desplazar la linea de lado."""
        self._off = x
        self.update()

    def x_ahora(self) -> float:
        return self._x(datetime.now())

    def _distribuir(self):
        """Carriles por la duracion REAL: dos bloques van en filas distintas solo si se cruzan en el tiempo."""
        for f in self.filas:
            fines: list[datetime] = []
            por_carril: dict[int, list] = {}
            for b in sorted(f.bloques, key=lambda x: (x.ini, x.fin)):
                fin = b.fin
                for k, ult in enumerate(fines):
                    if ult <= b.ini:
                        b.carril, fines[k] = k, fin
                        break
                else:
                    b.carril = len(fines)
                    fines.append(fin)
                por_carril.setdefault(b.carril, []).append(b)
            for lista in por_carril.values():              # hasta donde hay espacio libre a la derecha
                for a, sig in zip(lista, lista[1:] + [None]):
                    a.libre_hasta = sig.ini if sig is not None else None
        self.setFixedHeight(self._alto_total())
        self.update()

    def _pulso(self):
        self._fase = (self._fase + 0.08) % (2 * math.pi)
        self.update()

    # ------------------------------------------------------------------ geometria
    def _alto_fila(self, f: L.Fila) -> int:
        return max(58, PAD_FILA * 2 + f.carriles * CARRIL)

    def _alto_total(self) -> int:
        return CAB + sum(self._alto_fila(f) for f in self.filas) + 8

    def _x(self, d: datetime) -> float:
        ancho = self.width() - COL_NOMBRES - 16
        inicio = datetime.combine(self.dia, time(0, 0)) + timedelta(hours=self.h_ini)
        horas = (d - inicio).total_seconds() / 3600
        return COL_NOMBRES + ancho * horas / max(1, self.h_fin - self.h_ini)

    def _hora_en(self, x: float) -> datetime:
        ancho = self.width() - COL_NOMBRES - 16
        horas = (x - COL_NOMBRES) / max(1, ancho) * (self.h_fin - self.h_ini) + self.h_ini
        return datetime.combine(self.dia, time(0, 0)) + timedelta(hours=horas)

    def _filas_y(self):
        y = CAB
        for f in self.filas:
            h = self._alto_fila(f)
            yield f, y, h
            y += h

    def _rect(self, b: L.Bloque, y_fila: float) -> QRectF:
        x1 = max(COL_NOMBRES + 2, self._x(b.ini))
        x2 = min(self.width() - 16, self._x(b.fin))
        return QRectF(x1, y_fila + PAD_FILA + b.carril * CARRIL, max(8.0, x2 - x1 - 2), CARRIL - 6)

    def _bloque_en(self, pos: QPointF):
        en_nombres = pos.x() < self._off + COL_NOMBRES
        for f, y, h in self._filas_y():
            if y <= pos.y() < y + h:
                for b in reversed(f.bloques):
                    if not en_nombres and self._rect(b, y).contains(pos):
                        return b, f
                return None, f
        return None, None

    # ------------------------------------------------------------------ dibujo
    @staticmethod
    def _fuente(p, px, peso=QFont.Normal):
        f = QFont()
        f.setPixelSize(px)
        f.setWeight(peso)
        p.setFont(f)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        der = self.width() - 16
        alto = self.height()
        # franjas sin lider (modo casos)
        for h in self.sin_cobertura:
            if self.h_ini <= h < self.h_fin:
                x1 = self._x(datetime.combine(self.dia, time(h, 0)))
                x2 = self._x(datetime.combine(self.dia, time(h, 0)) + timedelta(hours=1))
                p.fillRect(QRectF(x1, CAB, x2 - x1, alto - CAB), QColor(192, 67, 60, 18))
        # horas
        self._fuente(p, 11, QFont.DemiBold)
        for h in range(self.h_ini, self.h_fin + 1):
            x = self._x(datetime.combine(self.dia, time(0, 0)) + timedelta(hours=h))
            p.setPen(QPen(QColor("#EDF3EE"), 1))
            p.drawLine(QPointF(x, CAB - 4), QPointF(x, alto))
            if h < self.h_fin:
                p.setPen(QColor(TINTA3))
                p.drawText(QRectF(x - 30, 6, 60, 18), Qt.AlignCenter, f"{h:02d}:00")
        # filas
        destino = self._arr["destino"] if self._arr else None
        for f, y, h in self._filas_y():
            if destino is f and self._arr and destino is not self._arr["fila"]:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#E3F1E8"))
                p.drawRoundedRect(QRectF(4, y + 2, der - 4, h - 4), 14, 14)
            p.setPen(QPen(QColor("#EDF3EE"), 1))
            p.drawLine(QPointF(0, y + h), QPointF(der, y + h))
            for b in f.bloques:
                if self._arr and self._arr["b"] is b:
                    continue
                self._bloque(p, b, self._rect(b, y))
        # ahora
        if self.dia == date.today():
            ahora = datetime.now()
            if self.h_ini <= ahora.hour < self.h_fin:
                x = self._x(ahora)
                p.setPen(QPen(QColor(JADE_OSC), 2))
                p.drawLine(QPointF(x, CAB - 2), QPointF(x, alto))
                self._fuente(p, 11, QFont.Bold)
                txt = f"{ahora:%H:%M}"
                w = p.fontMetrics().horizontalAdvance(txt) + 14
                r = QRectF(x - w / 2, 4, w, 20)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(JADE_OSC))
                p.drawRoundedRect(r, 10, 10)
                p.setPen(QColor("#FFFFFF"))
                p.drawText(r, Qt.AlignCenter, txt)
        # columna de nombres fija (no se va al desplazar la linea de lado)
        p.setPen(Qt.NoPen)
        from .tema import es_cristal
        p.setBrush(QColor(21, 33, 28) if es_cristal() else QColor("#FFFFFF"))
        p.drawRect(QRectF(self._off, 0, COL_NOMBRES - 4, alto))
        if self._off > 0:
            p.setPen(QPen(QColor("#E3ECE6"), 1))
            p.drawLine(QPointF(self._off + COL_NOMBRES - 4, CAB - 4), QPointF(self._off + COL_NOMBRES - 4, alto))
        p.save()
        p.translate(self._off, 0)
        for f, y, h in self._filas_y():
            self._nombre(p, f, y, h)
        p.restore()
        # bloque arrastrado (fantasma) + hora
        if self._arr:
            a = self._arr
            b = a["b"]
            dur = b.fin - b.ini
            ini = a["ini"]
            fila_y = next((y for f, y, _h in self._filas_y() if f is a["destino"]), None)
            if fila_y is not None:
                fantasma = L.Bloque(b.id, b.titulo, ini, ini + dur, b.tipo, b.rec, b.duenio, b.hecho, b.en_curso,
                                    b.estado, b.detalle, 0)
                r = self._rect(fantasma, fila_y)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(13, 90, 60, 45))
                p.drawRoundedRect(r.translated(0, 4), r.height() / 2, r.height() / 2)
                self._bloque(p, fantasma, r, levantado=True)
                if L.cambia_hora(b):
                    self._fuente(p, 11, QFont.Bold)
                    txt = f"{ini:%H:%M}"
                    w = p.fontMetrics().horizontalAdvance(txt) + 14
                    et = QRectF(r.x(), r.y() - 22, w, 18)
                    p.setBrush(QColor(TINTA))
                    p.drawRoundedRect(et, 9, 9)
                    p.setPen(QColor("#FFFFFF"))
                    p.drawText(et, Qt.AlignCenter, txt)

    def _nombre(self, p, f: L.Fila, y, h):
        c = QRectF(12, y + h / 2 - 16, 32, 32)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(JADE_OSC if f.yo else "#E3F1E8"))
        p.drawEllipse(c)
        self._fuente(p, 11, QFont.Bold)
        p.setPen(QColor("#FFFFFF" if f.yo else JADE_OSC))
        p.drawText(c, Qt.AlignCenter, _iniciales(f.nombre))
        if f.estado:
            punto = {"en_turno": JADE, "disponible": "#7FBF9E", "fuera": "#C6821E"}.get(f.estado, "#B8CEC0")
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.setBrush(QColor(punto))
            p.drawEllipse(QRectF(c.right() - 9, c.bottom() - 9, 11, 11))
        self._fuente(p, 13, QFont.Bold)
        p.setPen(QColor(TINTA))
        fm = p.fontMetrics()
        p.drawText(QRectF(52, y + h / 2 - 18, COL_NOMBRES - 58, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(f.nombre + (" (tú)" if f.yo else ""), Qt.ElideRight, COL_NOMBRES - 60))
        self._fuente(p, 11)
        p.setPen(QColor(TINTA3))
        p.drawText(QRectF(52, y + h / 2, COL_NOMBRES - 58, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(f.sub, Qt.ElideRight, COL_NOMBRES - 60))

    def _bloque(self, p, b: L.Bloque, r: QRectF, levantado: bool = False):
        rad = r.height() / 2
        borde_px, discontinuo = 1.0, False
        if b.tipo == "reunion":
            fondo, borde, tinta = JADE_OSC, JADE_OSC, "#FFFFFF"
        elif b.tipo == "evento":
            fondo, borde, tinta, discontinuo = "#F4F8F5", "#9FB3A6", TINTA2, True
        elif b.tipo == "caso":
            fondo, borde, tinta = COLOR_CASO.get(b.estado, COLOR_CASO["verde"])
            borde_px = 1.6
            if b.rec is not None and not (b.rec.caso or {}).get("tomado") and not b.hecho:
                borde_px = 1.6 + 1.2 * (0.5 + 0.5 * math.sin(self._fase))
        else:
            from .tema import es_cristal
            fondo, borde, tinta = ("#24FFFFFF" if es_cristal() else "#FFFFFF"), "#CFDDD4", TINTA
        if b.en_curso:
            fondo, borde, borde_px = "#E3F1E8", JADE, 2.0
        p.save()
        if b.hecho and not levantado:
            p.setOpacity(0.45)
        pen = QPen(QColor(borde), borde_px, Qt.DashLine if discontinuo else Qt.SolidLine)
        p.setPen(pen)
        p.setBrush(QColor(fondo))
        if self._hover is b and not levantado:
            p.setBrush(QColor(fondo).darker(104))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
        # icono + texto
        ic = {"reunion": "reunion", "evento": "agenda", "tarea": "hoy", "caso": "tablero"}[b.tipo]
        x = r.x() + (10 if r.width() > 40 else 6)
        if r.width() > 34:
            pm = icono_svg("check" if b.hecho else ic, tinta, 14).pixmap(14, 14)
            p.drawPixmap(int(x), int(r.center().y() - 7), pm)
            x += 20
        self._fuente(p, 12, QFont.Bold)
        p.setPen(QColor(tinta))
        texto = b.titulo
        if b.tipo == "caso" and b.rec is not None and not b.hecho:
            from .. import casos as CA
            vence = datetime.fromisoformat(b.rec.caso["vence"][:19]) if b.rec.caso.get("vence") else None
            if vence:
                texto = f"{b.rec.caso.get('tipo', '')} · {b.rec.caso.get('cliente', '') or b.titulo} · " \
                        f"{CA.texto_restante(vence - datetime.now())}"
        ancho = r.right() - x - 10
        fm = p.fontMetrics()
        if ancho > 12:
            p.drawText(QRectF(x, r.y(), ancho, r.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       fm.elidedText(texto, Qt.ElideRight, int(ancho)))
        p.restore()

    # ------------------------------------------------------------------ mouse
    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        b, f = self._bloque_en(e.position())
        if b is None or not L.puede_arrastrar(b, self.yo, self.puede_reasignar, self.soy_lider, self.modo):
            return
        self._arr = {"b": b, "fila": f, "dx": e.position().x() - self._x(b.ini), "ini": b.ini, "destino": f,
                     "x0": e.position().x(), "y0": e.position().y(), "movio": False}
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._arr:
            a = self._arr
            if abs(pos.x() - a["x0"]) + abs(pos.y() - a["y0"]) > 4:
                a["movio"] = True
            if L.cambia_hora(a["b"]):
                a["ini"] = L.ajustar(self._hora_en(pos.x() - a["dx"]))
            _b, fila = self._bloque_en(pos)
            if fila is not None and L.puede_soltar_en(a["b"], fila, self.yo, self.puede_reasignar, self.soy_lider,
                                                      self.modo):
                a["destino"] = fila
            self.update()
            return
        b, f = self._bloque_en(pos)
        if b is not self._hover:
            self._hover = b
            self.update()
        if b is not None:
            puede = L.puede_arrastrar(b, self.yo, self.puede_reasignar, self.soy_lider, self.modo)
            self.setCursor(Qt.OpenHandCursor if puede else Qt.PointingHandCursor)
            QToolTip.showText(e.globalPosition().toPoint(), self._tooltip(b, puede), self)
        else:
            self.unsetCursor()
            QToolTip.hideText()

    def _tooltip(self, b: L.Bloque, puede: bool) -> str:
        import html
        tipo = {"reunion": "Reunión", "evento": "Reunión externa (no se mueve)", "tarea": "Tarea", "caso": "Caso"}[b.tipo]
        horas = f"{b.ini:%H:%M}–{b.fin:%H:%M}" if b.tipo != "caso" else f"creado {b.ini:%H:%M} · vence {b.fin:%H:%M}"
        pista = ""
        if puede:
            pista = "<br><i>Arrastra a otra persona para reasignar</i>" if b.tipo != "caso" else \
                "<br><i>Arrastra a otro líder para reasignarlo</i>"
            if L.cambia_hora(b):
                pista = "<br><i>Arrastra de lado para cambiar la hora" + \
                        (" o a otra persona para reasignar" if self.puede_reasignar else "") + "</i>"
        return (f"<b>{html.escape(b.titulo)}</b><br>{tipo} · {horas}"
                + (f"<br>{html.escape(b.detalle)}" if b.detalle else "") + pista + "<br>Doble clic: abrir")

    def mouseReleaseEvent(self, e):
        a, self._arr = self._arr, None
        self.unsetCursor()
        if not a:
            return
        self.update()
        if not a["movio"]:
            return
        if a["ini"] != a["b"].ini or a["destino"] is not a["fila"]:
            self.movido.emit(a["b"], a["ini"], a["destino"])

    zoom_pedido = Signal(float, float)                # (factor, x dentro de lo visible)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:        # Ctrl + rueda: acercar / alejar donde esta el mouse
            paso = e.angleDelta().y()
            if paso:
                self.zoom_pedido.emit(1.15 if paso > 0 else 1 / 1.15, e.position().x() - self._off)
            e.accept()
            return
        super().wheelEvent(e)

    def mouseDoubleClickEvent(self, e):
        b, _f = self._bloque_en(e.position())
        if b is not None:
            self.abrir.emit(b)

    def leaveEvent(self, e):
        self._hover = None
        self.update()
        super().leaveEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.oldSize().width() != e.size().width():
            self._distribuir()


# =========================================================================== vista con controles
class VistaLinea(QWidget):
    """Controles (dia, modo, filtro) + la linea en una tarjeta. modo_inicial: personas | casos | mio."""

    def __init__(self, nucleo, aviso=None, modo_inicial: str = "personas", parent=None):
        super().__init__(parent)
        from .modernos import Segmentos
        self.n, self.aviso = nucleo, aviso
        self.solo_mio = modo_inicial == "mio"
        self.dia = date.today()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        self.b_ant, self.b_sig = QPushButton("‹"), QPushButton("›")
        self.b_hoy = QPushButton("Hoy")
        for b in (self.b_ant, self.b_hoy, self.b_sig):
            b.setProperty("secundario", True)
            b.setCursor(Qt.PointingHandCursor)
        self.b_ant.setFixedWidth(40)
        self.b_sig.setFixedWidth(40)
        self.b_ant.clicked.connect(lambda: self._mover_dia(-1))
        self.b_sig.clicked.connect(lambda: self._mover_dia(1))
        self.b_hoy.clicked.connect(lambda: self._mover_dia(0))
        self.l_dia = QLabel()
        self.l_dia.setStyleSheet(f"font-size: 15px; font-weight: 800; color: {TINTA};")
        for w in (self.b_ant, self.b_hoy, self.b_sig, self.l_dia):
            fila.addWidget(w)
        fila.addStretch(1)
        self.seg_modo = Segmentos([("personas", "Personas", ""), ("casos", "Casos por líder", "")])
        self.seg_modo.elegido.connect(lambda _k: self.refrescar())
        self.seg_modo.setVisible(not self.solo_mio and self.n.cfg.perfil in ("supervisor", "ejecutivo"))
        if modo_inicial == "casos":
            self.seg_modo.elegir("casos", False)
        self.seg_quien = Segmentos([("todos", "Todos", ""), ("mios", "Míos", "")])
        self.seg_quien.elegido.connect(lambda _k: self.refrescar())
        self.seg_quien.setVisible(not self.solo_mio)
        self.seg_filtro = Segmentos([("todo", "Todo", ""), ("reuniones", "Reuniones", ""), ("tareas", "Tareas", ""),
                                     ("casos", "Casos", "")])
        self.seg_filtro.elegido.connect(lambda _k: self.refrescar())
        for w in (self.seg_modo, self.seg_quien, self.seg_filtro):
            fila.addWidget(w)
        v.addLayout(fila)
        # zoom: las pildoras miden su duracion real; para leer titulos se acerca o aleja
        fz = QHBoxLayout()
        fz.setSpacing(6)
        self.b_menos, self.b_mas = QPushButton("−"), QPushButton("+")
        for b, tip in ((self.b_menos, "Alejar (Ctrl + rueda)"), (self.b_mas, "Acercar (Ctrl + rueda)")):
            b.setProperty("secundario", True)
            b.setFixedSize(38, 34)
            b.setStyleSheet("QPushButton { padding: 0; font-size: 18px; font-weight: 800; }")
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
        self.l_zoom = QLabel("100 %")
        self.l_zoom.setFixedWidth(52)
        self.l_zoom.setAlignment(Qt.AlignCenter)
        self.l_zoom.setStyleSheet(f"font-weight: 700; color: {TINTA2};")
        self.b_titulos = QPushButton("Ajustar a los títulos")
        self.b_titulos.setToolTip("Acerca lo justo para que los títulos se lean dentro de cada sesión")
        self.b_dia = QPushButton("Día completo")
        self.b_dia.setToolTip("Todo el día en el ancho de la ventana")
        for b in (self.b_titulos, self.b_dia):
            b.setProperty("secundario", True)
            b.setCursor(Qt.PointingHandCursor)
        self.b_menos.clicked.connect(lambda: self._zoom(1 / 1.25))
        self.b_mas.clicked.connect(lambda: self._zoom(1.25))
        self.b_titulos.clicked.connect(lambda: self._zoom_a(self.linea.px_para_titulos()))
        self.b_dia.clicked.connect(self._dia_completo)
        fz.addWidget(QLabel("Zoom:", objectName="sub"))
        for w in (self.b_menos, self.l_zoom, self.b_mas, self.b_titulos, self.b_dia):
            fz.addWidget(w)
        fz.addStretch(1)
        v.addLayout(fz)
        caja = QFrame(objectName="caja_linea")
        caja.setStyleSheet("QFrame#caja_linea { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 20px; }")
        cv = QVBoxLayout(caja)
        cv.setContentsMargins(8, 10, 8, 8)
        self.sc = QScrollArea()
        self.sc.setWidgetResizable(True)
        self.sc.setFrameShape(QScrollArea.NoFrame)
        self.sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.linea = LineaTiempo()
        self.linea.movido.connect(self._movido)
        self.linea.abrir.connect(self._abrir)
        self.sc.setWidget(self.linea)
        self.sc.horizontalScrollBar().valueChanged.connect(self.linea.poner_desplazamiento)
        self._centrado = None
        self.linea.zoom_pedido.connect(self._zoom)
        try:
            self.linea.px_hora = float(getattr(nucleo.cfg, "zoom_linea", 0) or PX_HORA)
        except (TypeError, ValueError):
            pass
        cv.addWidget(self.sc)
        v.addWidget(caja, 1)
        self.l_leyenda = QLabel(objectName="sub")
        self.l_leyenda.setStyleSheet("font-size: 11px;")
        v.addWidget(self.l_leyenda)
        nucleo.datos_cambio.connect(self._pedir)
        nucleo.equipo_cambio.connect(self._pedir)
        self._sucio = True

    def _pedir(self):
        if self.isVisible():
            self.refrescar()
        else:
            self._sucio = True

    def showEvent(self, e):
        super().showEvent(e)
        if self._sucio:
            self.refrescar()

    def _mover_dia(self, d: int):
        self.dia = date.today() if d == 0 else self.dia + timedelta(days=d)
        self.refrescar()

    # ------------------------------------------------------------------ datos
    def _jornada(self) -> tuple[int, int]:
        try:
            a = int(self.n.cfg.jornada_inicio[:2])
            b = int(self.n.cfg.jornada_fin[:2]) + (1 if self.n.cfg.jornada_fin[3:5] not in ("", "00") else 0)
            return a, b
        except (ValueError, AttributeError, TypeError):
            return 8, 18

    def armar(self) -> tuple[list[L.Fila], str, list[int]]:
        """(filas, modo, horas sin cobertura)."""
        n, cfg, dia, ahora = self.n, self.n.cfg, self.dia, datetime.now()
        modo = "personas" if self.solo_mio or not self.seg_modo.isVisible() else self.seg_modo.actual
        filtro = self.seg_filtro.actual
        yo = cfg.usuario
        mios = self.solo_mio or self.seg_quien.actual == "mios"
        filas: list[L.Fila] = []
        if modo == "personas":
            propios = L.bloques_de(n.recordatorios(), dia, yo, ahora, incluir_casos=True) + \
                L.bloques_externos(n.eventos_externos(), dia, yo)
            filas.append(L.Fila(yo, cfg.nombre_visible or yo, "", L.filtrar(propios, filtro), yo=True))
            if not mios:
                for u in n.equipo:
                    if u["usuario"] == yo:
                        continue
                    recs = [r for r in n.agendas_equipo.get(u["usuario"], []) if r.estado != "reasignado"]
                    filas.append(L.Fila(u["usuario"], u.get("nombre") or u["usuario"], "",
                                        L.filtrar(L.bloques_de(recs, dia, u["usuario"], ahora), filtro)))
            sin = []
        else:
            from .. import casos as CA
            from ..mapa_calor import cobertura
            lideres = list(n.lideres())
            turnos = n.turnos() if hasattr(n, "turnos") else []
            guardia = CA.de_turno(turnos, ahora) if dia == ahora.date() else None
            if n.soy_lider() and cfg.perfil == "supervisor":
                lideres = [{"usuario": yo, "nombre": cfg.nombre_visible, "perfil": "supervisor", "yo": True}] + lideres
            casos = [r for r in getattr(n, "casos_equipo", [])] + [r for r in n.casos() if not r.caso.get("seguimiento")]
            vistos = set()
            for u in lideres:
                propios = []
                for r in casos:
                    if r.id in vistos or (r.caso or {}).get("lider", r.asignado_a) != u["usuario"]:
                        continue
                    vistos.add(r.id)
                    propios.append(r)
                bl = L.bloques_de(propios, dia, u["usuario"], ahora, incluir_casos=True)
                bl = [b for b in bl if b.tipo == "caso"]
                if u.get("yo"):
                    estado = "en_turno"
                elif guardia and guardia.get("usuario") == u["usuario"]:
                    estado = "en_turno"
                else:
                    estado = "disponible" if CA.disponible(u, ahora) else "fuera"
                sub = {"en_turno": "de turno", "disponible": "disponible", "fuera": "fuera de horario"}[estado]
                abiertos = sum(1 for b in bl if not b.hecho)
                filas.append(L.Fila(u["usuario"], u.get("nombre") or u["usuario"], f"{sub} · {abiertos} abiertos",
                                    bl, yo=bool(u.get("yo")), estado=estado))
            sin = L.horas_sin_cobertura(cobertura(n.equipo, turnos), dia) if n.equipo else []
        for f in filas:
            L.asignar_carriles(f.bloques)
            if modo == "personas":
                ocup = sum(((b.fin - b.ini).total_seconds() for b in f.bloques if b.tipo in ("reunion", "evento", "tarea")))
                f.sub = f"{len(f.bloques)} en el día · {ocup / 3600:.1f} h ocupadas".replace(".0 h", " h")
        return filas, modo, sin

    def refrescar(self):
        self._sucio = False
        dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
        self.l_dia.setText(("Hoy · " if self.dia == date.today() else "") +
                           f"{dias[self.dia.weekday()]} {self.dia:%d/%m}")
        try:
            filas, modo, sin = self.armar()
        except Exception:
            import logging
            logging.getLogger(__name__).exception("No pude armar la línea de tiempo")
            filas, modo, sin = [], "personas", []
        self.seg_filtro.setVisible(modo == "personas")
        self.seg_quien.setVisible(modo == "personas" and not self.solo_mio)
        cfg = self.n.cfg
        self.linea.poner(filas, self.dia, cfg.usuario, cfg.puede("reasignar"), self.n.soy_lider(), modo, sin,
                         self._jornada())
        if modo == "casos":
            self.l_leyenda.setText("🟢 a tiempo · 🟡 🔴 por vencer · ⛔ vencido · borde que late: sin tomar · "
                                   "franja rosada: ningún líder en horario · arrastra un caso a otro líder para reasignarlo")
        else:
            self.l_leyenda.setText("Jade oscuro: reunión · blanco: tarea · borde punteado: reunión de Outlook, Google o "
                                   "Thunderbird (no se mueve) · arrastra de lado para cambiar la hora"
                                   + (" o a otra persona para reasignar" if cfg.puede("reasignar") else ""))
        self._mostrar_zoom()
        if self._centrado != self.dia:                  # al abrir o cambiar de dia: llevar a la hora actual
            self._centrado = self.dia
            QTimer.singleShot(0, self._centrar)

    # ------------------------------------------------------------------ zoom
    def _zoom(self, factor: float, ancla: float | None = None):
        self._zoom_a(self.linea.px_hora * factor, ancla)

    def _zoom_a(self, px: float, ancla: float | None = None):
        """Cambia el ancho de una hora manteniendo quieta la hora que estas mirando (o la del mouse)."""
        barra = self.sc.horizontalScrollBar()
        visible = self.sc.viewport().width()
        ancla = visible / 2 if ancla is None else ancla
        t = self.linea._hora_en(barra.value() + ancla)
        self.linea.poner_px_hora(max(px, self._px_dia_completo()))      # alejar mas que el dia entero no sirve
        self._mostrar_zoom()
        QTimer.singleShot(0, lambda: barra.setValue(int(max(0, self.linea._x(t) - ancla))))
        try:
            self.n.cfg.zoom_linea = round(self.linea.px_hora)
            self.n.cfg.guardar()
        except Exception:
            pass

    def _px_dia_completo(self) -> float:
        horas = max(1, self.linea.h_fin - self.linea.h_ini)
        return max(PX_MIN, (self.sc.viewport().width() - COL_NOMBRES - 16) / horas)

    def _dia_completo(self):
        self._zoom_a(self._px_dia_completo(), 0)

    def _mostrar_zoom(self):
        self.l_zoom.setText(f"{round(100 * self.linea.px_hora / PX_HORA)} %")
        self.b_menos.setEnabled(self.linea.px_hora > self._px_dia_completo() + 0.5)
        self.b_mas.setEnabled(self.linea.px_hora < PX_MAX - 0.5)

    def _centrar(self):
        barra = self.sc.horizontalScrollBar()
        if self.dia == date.today():
            x = self.linea.x_ahora() - COL_NOMBRES - self.sc.viewport().width() * 0.3
        else:
            x = self.linea._x(datetime.combine(self.dia, time(8, 0))) - COL_NOMBRES - 20
        barra.setValue(int(max(0, x)))

    # ------------------------------------------------------------------ acciones
    def _abrir(self, b: L.Bloque):
        if b.rec is None:
            return
        from .detalle import DialogoDetalle
        ajena = b.duenio != self.n.cfg.usuario
        DialogoDetalle(self.n, b.rec, f"{b.ini:%d/%m %H:%M}", self, ajena=ajena).exec()

    def _movido(self, b: L.Bloque, nuevo_ini: datetime, destino: L.Fila):
        n, yo = self.n, self.n.cfg.usuario
        rec = b.rec
        if rec is None:
            return
        minutos = int(round((nuevo_ini - b.ini).total_seconds() / 60)) if L.cambia_hora(b) else 0
        reasignar = destino.clave != b.duenio
        try:
            from .. import sonidos
            sonidos.tocar_ui(n.cfg, "tic")
        except Exception:
            pass
        if reasignar:
            if b.tipo == "caso":
                motivo, ok = QInputDialog.getText(self, "Reasignar caso",
                                                  f"Pasar «{b.titulo[:60]}» a {destino.nombre}.\n¿Por qué? "
                                                  "(queda en la bitácora y en el reporte)")
                if not ok:
                    self.refrescar()
                    return
                n.reasignar_caso(rec.id, b.duenio, {"usuario": destino.clave, "nombre": destino.nombre},
                                 motivo.strip() or "reasignado desde la línea de tiempo")
                self._avisar(f"Caso reasignado a {destino.nombre}")
                return
            if QMessageBox.question(self, "Reasignar", f"¿Paso «{b.titulo[:60]}» a {destino.nombre}?"
                                    + (f"\nQueda a las {nuevo_ini:%H:%M}." if minutos else "")) != QMessageBox.Yes:
                self.refrescar()
                return
            if minutos:
                L.mover_rec(rec, nuevo_ini)
            n.reasignar(rec, destino.clave, destino.nombre)
            self._avisar(f"«{b.titulo[:40]}» pasó a {destino.nombre}")
            return
        if not minutos:
            return
        if b.duenio == yo:
            n.mover_minutos(rec, minutos)
            self._avisar(f"«{b.titulo[:40]}» → {nuevo_ini:%H:%M}", lambda: (n.mover_minutos(rec, -minutos),
                                                                              self.refrescar()))
        else:
            n.mover_ajeno(rec, minutos)
            self._avisar(f"«{b.titulo[:40]}» → {nuevo_ini:%H:%M} (le aviso a {destino.nombre})",
                         lambda: (n.mover_ajeno(rec, -minutos), self.refrescar()))
        self.refrescar()

    def _avisar(self, texto: str, deshacer=None):
        if self.aviso is not None:
            self.aviso.mostrar(texto, deshacer)
