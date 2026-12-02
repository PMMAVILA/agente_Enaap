"""Panel «Lo siguiente» (tarjeta jade oscura a la derecha de Hoy)."""

from __future__ import annotations

import html
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .. import siguiente as S
from .iconos import pixmap

QSS_SIG = """
QFrame#sig { border: none; border-radius: 24px;
    background: qlineargradient(x1:0, y1:0, x2:0.6, y2:1, stop:0 #14704B, stop:1 #0B4D33); }
QFrame#sig QLabel { background: transparent; color: #FFFFFF; }
QFrame#principal { background: rgba(255,255,255,0.09); border: 1px solid rgba(255,255,255,0.14); border-radius: 18px; }
QFrame#fila_sig { background: transparent; border-radius: 12px; }
QFrame#fila_sig:hover { background: rgba(255,255,255,0.08); }
QPushButton#sig_pri { background: #FFFFFF; color: #0D5A3C; border-radius: 15px; padding: 6px 14px; font-weight: 800; }
QPushButton#sig_pri:hover { background: #E3F1E8; }
QPushButton#sig_sec { background: rgba(255,255,255,0.12); color: #FFFFFF; border-radius: 15px; padding: 6px 12px;
    font-weight: 700; }
QPushButton#sig_sec:hover { background: rgba(255,255,255,0.22); }
"""

ICONO = {"reunion": "reunion", "evento": "agenda", "tarea": "hoy", "caso": "tablero", "promesa": "enviado"}
NOMBRE = {"reunion": "Reunión", "evento": "Reunión", "tarea": "Tarea", "caso": "Caso", "promesa": "Promesa al cliente"}
TONO = {"vencido": "#FF9B94", "rojo": "#FFC27A", "ambar": "#F7DA8B", "verde": "#9BE3BF"}


class _Fila(QFrame):
    clic = Signal()

    def __init__(self, it: S.Item, ahora: datetime):
        super().__init__(objectName="fila_sig")
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 6, 8, 6)
        h.setSpacing(12)
        hora = QLabel(f"{it.cuando:%H:%M}" if it.cuando.date() == ahora.date() else f"{it.cuando:%d/%m}")
        hora.setStyleSheet("font-size: 14px; font-weight: 800; color: #FFFFFF;")
        hora.setFixedWidth(46)
        col = QVBoxLayout()
        col.setSpacing(0)
        t = QLabel(html.escape(it.titulo[:48]))
        t.setStyleSheet("font-size: 13px; font-weight: 700;")
        d = QLabel(html.escape((NOMBRE[it.tipo] + (" · " + it.detalle if it.detalle else ""))[:52]))
        d.setStyleSheet("font-size: 11px; color: #BFE3CF;")
        col.addWidget(t)
        col.addWidget(d)
        h.addWidget(hora, 0, Qt.AlignTop)
        h.addLayout(col, 1)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clic.emit()
        super().mouseReleaseEvent(e)


class PanelSiguiente(QFrame):
    """Muestra lo que viene. `accion(clave, item)`: abrir, preparar, mas15, avisar15, tomar, cerrar,
    respondi, hecho, acta."""
    accion = Signal(str, object)

    def __init__(self, nombre: str = ""):
        super().__init__(objectName="sig")
        from .tema import es_cristal
        self.setStyleSheet(QSS_SIG if not es_cristal() else QSS_SIG.replace(
            "background: qlineargradient(x1:0, y1:0, x2:0.6, y2:1, stop:0 #14704B, stop:1 #0B4D33);",
            "background: qlineargradient(x1:0, y1:0, x2:0.6, y2:1, stop:0 rgba(47,181,124,0.30),"
            " stop:1 rgba(255,255,255,0.05)); border: 1px solid rgba(255,255,255,0.12);")
            # el boton principal sigue blanco sobre el vidrio (rgb(): no pasa por la traduccion de colores)
            + "QPushButton#sig_pri { background: rgb(255,255,255); color: rgb(13,90,60); }"
            " QPushButton#sig_pri:hover { background: rgb(214,245,228); }")
        self.setFixedWidth(330)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(20, 18, 20, 18)
        self.v.setSpacing(10)
        cab = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(0)
        t = QLabel("Lo siguiente")
        t.setStyleSheet("font-size: 18px; font-weight: 800;")
        self.l_sub = QLabel(f"Tu día, {nombre}" if nombre else "Tu día")
        self.l_sub.setStyleSheet("font-size: 12px; color: #BFE3CF;")
        col.addWidget(t)
        col.addWidget(self.l_sub)
        cab.addLayout(col, 1)
        punto = QLabel()
        punto.setFixedSize(12, 12)
        punto.setStyleSheet("background: #7FE0B0; border-radius: 6px; border: 2px solid rgba(255,255,255,0.4);")
        cab.addWidget(punto, 0, Qt.AlignTop)
        self.v.addLayout(cab)
        self.zona = QVBoxLayout()
        self.zona.setSpacing(8)
        self.v.addLayout(self.zona, 1)
        self._items: list[S.Item] = []
        self.t = QTimer(self, interval=30_000, timeout=self._pintar)     # la cuenta regresiva avanza sola
        self.t.start()

    def poner(self, items: list[S.Item]) -> None:
        self._items = list(items)
        self._pintar()

    # ------------------------------------------------------------------ dibujo
    def _limpiar(self) -> None:
        while self.zona.count():
            it = self.zona.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                while it.layout().count():
                    w = it.layout().takeAt(0).widget()
                    if w:
                        w.deleteLater()

    def _pintar(self) -> None:
        ahora = datetime.now()
        self._limpiar()
        principal, despues = S.ordenar(self._items, ahora)
        if principal is None:
            vacio = QLabel("Nada agendado por ahora.<br><span style='color:#BFE3CF'>Agrega una reunión o una tarea "
                           "con hora y aparecerá aquí.</span>", wordWrap=True)
            vacio.setStyleSheet("font-size: 13px;")
            self.zona.addWidget(vacio)
            self.zona.addStretch(1)
            return
        self.zona.addWidget(self._tarjeta(principal, ahora))
        if despues:
            l = QLabel("Después")
            l.setStyleSheet("font-size: 12px; font-weight: 700; color: #BFE3CF; padding-top: 6px;")
            self.zona.addWidget(l)
            for it in despues:
                f = _Fila(it, ahora)
                f.clic.connect(lambda x=it: self.accion.emit("abrir", x))
                self.zona.addWidget(f)
        self.zona.addStretch(1)

    def _tarjeta(self, it: S.Item, ahora: datetime) -> QWidget:
        caja = QFrame(objectName="principal")
        v = QVBoxLayout(caja)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(6)
        arriba = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(pixmap(ICONO[it.tipo], "#7FE0B0", 15, 2.4))
        tono = TONO.get(it.extra.get("estado"), "#BFE3CF") if it.tipo == "caso" else (
            "#FFC27A" if it.urgente else "#BFE3CF")
        cuenta = QLabel(S.cuenta(it, ahora))
        cuenta.setStyleSheet(f"font-size: 12px; font-weight: 800; color: {tono};")
        arriba.addWidget(ic)
        arriba.addWidget(cuenta, 1)
        v.addLayout(arriba)
        tit = QLabel(html.escape(it.titulo), wordWrap=True)
        tit.setStyleSheet("font-size: 19px; font-weight: 800;")
        v.addWidget(tit)
        det = []
        if it.tipo in ("reunion", "evento"):
            det.append(f"{it.cuando:%H:%M}–{it.fin:%H:%M}" if it.fin else f"{it.cuando:%H:%M}")
        if it.detalle:
            det.append(it.detalle)
        if it.tipo == "evento" and it.extra.get("fuente"):
            det.append(it.extra["fuente"].capitalize())
        if det:
            d = QLabel(html.escape(" · ".join(det)), wordWrap=True)
            d.setStyleSheet("font-size: 12px; color: #D4F0E0;")
            v.addWidget(d)
        botones = self._botones(it)
        fila = QHBoxLayout()
        fila.setSpacing(6)
        for k, (clave, texto, principal) in enumerate(botones):
            b = QPushButton(texto, objectName="sig_pri" if principal else "sig_sec")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, c=clave: self.accion.emit(c, it))
            fila.addWidget(b)
        fila.addStretch(1)
        v.addSpacing(4)
        v.addLayout(fila)
        return caja

    @staticmethod
    def _botones(it: S.Item) -> list[tuple[str, str, bool]]:
        if it.tipo == "caso":
            out = [] if it.extra.get("tomado") else [("tomar", "✋ Lo tomo", True)]
            return out + [("cerrar", "Cerrar caso", not out), ("abrir", "Ver", False)]
        if it.tipo == "promesa":
            return [("respondi", "✔ Ya le respondí", True), ("abrir", "Ver", False)]
        if it.tipo == "tarea":
            return [("hecho", "✔ Hecho", True), ("mas15", "+15 min", False), ("abrir", "Abrir", False)]
        b = [("abrir", "Abrir", True), ("preparar", "Preparar", False)]
        if it.en_curso:
            b.append(("acta", "Acta", False))
        else:
            b.append(("mas15", "+15 min", False) if it.movible else ("avisar15", "Avisarme en 15", False))
        if it.tipo == "evento" and it.rec is not None:          # sincronizada: se puede dar por atendida
            b.append(("hecho", "✔", False))
        return b
