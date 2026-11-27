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


def _tarjeta() -> QFrame:
    f = QFrame()
    f.setStyleSheet(f"QFrame#tarjeta {{ background: {COLORS['card']}; border: 1px solid {COLORS['border']};"
                    " border-radius: 12px; }")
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
        v = QVBoxLayout(cuerpo)

        cab = QHBoxLayout()
        self.l_titulo = QLabel(objectName="titulo")
        cab.addWidget(self.l_titulo)
        cab.addStretch(1)
        self.b_excel = QPushButton("Exportar a Excel")
        self.b_excel.setProperty("secundario", True)
        self.b_excel.clicked.connect(self._exportar)
        self.b_tiempo = QPushButton("Mi tiempo")
        self.b_tiempo.setProperty("secundario", True)
        self.b_tiempo.clicked.connect(self._mi_tiempo)
        cab.addWidget(self.b_tiempo)
        self.b_jornada = QPushButton("Mi jornada")
        self.b_jornada.setProperty("secundario", True)
        self.b_jornada.setToolTip("Entradas y salidas aproximadas del mes (solo tú lo ves)")
        self.b_jornada.clicked.connect(self._jornada)
        self.b_jornada.setVisible(self.n.cfg.registro_jornada)
        cab.addWidget(self.b_jornada)
        cab.addWidget(self.b_excel)
        v.addLayout(cab)

        fila = QHBoxLayout()
        self.k_racha, self.k_mejor = Indicador("🔥 Racha actual"), Indicador("🏆 Mejor racha")
        self.k_hoy, self.k_pend = Indicador("✔ Hoy"), Indicador("Pendientes ahora")
        self.k_venc, self.k_cump = Indicador("⏰ Vencidos"), Indicador("Cumplimiento 7 días")
        for k in (self.k_racha, self.k_mejor, self.k_hoy, self.k_pend, self.k_venc, self.k_cump):
            fila.addWidget(k)
        v.addLayout(fila)

        t = _tarjeta()
        tv = QVBoxLayout(t)
        tv.addWidget(QLabel("<b>Avance vs pendientes · últimos 14 días</b>"))
        self.grafico = GraficoAvance()
        tv.addWidget(self.grafico)
        v.addWidget(t)

        fila2 = QHBoxLayout()
        self.lm_prio, self.lm_origen = ListaMeter(), ListaMeter()
        for titulo, lm in (("Pendientes por prioridad", self.lm_prio), ("Pendientes por origen", self.lm_origen)):
            c = _tarjeta()
            cv = QVBoxLayout(c)
            cv.addWidget(QLabel(f"<b>{titulo}</b>"))
            cv.addWidget(lm)
            cv.addStretch(1)
            fila2.addWidget(c)
        c = _tarjeta()
        cv = QVBoxLayout(c)
        cv.addWidget(QLabel("<b>Medallas de racha</b>"))
        self.l_medallas = QLabel(wordWrap=True)
        cv.addWidget(self.l_medallas)
        cv.addStretch(1)
        fila2.addWidget(c)
        v.addLayout(fila2)

        self.t_equipo_card = _tarjeta()
        ev = QVBoxLayout(self.t_equipo_card)
        ev.addWidget(QLabel("<b>Avance del equipo</b> <span style='color:#5C8B71'>(datos de la carpeta "
                            "compartida; cada persona publica su avance al sincronizar)</span>"))
        self.t_equipo = QTableWidget(0, 8)
        self.t_equipo.setHorizontalHeaderLabels(["Nombre", "Perfil", "🔥 Racha", "Hoy", "Logros 7 días",
                                                 "Pendientes", "Vencidos", "Cumpl. 7 días"])
        self.t_equipo.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t_equipo.verticalHeader().hide()
        self.t_equipo.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t_equipo.setSortingEnabled(True)
        self.t_equipo.sortByColumn(2, Qt.DescendingOrder)
        self.t_equipo.setMinimumHeight(180)
        ev.addWidget(self.t_equipo)
        v.addWidget(self.t_equipo_card)
        self.t_equipo_card.setVisible(bool(nucleo.cfg.permisos["ver_agenda_de"]))
        v.addStretch(1)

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
        self.l_titulo.setText(f"Tu avance, {self.n.cfg.nombre_visible}")
        hoy_ok = h.logros() >= h.meta
        self.k_racha.poner(f"{racha} día{'s' if racha != 1 else ''}",
                           "¡hoy ya suma!" if hoy_ok else "cumple la meta de hoy para sumar")
        self.k_mejor.poner(f"{mejor} día{'s' if mejor != 1 else ''}", "tu récord")
        self.k_hoy.poner(f"{h.logros()} / {h.meta}", "meta cumplida 🎉" if hoy_ok else
                         f"faltan {h.meta - h.logros()}", fraccion=h.logros() / h.meta)
        vencidos = sum(1 for r in recs if r.vencido)
        self.k_pend.poner(str(len(recs) + len(correos)), f"{len(recs)} tareas · {len(correos)} correos")
        self.k_venc.poner(str(vencidos), "⚠ requieren atención" if vencidos else "nada vencido",
                          alerta=vencidos > 0)
        cump = h.cumplimiento(7)
        self.k_cump.poner("—" if cump is None else f"{cump}%", "días con la meta cumplida",
                          fraccion=None if cump is None else cump / 100)
        self.grafico.poner(h.serie(14), h.meta)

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

        if self.t_equipo_card.isVisible():
            self._equipo()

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
