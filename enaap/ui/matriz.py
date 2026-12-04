"""Matriz urgente / importante con arrastrar y soltar."""

from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QListWidgetItem,
                               QMessageBox, QPushButton, QVBoxLayout)

from ..matriz import CUADRANTES, cuadrante
from ..models import NOMBRE_PRIORIDAD
from .estilo import QSS
from .kanban import ROL, _Columna


class DialogoMatriz(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Urgente / importante")
        self.setStyleSheet(QSS)
        self.resize(1000, 700)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>¿Qué hago primero?</b> <span style='color:#4A7560'>· arrastra "
                           "una tarea a otro cuadrante · «Delegar» la pasa a alguien del equipo · «Descartar» la cierra"
                           "</span>"))
        g = QGridLayout()
        g.setSpacing(10)
        self.cols, self.titulos = {}, {}
        for i, (clave, titulo, sub, color) in enumerate(CUADRANTES):
            caja = QFrame()
            cv = QVBoxLayout(caja)
            cv.setContentsMargins(0, 0, 0, 0)
            t = QLabel()
            self.titulos[clave] = (t, titulo, sub, color)
            cv.addWidget(t)
            col = _Columna(clave)
            col.soltado.connect(self._mover)
            col.itemDoubleClicked.connect(self._detalle)
            cv.addWidget(col, 1)
            self.cols[clave] = col
            g.addWidget(caja, i // 2, i % 2)
        v.addLayout(g, 1)
        abajo = QHBoxLayout()
        abajo.addWidget(QLabel("Urgente = vencida o para hoy/mañana · Importante = crítica, alta o de un proyecto. "
                               "Lo que muevas a mano se respeta.", objectName="sub"))
        abajo.addStretch(1)
        b = QPushButton("Cerrar")
        b.setProperty("secundario", True)
        b.clicked.connect(self.accept)
        abajo.addWidget(b)
        v.addLayout(abajo)
        self.refrescar()

    def refrescar(self):
        for col in self.cols.values():
            col.clear()
        cuenta = {k: 0 for k in self.cols}
        orden = {"critica": 0, "alta": 1, "media": 2, "baja": 3}
        recs = [r for r in self.n.agenda.pendientes() if not r.es_reunion and not r.bloqueado_por]
        for r in sorted(recs, key=lambda r: (not r.vencido, orden.get(r.prioridad, 2))):
            k = cuadrante(r)
            cuenta[k] += 1
            extra = [NOMBRE_PRIORIDAD[r.prioridad]] + (["vencida"] if r.vencido else []) \
                + ([f"#{r.proyecto}"] if r.proyecto else []) + (["✋ a mano"] if r.cuadrante else [])
            it = QListWidgetItem(f"{r.titulo}\n{' · '.join(extra)}")
            it.setData(ROL, r.id)
            self.cols[k].addItem(it)
        for k, (t, titulo, sub, color) in self.titulos.items():
            t.setText(f"<b style='color:{color}'>{titulo}</b> <span style='color:#6B8577'>{cuenta[k]} · {sub}</span>")

    def _rec(self, rid):
        return next((r for r in self.n.agenda.pendientes() if r.id == rid), None)

    def _mover(self, rid: str, destino: str):
        r = self._rec(rid)
        if r is None:
            return
        if destino == "delegar":
            personas = self.n.personas_delegables()
            if self.n.cfg.carpeta_red and personas:
                nombres = [p.get("nombre") or p["usuario"] for p in personas]
                elec, ok = QInputDialog.getItem(self, "Delegar", f"¿A quién le pasas «{r.titulo[:50]}»?", nombres, 0, False)
                if ok:
                    p = personas[nombres.index(elec)]
                    nota, _ = QInputDialog.getText(self, "Delegar", "Indicaciones (opcional):")
                    self.n.delegar_tarea(r, p["usuario"], elec, nota or "")
                    QMessageBox.information(self, "Delegar", f"Listo: «{r.titulo[:50]}» pasó a {elec}. "
                                            "Te queda como bloqueada hasta que la cierre.")
            else:
                self.n.poner_cuadrante(r, "delegar")
        elif destino == "descartar":
            resp = QMessageBox.question(self, "Descartar", f"¿Cerrar «{r.titulo[:60]}» como descartada?\n\n"
                                        "«No» la deja en este cuadrante para más adelante.",
                                        QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
            if resp == QMessageBox.Yes:
                self.n.descartar(r)
            elif resp == QMessageBox.No:
                self.n.poner_cuadrante(r, "descartar")
        else:
            self.n.poner_cuadrante(r, destino)
        self.refrescar()

    def _detalle(self, it):
        r = self._rec(it.data(ROL))
        if r:
            from .detalle import DialogoDetalle
            DialogoDetalle(self.n, r, "", self).exec()
            self.refrescar()
