"""Dialogos «Mis notas» y «Plantillas de respuesta»."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget)

from ..plantillas_respuesta import DEFECTO, completar
from .estilo import QSS
from .iconos import icono


def _boton(texto, sec=True, ic=None):
    b = QPushButton(f" {texto}" if ic else texto)
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    if ic:
        b.setIcon(icono(ic, "#12704A" if sec else "#FFFFFF", 16))
    return b


class _ListaEditor(QDialog):
    def __init__(self, titulo: str, parent=None, sub: str = ""):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setStyleSheet(QSS)
        self.resize(780, 560)
        v = QVBoxLayout(self)
        from .estilo import encabezado
        v.addWidget(QLabel(encabezado(titulo, sub)))
        sp = QSplitter()
        self.lista = QListWidget()
        self.lista.currentItemChanged.connect(lambda *_: self._mostrar())
        sp.addWidget(self.lista)
        der = QWidget()
        self.dv = QVBoxLayout(der)
        self.dv.setContentsMargins(0, 0, 0, 0)
        sp.addWidget(der)
        sp.setSizes([260, 520])
        v.addWidget(sp, 1)
        self.botones = QHBoxLayout()
        v.addLayout(self.botones)

    def _id(self):
        it = self.lista.currentItem()
        return it.data(Qt.UserRole) if it else None


class DialogoNotas(_ListaEditor):
    def __init__(self, nucleo, elegir: str | None = None, parent=None):
        super().__init__("Mis notas", parent, "Ideas rápidas; conviértelas en tarea cuando quieras")
        self.n = nucleo
        self.notas = nucleo.notas()
        self.dv.addWidget(QLabel("<b>Nota</b> <span style='color:#4A7560'>· escribe libre; desde Ctrl+K: "
                                 "«nota: …»</span>"))
        self.e = QPlainTextEdit(placeholderText="Escribe tu nota…")
        self.dv.addWidget(self.e, 1)
        b_nueva, b_guardar = _boton("Nueva", True, "mas"), _boton("Guardar", False, "check")
        b_tarea, b_copiar = _boton("Convertir en tarea", True, "hoy"), _boton("Copiar", True, "abrir")
        b_borrar, b_cerrar = _boton("Borrar", True, "cerrar"), _boton("Cerrar")
        b_nueva.clicked.connect(self._nueva)
        b_guardar.clicked.connect(self._guardar)
        b_tarea.clicked.connect(self._tarea)
        b_copiar.clicked.connect(lambda: QApplication.clipboard().setText(self.e.toPlainText()))
        b_borrar.clicked.connect(self._borrar)
        b_cerrar.clicked.connect(self.accept)
        for b in (b_nueva, b_guardar, b_tarea, b_copiar, b_borrar):
            self.botones.addWidget(b)
        self.botones.addStretch(1)
        self.botones.addWidget(b_cerrar)
        self._llenar(elegir)

    def _llenar(self, elegir=None):
        self.lista.clear()
        for nota in self.notas.items:
            it = QListWidgetItem(f"{nota['texto'].splitlines()[0][:40]}\n{nota['fecha'][8:10]}/{nota['fecha'][5:7]} "
                                 f"{nota['fecha'][11:16]}")
            it.setData(Qt.UserRole, nota["id"])
            self.lista.addItem(it)
            if nota["id"] == elegir:
                self.lista.setCurrentItem(it)
        if self.lista.currentItem() is None and self.lista.count():
            self.lista.setCurrentRow(0)
        if not self.lista.count():
            self.e.clear()

    def _mostrar(self):
        nid = self._id()
        nota = next((x for x in self.notas.items if x["id"] == nid), None)
        self.e.setPlainText(nota["texto"] if nota else "")

    def _nueva(self):
        self.lista.setCurrentItem(None)
        self.lista.clearSelection()
        self.e.clear()
        self.e.setFocus()

    def _guardar(self):
        texto = self.e.toPlainText().strip()
        if not texto:
            return
        nid = self._id()
        if nid:
            self.notas.editar(nid, texto)
        else:
            nid = self.notas.agregar(texto)["id"]
        self._llenar(nid)

    def _tarea(self):
        self._guardar()
        nid = self._id()
        nota = next((x for x in self.notas.items if x["id"] == nid), None)
        if nota:
            rec = self.n.nota_a_tarea(nota)
            self.notas = self.n.notas()
            self._llenar()
            QMessageBox.information(self, "Notas", f"Listo: «{rec.titulo}» ahora es una tarea en Hoy.")

    def _borrar(self):
        nid = self._id()
        if nid and QMessageBox.question(self, "Notas", "¿Borrar esta nota?") == QMessageBox.Yes:
            self.notas.borrar(nid)
            self._llenar()


class DialogoPlantillasRespuesta(_ListaEditor):
    def __init__(self, nucleo, parent=None):
        super().__init__("Plantillas de respuesta", parent,
                         "Respuestas listas con {nombre}, {asunto}, {fecha}, {manana} y {mi_nombre}")
        self.n = nucleo
        self.pl = nucleo.plantillas_respuesta()
        self.e_nombre = QLineEdit(placeholderText="Nombre (p. ej. Recibido, lo reviso hoy)")
        self.e_texto = QPlainTextEdit()
        self.l_vista = QLabel(wordWrap=True, objectName="sub")
        self.e_texto.textChanged.connect(self._vista)
        self.dv.addWidget(QLabel("<b>Nombre</b>"))
        self.dv.addWidget(self.e_nombre)
        self.dv.addWidget(QLabel("<b>Texto</b> <span style='color:#4A7560'>· campos: {nombre} {asunto} {fecha} "
                                 "{manana} {mi_nombre}</span>"))
        self.dv.addWidget(self.e_texto, 1)
        self.dv.addWidget(self.l_vista)
        b_nueva, b_guardar = _boton("Nueva", True, "mas"), _boton("Guardar", False, "check")
        b_borrar, b_ej = _boton("Borrar", True, "cerrar"), _boton("Restaurar ejemplos", True, "refrescar")
        b_cerrar = _boton("Cerrar")
        b_nueva.clicked.connect(self._nueva)
        b_guardar.clicked.connect(self._guardar)
        b_borrar.clicked.connect(self._borrar)
        b_ej.clicked.connect(self._ejemplos)
        b_cerrar.clicked.connect(self.accept)
        for b in (b_nueva, b_guardar, b_borrar, b_ej):
            self.botones.addWidget(b)
        self.botones.addStretch(1)
        self.botones.addWidget(b_cerrar)
        self._llenar()

    def _llenar(self, elegir=None):
        self.lista.clear()
        for p in self.pl.items:
            it = QListWidgetItem(p["nombre"])
            it.setData(Qt.UserRole, p["nombre"])
            self.lista.addItem(it)
            if p["nombre"] == elegir:
                self.lista.setCurrentItem(it)
        if self.lista.currentItem() is None and self.lista.count():
            self.lista.setCurrentRow(0)

    def _mostrar(self):
        p = self.pl.buscar(self._id() or "")
        self.e_nombre.setText(p["nombre"] if p else "")
        self.e_texto.setPlainText(p["texto"] if p else "")

    def _vista(self):
        from types import SimpleNamespace
        ej = SimpleNamespace(remitente="Juan Pérez <juan@empresa.pe>", asunto="Conformidad de servicio")
        self.l_vista.setText("<b>Así se verá:</b><br>" + completar(self.e_texto.toPlainText(), ej,
                                                                  self.n.cfg.nombre_visible).replace("\n", "<br>"))

    def _nueva(self):
        self.lista.clearSelection()
        self.lista.setCurrentItem(None)
        self.e_nombre.clear()
        self.e_texto.setPlainText("Hola {nombre},\n\n\n\nSaludos,\n{mi_nombre}")
        self.e_nombre.setFocus()

    def _guardar(self):
        nombre, texto = self.e_nombre.text().strip(), self.e_texto.toPlainText().strip()
        if not nombre or not texto:
            return
        previo = self._id()
        self.pl.items = [p for p in self.pl.items if p["nombre"] not in (previo, nombre)]
        self.pl.items.append({"nombre": nombre, "texto": texto})
        self.pl.guardar()
        self._llenar(nombre)

    def _borrar(self):
        nombre = self._id()
        if nombre and QMessageBox.question(self, "Plantillas", f"¿Borrar «{nombre}»?") == QMessageBox.Yes:
            self.pl.items = [p for p in self.pl.items if p["nombre"] != nombre]
            self.pl.guardar()
            self._llenar()

    def _ejemplos(self):
        existentes = {p["nombre"] for p in self.pl.items}
        self.pl.items += [dict(d) for d in DEFECTO if d["nombre"] not in existentes]
        self.pl.guardar()
        self._llenar()
