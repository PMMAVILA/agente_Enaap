"""Visto bueno: pedirlo (cualquier perfil) y aprobar u observar (supervisor)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout)

from .estilo import QSS

ROL = Qt.UserRole + 11


def pedir(nucleo, rec, parent=None) -> bool:
    sup = nucleo.supervisores()
    if not nucleo.cfg.carpeta_red or not sup:
        QMessageBox.information(parent, "Visto bueno", "Necesitas la carpeta de red del equipo y un supervisor "
                                "registrado en Enaap.")
        return False
    d = QDialog(parent)
    d.setWindowTitle("Pedir visto bueno")
    d.setStyleSheet(QSS)
    d.resize(480, 280)
    v = QVBoxLayout(d)
    import html as _h
    from .estilo import encabezado
    v.addWidget(QLabel(encabezado("Pedir visto bueno", f"«{_h.escape(rec.titulo[:80])}» · queda bloqueada hasta que te "
                                  "respondan"), wordWrap=True))
    f = QFormLayout()
    c = QComboBox()
    for u in sup:
        c.addItem(u.get("nombre") or u["usuario"], u)
    nota = QPlainTextEdit(placeholderText="Qué necesitas que revise (opcional)")
    nota.setMaximumHeight(90)
    f.addRow("¿A quién?", c)
    f.addRow("Nota:", nota)
    v.addLayout(f)
    fila = QHBoxLayout()
    fila.addStretch(1)
    b_no, b_si = QPushButton("Cancelar"), QPushButton("Pedir visto bueno")
    b_no.setProperty("secundario", True)
    b_no.clicked.connect(d.reject)
    b_si.clicked.connect(d.accept)
    fila.addWidget(b_no)
    fila.addWidget(b_si)
    v.addLayout(fila)
    if not d.exec():
        return False
    u = c.currentData()
    nucleo.pedir_aprobacion(rec, u["usuario"], u.get("nombre") or u["usuario"], nota.toPlainText())
    return True


class DialogoAprobaciones(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Por aprobar")
        self.setStyleSheet(QSS)
        self.resize(720, 520)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Tareas que esperan tu visto bueno</b>"))
        self.lista = QListWidget()
        self.lista.setWordWrap(True)
        self.lista.itemDoubleClicked.connect(self._detalle)
        v.addWidget(self.lista, 1)
        fila = QHBoxLayout()
        fila.addStretch(1)
        b_obs = QPushButton("✏ Observar…")
        b_obs.setProperty("secundario", True)
        b_ok = QPushButton("✅ Aprobar")
        b_c = QPushButton("Cerrar")
        b_c.setProperty("secundario", True)
        b_obs.clicked.connect(lambda: self._resolver(False))
        b_ok.clicked.connect(lambda: self._resolver(True))
        b_c.clicked.connect(self.accept)
        for b in (b_obs, b_ok, b_c):
            fila.addWidget(b)
        v.addLayout(fila)
        self.refrescar()

    def refrescar(self):
        from ..models import parse_iso
        self.lista.clear()
        for r in self.n.por_aprobar():
            a = r.aprobacion
            f = parse_iso(a.get("solicitada"))
            it = QListWidgetItem(f"{r.titulo}\n{r.asignado_a_nombre or r.asignado_a}"
                                 + (f" · pedido el {f:%d/%m %H:%M}" if f else "")
                                 + (f" · «{a.get('nota')}»" if a.get("nota") else ""))
            it.setData(ROL, r)
            self.lista.addItem(it)
        if not self.lista.count():
            it = QListWidgetItem("No hay nada esperando tu visto bueno. 👍")
            it.setFlags(Qt.NoItemFlags)
            self.lista.addItem(it)

    def _sel(self):
        it = self.lista.currentItem()
        return it.data(ROL) if it else None

    def _resolver(self, aprobada: bool):
        r = self._sel()
        if r is None:
            return
        com = ""
        if not aprobada:
            com, ok = QInputDialog.getMultiLineText(self, "Observar", f"¿Qué debe corregir en «{r.titulo[:50]}»?")
            if not ok or not com.strip():
                return
        self.n.resolver_aprobacion(r, aprobada, com)
        row = self.lista.currentRow()
        self.lista.takeItem(row)
        if not self.lista.count():
            self.refrescar()

    def _detalle(self, it):
        r = it.data(ROL)
        if r:
            from .detalle import DialogoDetalle
            DialogoDetalle(self.n, r, "", self, ajena=True).exec()
