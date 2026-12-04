"""Objetivos de la semana: definirlos, vincular tareas y ver el avance."""

from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
                               QPushButton, QVBoxLayout, QWidget)

from ..objetivos import avance, semana_de
from .estilo import QSS


class DialogoObjetivos(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.obj = nucleo.objetivos()
        self.setWindowTitle("Objetivos de la semana")
        self.setStyleSheet(QSS)
        self.resize(720, 560)
        from datetime import date
        lunes = date.fromisoformat(semana_de())
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"<b style='font-size:24px;font-weight:800;color:#16301F'>Objetivos de la semana del {lunes:%d/%m}</b><br><span "
                           "style='color:#4A7560'>Hasta 5. Vincula tareas a cada uno: el avance se calcula solo.</span>",
                           wordWrap=True))
        self.filas = []
        actuales = self.obj.de()
        for i in range(5):
            o = actuales[i] if i < len(actuales) else None
            w = QWidget()
            h = QVBoxLayout(w)
            h.setContentsMargins(0, 4, 0, 4)
            fila = QHBoxLayout()
            k = QCheckBox()
            k.setToolTip("Marcar como logrado")
            k.setChecked(bool(o and o.get("hecho")))
            e = QLineEdit(o["texto"] if o else "", placeholderText=f"Objetivo {i + 1}" + (" (p. ej. «Cerrar el informe de gestión»)" if i == 0 else ""))
            fila.addWidget(k)
            fila.addWidget(e, 1)
            c = QComboBox()
            c.addItem("+ vincular tarea…", None)
            for r in self.n.agenda.pendientes():
                if not r.es_reunion:
                    c.addItem(r.titulo[:60], r.id)
            c.setMaximumWidth(230)
            fila.addWidget(c)
            h.addLayout(fila)
            barra = QProgressBar(textVisible=True)
            barra.setFixedHeight(14)
            barra.setStyleSheet("QProgressBar { background: #EDF3EE; border: none; border-radius: 7px; font-size: 10px; "
                                "color:#16301F; text-align:center }"
                                "QProgressBar::chunk { background: #188A5C; border-radius: 7px; }")
            h.addWidget(barra)
            l_t = QLabel(objectName="sub", wordWrap=True)
            h.addWidget(l_t)
            v.addWidget(w)
            self.filas.append({"id": o["id"] if o else None, "k": k, "e": e, "c": c, "barra": barra, "l": l_t})
            c.activated.connect(lambda _i, f=self.filas[-1]: self._vincular(f))
        v.addStretch(1)
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        b_g = QPushButton("Guardar")
        b_g.clicked.connect(self._guardar)
        b_c = QPushButton("Cerrar")
        b_c.setProperty("secundario", True)
        b_c.clicked.connect(self.accept)
        abajo.addWidget(b_g)
        abajo.addWidget(b_c)
        v.addLayout(abajo)
        self._pintar()

    def _pintar(self):
        objs = {o["id"]: o for o in self.obj.de()}
        recs = self.n.agenda.mis_recordatorios()
        for f in self.filas:
            o = objs.get(f["id"])
            if not o:
                f["barra"].setVisible(False)
                f["l"].setText("")
                continue
            h, t, pct = avance(o, recs)
            f["barra"].setVisible(True)
            f["barra"].setValue(int(pct))
            f["barra"].setFormat(f"{int(pct)}%")
            tareas = [r for r in recs if r.objetivo == o["id"]]
            f["l"].setText(" · ".join(("✔ " if not r.pendiente else "") + r.titulo[:40] for r in tareas) or
                           "Sin tareas vinculadas: márcalo como logrado cuando lo cumplas.")

    def _guardar(self):
        textos = [f["e"].text() for f in self.filas]
        nuevos = self.obj.poner(textos)
        por_texto = {o["texto"]: o for o in nuevos}
        for f in self.filas:
            o = por_texto.get(f["e"].text().strip())
            f["id"] = o["id"] if o else None
            if o:
                self.obj.marcar(o["id"], f["k"].isChecked())
        self._pintar()
        self.n._cambio()

    def _vincular(self, f):
        rid = f["c"].currentData()
        f["c"].setCurrentIndex(0)
        if not rid:
            return
        if not f["id"]:
            self._guardar()
        if not f["id"]:
            return
        r = next((x for x in self.n.agenda.mis_recordatorios() if x.id == rid), None)
        if r:
            r.objetivo = f["id"]
            self.n.guardar(r)
            self._pintar()
