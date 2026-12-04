"""Dialogo de plantillas de tareas: editar, compartir y aplicar con vista previa."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDialog, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSpinBox,
                               QSplitter, QTableWidget, QTableWidgetItem, QTimeEdit, QVBoxLayout, QWidget)
from PySide6.QtCore import QTime

from ..models import NOMBRE_PRIORIDAD, PRIORIDADES
from ..plantillas_tareas import planificar
from .estilo import QSS
from .iconos import icono


def _boton(texto, sec=True, ic=None):
    b = QPushButton(f" {texto}" if ic else texto)
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    if ic:
        b.setIcon(icono(ic, "#12704A" if sec else "#FFFFFF", 16))
    return b


class DialogoPlantillasTareas(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.pl = nucleo.plantillas_tareas()
        self.personas, self.cargas = nucleo.personas_equipo()
        self.setWindowTitle("Plantillas de tareas")
        self.setStyleSheet(QSS)
        self.resize(940, 640)
        v = QVBoxLayout(self)
        from .estilo import encabezado
        v.addWidget(QLabel(encabezado("Plantillas de tareas", "Procesos que se repiten, con responsable, día hábil y hora")))
        sp = QSplitter()
        izq = QWidget()
        iv = QVBoxLayout(izq)
        iv.setContentsMargins(0, 0, 0, 0)
        self.lista = QListWidget()
        self.lista.currentItemChanged.connect(lambda *_: self._mostrar())
        iv.addWidget(self.lista)
        b_nueva = _boton("Nueva plantilla", True, "mas")
        b_nueva.clicked.connect(self._nueva)
        iv.addWidget(b_nueva)
        sp.addWidget(izq)
        der = QWidget()
        dv = QVBoxLayout(der)
        dv.setContentsMargins(0, 0, 0, 0)
        self.e_nombre = QLineEdit(placeholderText="Nombre, p. ej. «Cierre de mes»")
        self.e_desc = QLineEdit(placeholderText="Descripción (opcional)")
        dv.addWidget(self.e_nombre)
        dv.addWidget(self.e_desc)
        self.t = QTableWidget(0, 5)
        self.t.setHorizontalHeaderLabels(["Tarea", "Responsable", "Día hábil", "Hora", "Prioridad"])
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c, w in ((1, 210), (2, 80), (3, 80), (4, 100)):
            self.t.setColumnWidth(c, w)
        self.t.verticalHeader().hide()
        self.t.verticalHeader().setDefaultSectionSize(40)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        dv.addWidget(self.t, 1)
        fila = QHBoxLayout()
        b_mas, b_menos = _boton("Agregar tarea", True, "mas"), _boton("Quitar", True, "cerrar")
        b_mas.clicked.connect(lambda: self._fila())
        b_menos.clicked.connect(lambda: self.t.currentRow() >= 0 and self.t.removeRow(self.t.currentRow()))
        fila.addWidget(b_mas)
        fila.addWidget(b_menos)
        fila.addStretch(1)
        fila.addWidget(QLabel("«Día hábil» 0 = el día que la apliques; 1 = el siguiente hábil…", objectName="sub"))
        dv.addLayout(fila)
        sp.addWidget(der)
        sp.setSizes([240, 700])
        v.addWidget(sp, 1)
        abajo = QHBoxLayout()
        self.k_compartir = QCheckBox("Compartir con el equipo (carpeta de red)")
        self.k_compartir.setVisible(bool(nucleo.cfg.carpeta_red))
        b_guardar, b_borrar = _boton("Guardar", True, "check"), _boton("Borrar", True, "cerrar")
        b_aplicar, b_cerrar = _boton("Aplicar…", False, "hoy"), _boton("Cerrar")
        b_guardar.clicked.connect(self._guardar)
        b_borrar.clicked.connect(self._borrar)
        b_aplicar.clicked.connect(self._aplicar)
        b_cerrar.clicked.connect(self.accept)
        abajo.addWidget(self.k_compartir)
        abajo.addStretch(1)
        for b in (b_borrar, b_guardar, b_aplicar, b_cerrar):
            abajo.addWidget(b)
        v.addLayout(abajo)
        self._llenar()

    # ------------------------------------------------------------------ edicion
    def _responsables(self):
        out = [("", "Yo")]
        if self.personas:
            out.append(("auto", "Automático (menos carga)"))
            out += [(p["usuario"], p.get("nombre") or p["usuario"]) for p in self.personas]
        return out

    def _llenar(self, elegir=None):
        self.lista.clear()
        for p in self.pl.todas():
            compartida = p in self.pl.compartidas
            it = QListWidgetItem(p["nombre"] + ("  · del equipo" if compartida else ""))
            it.setData(Qt.UserRole, p["nombre"])
            self.lista.addItem(it)
            if p["nombre"] == elegir:
                self.lista.setCurrentItem(it)
        if self.lista.currentItem() is None and self.lista.count():
            self.lista.setCurrentRow(0)

    def _fila(self, t: dict | None = None):
        t = t or {"titulo": "", "responsable": "auto" if self.personas else "", "dias": 0, "hora": "09:00",
                  "prioridad": "media"}
        i = self.t.rowCount()
        self.t.insertRow(i)
        self.t.setItem(i, 0, QTableWidgetItem(t["titulo"]))
        c = QComboBox()
        for u, nombre in self._responsables():
            c.addItem(nombre, u)
        c.setCurrentIndex(max(0, c.findData(t.get("responsable", ""))))
        self.t.setCellWidget(i, 1, c)
        d = QSpinBox(minimum=0, maximum=60, value=int(t.get("dias") or 0))
        self.t.setCellWidget(i, 2, d)
        h = QTimeEdit(QTime.fromString(t.get("hora") or "09:00", "HH:mm"))
        h.setDisplayFormat("HH:mm")
        self.t.setCellWidget(i, 3, h)
        pr = QComboBox()
        for x in PRIORIDADES:
            pr.addItem(NOMBRE_PRIORIDAD[x], x)
        pr.setCurrentIndex(max(0, pr.findData(t.get("prioridad", "media"))))
        self.t.setCellWidget(i, 4, pr)

    def _mostrar(self):
        it = self.lista.currentItem()
        p = self.pl.buscar(it.data(Qt.UserRole)) if it else None
        self.e_nombre.setText(p["nombre"] if p else "")
        self.e_desc.setText(p.get("descripcion", "") if p else "")
        self.t.setRowCount(0)
        for t in (p or {}).get("tareas", []):
            self._fila(t)

    def _leer(self) -> dict:
        tareas = []
        for i in range(self.t.rowCount()):
            it = self.t.item(i, 0)
            if it and it.text().strip():
                tareas.append({"titulo": it.text().strip(), "responsable": self.t.cellWidget(i, 1).currentData(),
                               "dias": self.t.cellWidget(i, 2).value(),
                               "hora": self.t.cellWidget(i, 3).time().toString("HH:mm"),
                               "prioridad": self.t.cellWidget(i, 4).currentData()})
        return {"nombre": self.e_nombre.text().strip(), "descripcion": self.e_desc.text().strip(), "tareas": tareas}

    def _nueva(self):
        self.lista.clearSelection()
        self.lista.setCurrentItem(None)
        self.e_nombre.clear()
        self.e_desc.clear()
        self.t.setRowCount(0)
        self._fila()
        self.e_nombre.setFocus()

    def _guardar(self) -> dict | None:
        p = self._leer()
        if not p["nombre"] or not p["tareas"]:
            QMessageBox.information(self, "Plantillas", "Ponle un nombre y al menos una tarea.")
            return None
        previo = self.lista.currentItem().data(Qt.UserRole) if self.lista.currentItem() else None
        self.pl.items = [x for x in self.pl.items if x["nombre"] not in (previo, p["nombre"])]
        self.pl.compartidas = [x for x in self.pl.compartidas if x["nombre"] != p["nombre"]]
        self.pl.items.append(p)
        self.pl.guardar(self.k_compartir.isChecked())
        self._llenar(p["nombre"])
        return p

    def _borrar(self):
        it = self.lista.currentItem()
        if it and QMessageBox.question(self, "Plantillas", f"¿Borrar «{it.data(Qt.UserRole)}»?") == QMessageBox.Yes:
            self.pl.items = [x for x in self.pl.items if x["nombre"] != it.data(Qt.UserRole)]
            self.pl.guardar()
            self._llenar()

    # ------------------------------------------------------------------ aplicar
    def _aplicar(self):
        p = self._guardar()
        if not p:
            return
        d = QDialog(self)
        d.setWindowTitle(f"Aplicar «{p['nombre']}»")
        d.setStyleSheet(QSS)
        d.resize(620, 460)
        v = QVBoxLayout(d)
        import html as _h
        from .estilo import encabezado
        v.addWidget(QLabel(encabezado(f"Aplicar «{_h.escape(p['nombre'])}»", "Revisa responsables, días y horas antes de crear")))
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Empieza el:"))
        hoy = date.today()
        e_base = QDateEdit(QDate(hoy.year, hoy.month, hoy.day), calendarPopup=True)
        e_base.setDisplayFormat("dd/MM/yyyy")
        fila.addWidget(e_base)
        fila.addStretch(1)
        v.addLayout(fila)
        vista = QListWidget()
        v.addWidget(vista, 1)
        yo = (self.n.cfg.usuario, self.n.cfg.nombre_visible)

        def previa():
            vista.clear()
            d.asig = planificar(p, e_base.date().toPython(), self.personas, self.cargas, yo)
            for a in d.asig:
                vista.addItem(f"{a.fecha:%a %d/%m %H:%M} · {a.titulo} — {a.nombre} · {NOMBRE_PRIORIDAD[a.prioridad]}")
        e_base.dateChanged.connect(lambda *_: previa())
        previa()
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        b_no, b_si = _boton("Cancelar"), _boton("Crear tareas", False, "check")
        b_no.clicked.connect(d.reject)
        b_si.clicked.connect(d.accept)
        abajo.addWidget(b_no)
        abajo.addWidget(b_si)
        v.addLayout(abajo)
        if d.exec():
            n = self.n.aplicar_plantilla_tareas(d.asig, p["nombre"])
            otros = len({a.usuario for a in d.asig if a.usuario})
            QMessageBox.information(self, "Plantillas", f"Listo: creé {n} tarea(s)"
                                    + (f", repartidas con {otros} persona(s) del equipo." if otros else "."))
