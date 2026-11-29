"""Tablero Kanban personal: Por hacer · En curso · Bloqueada · Hecho (arrastrar y soltar)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QListWidget, QListWidgetItem, QPushButton, QVBoxLayout)

from ..models import NOMBRE_PRIORIDAD, parse_iso
from .estilo import COLOR_PRIORIDAD, QSS

COLUMNAS = [("por_hacer", "Por hacer", "#3E7CB1"), ("en_curso", "En curso", "#C6821E"),
            ("bloqueada", "Bloqueada", "#C0433C"), ("hecho", "Hecho (7 días)", "#188A5C")]
ROL = Qt.UserRole + 7


class _Columna(QListWidget):
    soltado = Signal(str, str)            # (id de tarea, columna destino)

    def __init__(self, clave: str):
        super().__init__()
        self.clave = clave
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setWordWrap(True)
        self.setSpacing(3)
        self.setResizeMode(QListWidget.Adjust)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.ElideNone)
        self.setStyleSheet("QListWidget { background: #F4F8F5; border: none; border-radius: 12px; padding: 6px; }"
                           "QListWidget::item { background: #FFFFFF; border-radius: 10px; padding: 8px;"
                           " margin: 2px; color: #16301F; }"
                           "QListWidget::item:selected { background: #E3F1E8; color: #16301F; }")

    def dropEvent(self, e):
        origen = e.source()
        if isinstance(origen, _Columna) and origen.currentItem() is not None:
            rid = origen.currentItem().data(ROL)
            e.setDropAction(Qt.IgnoreAction)       # el tablero se vuelve a pintar desde los datos
            e.accept()
            if origen is not self:
                self.soltado.emit(rid, self.clave)
            return
        super().dropEvent(e)


class DialogoKanban(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Kanban")
        self.setStyleSheet(QSS)
        self.resize(1100, 680)
        v = QVBoxLayout(self)
        cab = QHBoxLayout()
        cab.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Mis tareas en tablero</b> "
                             "<span style='color:#4A7560'>· arrastra una tarjeta para cambiarla de columna</span>"))
        cab.addStretch(1)
        self.c_proy = QComboBox()
        self.c_proy.currentIndexChanged.connect(lambda *_: self.refrescar())
        cab.addWidget(self.c_proy)
        v.addLayout(cab)
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.cols: dict[str, _Columna] = {}
        self.titulos: dict[str, QLabel] = {}
        for clave, titulo, color in COLUMNAS:
            caja = QFrame()
            cv = QVBoxLayout(caja)
            cv.setContentsMargins(0, 0, 0, 0)
            t = QLabel(f"<b style='color:{color}'>{titulo}</b>")
            self.titulos[clave] = t
            cv.addWidget(t)
            col = _Columna(clave)
            col.soltado.connect(self._mover)
            col.itemDoubleClicked.connect(self._detalle)
            cv.addWidget(col, 1)
            self.cols[clave] = col
            fila.addWidget(caja, 1)
        v.addLayout(fila, 1)
        abajo = QHBoxLayout()
        abajo.addWidget(QLabel("«En curso» inicia el cronómetro · «Bloqueada» te pregunta a quién esperas · "
                               "doble clic: detalle", objectName="sub"))
        abajo.addStretch(1)
        b = QPushButton("Cerrar")
        b.setProperty("secundario", True)
        b.clicked.connect(self.accept)
        abajo.addWidget(b)
        v.addLayout(abajo)
        self._llenar_proyectos()
        self.refrescar()

    def _llenar_proyectos(self):
        self.c_proy.blockSignals(True)
        self.c_proy.addItem("Todos los proyectos", None)
        for p, h, t in self.n.proyectos():
            self.c_proy.addItem(f"#{p} · {h}/{t}", p)
        self.c_proy.setVisible(self.c_proy.count() > 1)
        self.c_proy.blockSignals(False)

    def _recs(self):
        from datetime import datetime, timedelta
        limite = datetime.now() - timedelta(days=7)
        proy = self.c_proy.currentData()
        out = []
        for r in self.n.agenda.mis_recordatorios():
            if r.es_reunion or r.estado == "reasignado" or (proy and r.proyecto != proy):
                continue
            if not r.pendiente and (parse_iso(r.hecho_en) or datetime.min) < limite:
                continue
            out.append(r)
        return out

    def refrescar(self):
        from ..tiempos import texto
        for col in self.cols.values():
            col.clear()
        cuenta = {k: 0 for k in self.cols}
        orden = {"critica": 0, "alta": 1, "media": 2, "baja": 3}
        for r in sorted(self._recs(), key=lambda r: (orden.get(r.prioridad, 2), (r.dt.isoformat() if r.dt else "~"), r.creado)):
            col = self.n.columna_kanban(r)
            cuenta[col] += 1
            lineas = [r.titulo]
            extra = [NOMBRE_PRIORIDAD[r.prioridad]]
            if r.proyecto:
                extra.append(f"#{r.proyecto}")
            if r.vencido:
                extra.append("vencida")
            if r.bloqueado_por:
                extra.append(f"⛔ {r.bloqueado_por}")
            if r.segundos_trabajados >= 60:
                extra.append(f"⏱ {texto(r.segundos_trabajados)}" + (" ▶" if r.cron_inicio else ""))
            if r.pasos:
                h, t = r.avance_pasos
                extra.append(f"{h}/{t} pasos")
            lineas.append(" · ".join(extra))
            it = QListWidgetItem("\n".join(lineas))
            it.setData(ROL, r.id)
            it.setForeground(QColor("#16301F" if r.pendiente else "#6B8577"))
            it.setToolTip(r.detalle[:300] if r.detalle else r.titulo)
            it.setData(Qt.DecorationRole, QColor(COLOR_PRIORIDAD[r.prioridad]))
            self.cols[col].addItem(it)
        for clave, titulo, color in COLUMNAS:
            self.titulos[clave].setText(f"<b style='color:{color}'>{titulo}</b> "
                                        f"<span style='color:#6B8577'>{cuenta[clave]}</span>")

    def _rec(self, rid):
        return next((r for r in self.n.agenda.mis_recordatorios() if r.id == rid), None)

    def _mover(self, rid: str, columna: str):
        r = self._rec(rid)
        if r is None:
            return
        por = ""
        if columna == "bloqueada":
            sug = [p.get("nombre") for p in self.n.personas_delegables() if p.get("nombre")][:20]
            por, ok = QInputDialog.getItem(self, "Bloqueada", f"«{r.titulo[:50]}» está esperando a…", [""] + sug, 0, True)
            if not ok or not por.strip():
                return
        self.n.mover_kanban(r, columna, por.strip())
        self.refrescar()

    def _detalle(self, it):
        r = self._rec(it.data(ROL))
        if r:
            from .detalle import DialogoDetalle
            DialogoDetalle(self.n, r, "", self).exec()
            self.refrescar()
