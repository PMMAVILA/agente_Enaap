"""Dashboard de avance: racha, avance vs pendientes, desgloses y tablero del equipo."""

from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QPushButton, QScrollArea, QTableWidget, QTableWidgetItem,
                               QToolTip, QVBoxLayout, QWidget)

from ..config import NOMBRE_PERFIL
from .estilo import COLORS

SERIE_LOGROS = "#188A5C"        # jade (validado con el verificador de paletas: CVD y contraste OK)
SERIE_PEND = "#3E7CB1"          # azul
TINTA, TINTA_2, TINTA_3 = COLORS["text"], COLORS["text_dim"], COLORS["text_muted"]
GRILLA = "#E4EEE6"
DIAS = ["L", "M", "X", "J", "V", "S", "D"]
METRICAS = {"logros": "Logros", "completados": "Completadas", "correos": "Correos", "vencidos": "Vencidos"}
DESCRIPCION = {"logros": "tareas completadas + correos atendidos", "completados": "tareas y recordatorios tachados",
               "correos": "correos marcados como atendidos", "vencidos": "pendientes vencidos al cierre"}


def _tarjeta() -> QFrame:
    f = QFrame()
    f.setStyleSheet(f"QFrame#tarjeta {{ background: {COLORS['card']}; border: 1px solid #E3ECE6;"
                    " border-radius: 20px; }")
    f.setObjectName("tarjeta")
    return f


class Indicador(QFrame):
    """Stat tile: etiqueta, valor grande y detalle; meter opcional (avance de hoy)."""

    def __init__(self, etiqueta: str):
        super().__init__()
        self.setObjectName("tarjeta")
        self.setStyleSheet(f"QFrame#tarjeta {{ background: {COLORS['card']}; border: 1px solid "
                           f"{COLORS['border']}; border-radius: 12px; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(2)
        self.l_et = QLabel(etiqueta)
        self.l_et.setStyleSheet(f"color:{TINTA_2}; font-size:12px;")
        self.l_val = QLabel("—")
        self.l_val.setStyleSheet(f"color:{TINTA}; font-size:28px; font-weight:800;")
        self.l_det = QLabel("")
        self.l_det.setStyleSheet(f"color:{TINTA_3}; font-size:11px;")
        self.meter = Meter()
        self.meter.setVisible(False)
        for w in (self.l_et, self.l_val, self.meter, self.l_det):
            v.addWidget(w)

    def poner(self, valor: str, detalle: str = "", fraccion: float | None = None, alerta: bool = False):
        self.l_val.setText(valor)
        self.l_val.setStyleSheet(f"color:{COLORS['danger'] if alerta else TINTA}; font-size:28px; font-weight:800;")
        self.l_det.setText(detalle)
        self.meter.setVisible(fraccion is not None)
        if fraccion is not None:
            self.meter.valor = max(0.0, min(1.0, fraccion))
            self.meter.update()


class Meter(QWidget):
    def __init__(self, color: str = SERIE_LOGROS, alto: int = 8):
        super().__init__()
        self.valor, self.color = 0.0, color
        self.setFixedHeight(alto)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(GRILLA))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if self.valor > 0:
            p.setBrush(QColor(self.color))
            w = max(r.height(), r.width() * self.valor)
            p.drawRoundedRect(QRectF(r.x(), r.y(), w, r.height()), r.height() / 2, r.height() / 2)


class GraficoAvance(QWidget):
    """Ultimos N dias: barras = logros del dia; linea = pendientes al cierre. Un solo eje
    (ambas son cantidades de tareas). Linea punteada = meta diaria. Hover: detalle del dia."""

    def __init__(self):
        super().__init__()
        self.serie: list[dict] = []
        self.meta = 3
        self.setFixedHeight(260)
        self.setMouseTracking(True)
        self._x: list[tuple[float, float]] = []

    def poner(self, serie, meta):
        self.serie, self.meta = serie, meta
        self.update()

    def _maximo(self) -> int:
        vals = [x["logros"] for x in self.serie] + [x["pendientes"] or 0 for x in self.serie] + [self.meta]
        m = max(vals or [1])
        paso = 5 if m <= 25 else 10 if m <= 60 else 25 if m <= 150 else 100
        return max(paso, ((m + paso - 1) // paso) * paso)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.serie:
            return
        izq, der, arr, aba = 36, 16, 34, 26
        w, h = self.width() - izq - der, self.height() - arr - aba
        tope = self._maximo()
        y = lambda v: arr + h - h * (v / tope)
        f = QFont()
        f.setPixelSize(11)
        p.setFont(f)
        # leyenda (2 series) arriba a la izquierda
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(SERIE_LOGROS))
        p.drawRoundedRect(QRectF(izq, 8, 10, 10), 2, 2)
        p.setPen(QColor(TINTA_2))
        p.drawText(QPointF(izq + 14, 17), "Completados y atendidos")
        x0 = izq + 170
        p.setPen(QPen(QColor(SERIE_PEND), 2))
        p.drawLine(QPointF(x0, 13), QPointF(x0 + 16, 13))
        p.setBrush(QColor(SERIE_PEND))
        p.drawEllipse(QPointF(x0 + 8, 13), 3.5, 3.5)
        p.setPen(QColor(TINTA_2))
        p.drawText(QPointF(x0 + 22, 17), "Pendientes al cierre del día")
        # grilla recesiva + eje
        pasos = 5
        for i in range(pasos + 1):
            v = tope * i / pasos
            yy = y(v)
            p.setPen(QPen(QColor(GRILLA), 1))
            p.drawLine(QPointF(izq, yy), QPointF(izq + w, yy))
            p.setPen(QColor(TINTA_3))
            p.drawText(QRectF(0, yy - 7, izq - 6, 14), Qt.AlignRight | Qt.AlignVCenter, f"{int(v)}")
        # meta (referencia)
        p.setPen(QPen(QColor(TINTA_3), 1, Qt.DashLine))
        p.drawLine(QPointF(izq, y(self.meta)), QPointF(izq + w, y(self.meta)))
        p.drawText(QPointF(izq + 4, y(self.meta) - 4), f"meta {self.meta}")
        # barras (logros) - redondeo de 4px arriba, anclado a la base, 2px de separacion
        n = len(self.serie)
        ancho = w / n
        barra = max(4.0, min(26.0, ancho - 6))
        self._x = []
        for i, d in enumerate(self.serie):
            cx = izq + ancho * i + ancho / 2
            self._x.append((cx - ancho / 2, cx + ancho / 2))
            v = d["logros"]
            if v > 0:
                top = y(v)
                path = QPainterPath()
                r = QRectF(cx - barra / 2, top, barra, arr + h - top)
                rad = min(4.0, r.height())
                path.moveTo(r.left(), r.bottom())
                path.lineTo(r.left(), r.top() + rad)
                path.quadTo(r.left(), r.top(), r.left() + rad, r.top())
                path.lineTo(r.right() - rad, r.top())
                path.quadTo(r.right(), r.top(), r.right(), r.top() + rad)
                path.lineTo(r.right(), r.bottom())
                path.closeSubpath()
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(SERIE_LOGROS))
                p.drawPath(path)
            if d["cumplido"]:                                   # dia que suma a la racha
                p.setPen(QColor(TINTA_2))
                p.drawText(QRectF(cx - 10, y(max(v, 0)) - 18, 20, 14), Qt.AlignCenter, "🔥")
            p.setPen(QColor(TINTA if d["fecha"] == date.today() else TINTA_3))
            etiqueta = "hoy" if d["fecha"] == date.today() else f"{DIAS[d['fecha'].weekday()]}{d['fecha'].day}"
            p.drawText(QRectF(cx - 18, arr + h + 4, 36, 16), Qt.AlignCenter, etiqueta)
        # linea de pendientes (2px) con marcadores de 8px y anillo de 2px del fondo
        pts = [(izq + ancho * i + ancho / 2, d["pendientes"]) for i, d in enumerate(self.serie)
               if d["pendientes"] is not None]
        if len(pts) >= 2:
            path = QPainterPath(QPointF(pts[0][0], y(pts[0][1])))
            for x, v in pts[1:]:
                path.lineTo(QPointF(x, y(v)))
            p.setPen(QPen(QColor(SERIE_PEND), 2))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        for x, v in pts:
            p.setPen(QPen(QColor(COLORS["card"]), 2))
            p.setBrush(QColor(SERIE_PEND))
            p.drawEllipse(QPointF(x, y(v)), 4, 4)
        if pts:                                                   # etiqueta directa del ultimo punto
            x, v = pts[-1]
            p.setPen(QColor(TINTA))
            p.drawText(QRectF(x - 30, y(v) - 20, 60, 14), Qt.AlignCenter, f"{v}")

    def mouseMoveEvent(self, e):
        x = e.position().x()
        for i, (a, b) in enumerate(self._x):
            if a <= x < b:
                d = self.serie[i]
                estado = {True: "🔥 día cumplido", False: "meta no alcanzada", None: "sin evaluar"}[d["cumplido"]]
                pend = "—" if d["pendientes"] is None else d["pendientes"]
                QToolTip.showText(e.globalPosition().toPoint(),
                                  f"<b>{d['fecha']:%A %d/%m}</b><br>Completados: {d['completados']}"
                                  f"<br>Correos atendidos: {d['correos']}<br>Pendientes al cierre: {pend}"
                                  f"<br>Vencidos: {d['vencidos']}<br>{estado}", self)
                return
        QToolTip.hideText()


class ListaMeter(QWidget):
    """Una fila por categoria: nombre, barra (una sola tonalidad) y cifra."""

    def __init__(self):
        super().__init__()
        self.g = QGridLayout(self)
        self.g.setContentsMargins(0, 0, 0, 0)
        self.g.setHorizontalSpacing(10)
        self.g.setVerticalSpacing(8)
        self.g.setColumnStretch(1, 1)

    def poner(self, filas: list[tuple[str, int]]):
        while self.g.count():
            w = self.g.takeAt(0).widget()
            if w:
                w.deleteLater()
        total = max(1, max((v for _, v in filas), default=1))
        for i, (nombre, v) in enumerate(filas):
            l = QLabel(nombre)
            l.setStyleSheet(f"color:{TINTA_2};")
            m = Meter(SERIE_LOGROS, 10)
            m.valor = v / total
            c = QLabel(str(v))
            c.setStyleSheet(f"color:{TINTA}; font-weight:700;")
            c.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.g.addWidget(l, i, 0)
            self.g.addWidget(m, i, 1)
            self.g.addWidget(c, i, 2)


class PanelAvance(QWidget):
    def _jornada(self):
        from .jornada import DialogoJornada
        DialogoJornada(self.n, self).exec()

    def _mi_tiempo(self):
        from .mi_tiempo import DialogoMiTiempo
        DialogoMiTiempo(self.n, self).exec()

    def __init__(self, nucleo):
        super().__init__()
        self.n = nucleo
        sc = QScrollArea()
        sc.setFrameShape(QScrollArea.NoFrame)
        sc.setWidgetResizable(True)
        cuerpo = QWidget()
        sc.setWidget(cuerpo)
        exterior = QVBoxLayout(self)
        exterior.setContentsMargins(0, 0, 0, 0)
        exterior.addWidget(sc)
        v_ext = QVBoxLayout(cuerpo)
        v_ext.setContentsMargins(0, 0, 6, 0)
        v_ext.setSpacing(14)
        from .modernos import Segmentos as _Seg
        self.es_lider = bool(nucleo.cfg.permisos["ver_agenda_de"])
        self.seg_vista = _Seg([("mio", "Mío", ""), ("equipo", "Equipo", "")])
        self.seg_vista.setVisible(self.es_lider)
        self.seg_vista.elegido.connect(self._cambiar_vista)
        v_ext.addWidget(self.seg_vista, 0, Qt.AlignLeft)
        self.w_mio = QWidget()
        v_ext.addWidget(self.w_mio)
        v = QVBoxLayout(self.w_mio)

        from .modernos import Mosaico, Segmentos
        from .graficos import GraficoBarras, GraficoLinea
        v.setSpacing(14)
        v.setContentsMargins(0, 0, 0, 0)
        self.l_titulo = QLabel()                      # compatibilidad (el titulo grande lo pone el panel)
        self.l_titulo.hide()
        cab = QHBoxLayout()
        cab.setSpacing(8)
        self.seg_met = Segmentos([(k, t, "") for k, t in METRICAS.items()])
        self.seg_met.elegido.connect(lambda _k: self.refrescar())
        self.seg_per = Segmentos([("14d", "14 días", ""), ("8s", "8 semanas", ""), ("12s", "12 semanas", "")])
        self.seg_per.elegido.connect(lambda _k: self.refrescar())
        cab.addWidget(self.seg_met)
        cab.addStretch(1)
        cab.addWidget(self.seg_per)
        self.b_excel = QPushButton("Exportar a Excel")
        self.b_excel.setProperty("secundario", True)
        self.b_excel.clicked.connect(self._exportar)
        self.b_tiempo = QPushButton("Mi tiempo")
        self.b_tiempo.setProperty("secundario", True)
        self.b_tiempo.clicked.connect(self._mi_tiempo)
        self.b_jornada = QPushButton("Mi jornada")
        self.b_jornada.setProperty("secundario", True)
        self.b_jornada.setToolTip("Entradas y salidas aproximadas del mes (solo tú lo ves)")
        self.b_jornada.clicked.connect(self._jornada)
        self.b_jornada.setVisible(self.n.cfg.registro_jornada)
        for b in (self.b_tiempo, self.b_jornada, self.b_excel):
            cab.addWidget(b)
        v.addLayout(cab)

        # tarjetas del periodo elegido
        fila = QHBoxLayout()
        fila.setSpacing(14)
        self.m_total = Mosaico("avance", "#E3F1E8", "#188A5C", "Total", oscuro=True)
        self.m_mejor = Mosaico("llama", "#FDF1E4", "#C6821E", "Mejor")
        self.m_ultimo = Mosaico("agenda", "#E6EEF7", "#3E7CB1", "Último")
        self.m_prom = Mosaico("equipo", "#E3F1E8", "#188A5C", "Promedio")
        for m in (self.m_total, self.m_mejor, self.m_ultimo, self.m_prom):
            fila.addWidget(m)
        v.addLayout(fila)

        # graficos: linea (periodo) + barras (por semana)
        fila_g = QHBoxLayout()
        fila_g.setSpacing(14)
        t = _tarjeta()
        tv = QVBoxLayout(t)
        tv.setContentsMargins(20, 16, 20, 12)
        self.l_graf = QLabel()
        tv.addWidget(self.l_graf)
        self.grafico_linea = GraficoLinea()
        tv.addWidget(self.grafico_linea, 1)
        fila_g.addWidget(t, 3)
        t2 = _tarjeta()
        tv2 = QVBoxLayout(t2)
        tv2.setContentsMargins(20, 16, 20, 12)
        self.l_barras = QLabel()
        tv2.addWidget(self.l_barras)
        self.grafico_barras = GraficoBarras()
        tv2.addWidget(self.grafico_barras, 1)
        fila_g.addWidget(t2, 2)
        v.addLayout(fila_g)

        # tu racha y tu estado de hoy
        fila_r = QHBoxLayout()
        fila_r.setSpacing(14)
        self.k_racha = Mosaico("llama", "#FDF1E4", "#C6821E", "Racha actual")
        self.k_hoy = Mosaico("check", "#E3F1E8", "#188A5C", "Hoy")
        self.k_pend = Mosaico("hoy", "#E6EEF7", "#3E7CB1", "Pendientes ahora")
        self.k_venc = Mosaico("recordatorio", "#FBE7E5", "#C0433C", "Vencidos")
        self.k_cump = Mosaico("avance", "#E3F1E8", "#188A5C", "Cumplimiento 7 días")
        for k in (self.k_racha, self.k_hoy, self.k_pend, self.k_venc, self.k_cump):
            fila_r.addWidget(k)
        v.addLayout(fila_r)
        self.grafico = None                         # (el grafico antiguo de 14 dias se reemplazo)

        fila2 = QHBoxLayout()
        self.lm_prio, self.lm_origen = ListaMeter(), ListaMeter()
        for titulo, lm in (("Pendientes por prioridad", self.lm_prio), ("Pendientes por origen", self.lm_origen)):
            c = _tarjeta()
            cv = QVBoxLayout(c)
            cv.setContentsMargins(20, 16, 20, 16)
            cv.addWidget(QLabel(f"<b style='font-size:15px'>{titulo}</b>"))
            cv.addWidget(lm)
            cv.addStretch(1)
            fila2.addWidget(c)
        c = _tarjeta()
        cv = QVBoxLayout(c)
        cv.setContentsMargins(20, 16, 20, 16)
        cv.addWidget(QLabel("<b style='font-size:15px'>Medallas de racha</b>"))
        self.l_medallas = QLabel(wordWrap=True)
        cv.addWidget(self.l_medallas)
        cv.addStretch(1)
        fila2.addWidget(c)
        v.addLayout(fila2)

        self.t_equipo_card = _tarjeta()
        ev = QVBoxLayout(self.t_equipo_card)
        ev.setContentsMargins(20, 16, 20, 16)
        ev.addWidget(QLabel("<b style='font-size:15px'>Avance de cada persona</b><br><span style='color:#4A7560'>"
                            "Datos de la carpeta compartida: cada persona publica su avance al sincronizar</span>"))
        self.t_equipo = QTableWidget(0, 8)
        self.t_equipo.setHorizontalHeaderLabels(["Nombre", "Perfil", "🔥 Racha", "Hoy", "Logros 7 días",
                                                 "Pendientes", "Vencidos", "Cumpl. 7 días"])
        self.t_equipo.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t_equipo.verticalHeader().hide()
        self.t_equipo.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t_equipo.setSortingEnabled(True)
        self.t_equipo.sortByColumn(2, Qt.DescendingOrder)
        self.t_equipo.setMinimumHeight(220)
        self.t_equipo.setShowGrid(False)
        self.t_equipo.setStyleSheet("QTableWidget { border: none; }")
        ev.addWidget(self.t_equipo)
        self.t_equipo_card.setVisible(self.es_lider)
        from .reportes import PanelReportesEquipo
        self.w_equipo = PanelReportesEquipo(nucleo, self.t_equipo_card)
        self.w_equipo.hide()
        v_ext.addWidget(self.w_equipo)
        v_ext.addStretch(1)

        self._sucio = True
        nucleo.datos_cambio.connect(self._pedir)
        nucleo.equipo_cambio.connect(self._pedir)

    def _pedir(self):
        if self.isVisible():
            self.refrescar()
        else:
            self._sucio = True

    def showEvent(self, e):
        super().showEvent(e)
        if self._sucio:
            self.refrescar()

    # ------------------------------------------------------------------ datos
    def refrescar(self):
        self._sucio = False
        h = self.n.historial
        recs = [r for r in self.n.recordatorios() if r.pendiente]
        correos = self.n.correos_pendientes()
        racha, mejor = h.racha(), h.mejor_racha()
        hoy_ok = h.logros() >= h.meta
        self.k_racha.poner(f"{racha} día{'s' if racha != 1 else ''}", f"Mejor racha: {mejor} días")
        self.k_hoy.poner(f"{h.logros()}/{h.meta}", "¡Meta cumplida!" if hoy_ok else f"Faltan {h.meta - h.logros()}")
        vencidos = sum(1 for r in recs if r.vencido)
        self.k_pend.poner(str(len(recs) + len(correos)), f"{len(recs)} tareas · {len(correos)} correos")
        self.k_venc.poner(str(vencidos), "Requieren atención" if vencidos else "Nada vencido")
        cump = h.cumplimiento(7)
        self.k_cump.poner("—" if cump is None else f"{cump}%", "Días con la meta cumplida")
        self._graficos()

        prio = {"critica": 0, "alta": 0, "media": 0, "baja": 0}
        for x in recs + correos:
            prio[x.prioridad] = prio.get(x.prioridad, 0) + 1
        self.lm_prio.poner([("Crítica", prio["critica"]), ("Alta", prio["alta"]),
                            ("Media", prio["media"]), ("Baja", prio["baja"])])
        orig = {"Tareas propias": 0, "Asignadas por otros": 0, "Reuniones": 0, "Desde correos": 0}
        for r in recs:
            if r.origen == "convocatoria" or r.es_reunion:
                orig["Reuniones"] += 1
            elif r.origen == "reasignacion" and r.creado_por != self.n.cfg.usuario:
                orig["Asignadas por otros"] += 1
            elif r.origen == "correo":
                orig["Desde correos"] += 1
            else:
                orig["Tareas propias"] += 1
        orig["Correos pendientes"] = len(correos)
        self.lm_origen.poner(sorted(orig.items(), key=lambda x: -x[1]))

        partes = []
        for n_, icono, texto, ganada in h.medallas():
            estilo = "" if ganada else "color:#B9C9BE;"
            partes.append(f"<span style='font-size:24px;{'' if ganada else 'opacity:0.35;'}'>"
                          f"{icono if ganada else '🔒'}</span> <span style='{estilo}'>{texto}</span>")
        self.l_medallas.setText("<br>".join(partes))

        if self.es_lider:
            self._equipo()
            if self.w_equipo.isVisible():
                self.w_equipo.refrescar()

    def _cambiar_vista(self, clave: str):
        from .modernos import entrar
        equipo = clave == "equipo"
        self.w_mio.setVisible(not equipo)
        self.w_equipo.setVisible(equipo)
        if equipo:
            self.w_equipo.refrescar()
        entrar(self.w_equipo if equipo else self.w_mio, 8, 200)

    # ------------------------------------------------------------------ graficos del periodo
    def datos(self, metrica: str, periodo: str) -> dict:
        """Serie del periodo, barras por semana y el periodo anterior (para comparar)."""
        h = self.n.historial

        def val(x):
            if metrica == "logros":
                return (x.get("logros") if "logros" in x else (x.get("completados", 0) + x.get("correos", 0))) or 0
            return x.get(metrica) or 0

        if periodo == "14d":
            serie = h.serie(28)
            previa, actual = serie[:14], serie[14:]
            etiquetas = [f"{x['fecha']:%d/%m}" for x in actual]
            unidad, sem = "día", 8
        else:
            n = 8 if periodo == "8s" else 12
            semanas = h.semanas(2 * n)
            previa, actual = semanas[:n], semanas[n:]
            from datetime import date as _d
            etiquetas = [f"{_d.fromisoformat(x['semana']):%d/%m}" for x in actual]
            unidad, sem = "semana", n
        barras = h.semanas(sem)
        from datetime import date as _d2
        return {"valores": [val(x) for x in actual], "etiquetas": etiquetas,
                "previo": sum(val(x) for x in previa), "unidad": unidad,
                "barras": [val(x) for x in barras],
                "etiquetas_barras": [f"{_d2.fromisoformat(x['semana']):%d/%m}" for x in barras],
                "meta": h.meta if (metrica == "logros" and periodo == "14d") else None}

    def _graficos(self):
        metrica, periodo = self.seg_met.actual, self.seg_per.actual
        d = self.datos(metrica, periodo)
        vals, et, u = d["valores"], d["etiquetas"], d["unidad"]
        nombre = METRICAS[metrica]
        total = sum(vals)
        malo_si_sube = metrica == "vencidos"
        nota = ""
        if d["previo"]:
            cambio = round(100 * (total - d["previo"]) / d["previo"])
            flecha = "↑" if cambio > 0 else ("↓" if cambio < 0 else "→")
            nota = f"{flecha} {abs(cambio)} % vs el periodo anterior"
        self.m_total.l_et.setText(f"Total · {nombre.lower()}")
        self.m_total.poner(str(total), nota or DESCRIPCION[metrica].capitalize())
        self.m_total.poner_serie(vals)
        if vals:
            k = (vals.index(min(vals)) if malo_si_sube else vals.index(max(vals)))
            self.m_mejor.l_et.setText(f"{'Mejor' if not malo_si_sube else 'Menos vencidos'} {u}")
            self.m_mejor.poner(str(vals[k]), f"{'Semana del' if u == 'semana' else 'El'} {et[k]}")
            self.m_ultimo.l_et.setText("Hoy" if u == "día" else "Esta semana")
            self.m_ultimo.poner(str(vals[-1]), f"{'Semana del' if u == 'semana' else 'El'} {et[-1]}")
            prom = total / len(vals)
            self.m_prom.l_et.setText(f"Promedio por {u}")
            self.m_prom.poner(f"{prom:.1f}".replace(".0", "") if prom < 10 else f"{prom:.0f}",
                              f"En {len(vals)} {u}{'s' if len(vals) != 1 else ''}")
        per_txt = {"14d": "últimos 14 días", "8s": "últimas 8 semanas", "12s": "últimas 12 semanas"}[periodo]
        self.l_graf.setText(f"<b style='font-size:15px'>{nombre}</b><br><span style='color:#4A7560'>"
                            f"{DESCRIPCION[metrica].capitalize()} · {per_txt}"
                            + (" · línea punteada: meta diaria" if d["meta"] else "") + "</span>")
        self.l_barras.setText("<b style='font-size:15px'>Por semana</b><br><span style='color:#4A7560'>"
                              "Pasa el mouse sobre una barra para leerla</span>")
        self.grafico_linea.poner(vals, et, meta=d["meta"], nombre=nombre)
        self.grafico_barras.poner(d["barras"], d["etiquetas_barras"])

    def _equipo(self):
        filas = []
        for u in self.n.equipo:
            a = u.get("avance") or {}
            filas.append(u | {"_a": a})
        self.t_equipo.setSortingEnabled(False)
        self.t_equipo.setRowCount(len(filas))
        for i, u in enumerate(sorted(filas, key=lambda x: -(x["_a"].get("racha") or 0))):
            a = u["_a"]
            vals = [u.get("nombre", u["usuario"]), NOMBRE_PERFIL.get(u.get("perfil"), ""),
                    a.get("racha"), f"{a.get('hoy', 0)}/{a.get('meta', '—')}" if a else "—",
                    a.get("logros_7d"), a.get("pendientes"), a.get("vencidos"),
                    None if a.get("cumplimiento_7d") is None else a["cumplimiento_7d"]]
            for j, val in enumerate(vals):
                it = QTableWidgetItem()
                if isinstance(val, (int, float)) and val is not None:
                    it.setData(Qt.DisplayRole, val)          # ordena como numero
                    if j == 7:
                        it.setText(f"{val}%")
                else:
                    it.setText("—" if val is None else str(val))
                if j == 6 and isinstance(val, int) and val > 0:
                    it.setForeground(QColor(COLORS["danger"]))
                self.t_equipo.setItem(i, j, it)
        self.t_equipo.setSortingEnabled(True)
        self.t_equipo.sortByColumn(2, Qt.DescendingOrder)

    def _exportar(self):
        import os
        import sys
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        docs = Path.home() / "Documents"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar avance", str((docs if docs.is_dir() else Path.home())
                                              / f"Enaap_avance_{datetime.now():%Y%m%d}.xlsx"), "Excel (*.xlsx)")
        if not ruta:
            return
        wb = Workbook()
        ws = wb.active
        ws.title = "Mi avance"
        ws.append(["Fecha", "Completados", "Correos atendidos", "Logros", "Pendientes al cierre", "Vencidos",
                   "Día cumplido"])
        for d in self.n.historial.serie(60):
            ws.append([d["fecha"], d["completados"], d["correos"], d["logros"], d["pendientes"], d["vencidos"],
                       {True: "Sí", False: "No", None: ""}[d["cumplido"]]])
        if self.n.equipo:
            we = wb.create_sheet("Equipo")
            we.append(["Nombre", "Usuario", "Perfil", "Racha", "Mejor racha", "Hoy", "Meta", "Logros 7 días",
                       "Pendientes", "Vencidos", "Cumplimiento 7 días %", "Actualizado"])
            for u in self.n.equipo:
                a = u.get("avance") or {}
                we.append([u.get("nombre"), u.get("usuario"), NOMBRE_PERFIL.get(u.get("perfil"), ""),
                           a.get("racha"), a.get("mejor_racha"), a.get("hoy"), a.get("meta"), a.get("logros_7d"),
                           a.get("pendientes"), a.get("vencidos"), a.get("cumplimiento_7d"), a.get("actualizado")])
        for hoja in wb.worksheets:
            for c in hoja[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="188A5C")
            hoja.freeze_panes = "A2"
            hoja.auto_filter.ref = hoja.dimensions
            for col in hoja.columns:
                hoja.column_dimensions[col[0].column_letter].width = 16
        try:
            wb.save(ruta)
        except PermissionError:
            QMessageBox.warning(self, "Exportar", "No pude guardar: ¿el archivo está abierto en Excel?")
            return
        if QMessageBox.question(self, "Exportar", f"Avance exportado a:\n{ruta}\n\n¿Abrirlo ahora?") == QMessageBox.Yes:
            if sys.platform == "win32":
                os.startfile(ruta)              # noqa: S606
