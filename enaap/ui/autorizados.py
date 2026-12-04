"""Lista de lideres autorizados (la edita un ejecutivo autorizado)."""

from __future__ import annotations

from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from .. import autorizados as AU
from .estilo import QSS


class DialogoAutorizados(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Líderes autorizados")
        self.setStyleSheet(QSS)
        self.resize(720, 520)
        raiz = nucleo.agenda.red.raiz if nucleo.cfg.carpeta_red else None
        self.raiz = raiz
        self.lista = AU.leer(raiz) if raiz else None
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Líderes autorizados</b><br><span style='color:#4A7560'>Solo "
                           "quienes estén aquí pueden usar el perfil Supervisor o Ejecutivo. Si alguien más intenta "
                           "ponérselo, Enaap lo rechaza y vuelve a su perfil establecido. Solo un ejecutivo autorizado "
                           "edita esta lista.</span>", wordWrap=True))
        if self.lista is None:
            v.addWidget(QLabel("⚠ La lista todavía no existe: al guardarla por primera vez empieza a regir para "
                               "todo el equipo. Inclúyete como ejecutivo.", wordWrap=True))
        self.t = QTableWidget(0, 3)
        self.t.setHorizontalHeaderLabels(["Usuario", "Nombre", "Perfil autorizado"])
        self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.t.setColumnWidth(0, 140)
        self.t.setColumnWidth(2, 190)
        self.t.verticalHeader().setDefaultSectionSize(38)
        self.t.verticalHeader().hide()
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        v.addWidget(self.t, 1)
        base = dict(self.lista or {})
        if self.lista is None:
            base[nucleo.cfg.usuario] = {"perfil": "ejecutivo", "nombre": nucleo.cfg.nombre_visible}
        for u, d in sorted(base.items()):
            self._fila(u, d.get("nombre", ""), d.get("perfil", "supervisor"))
        fila = QHBoxLayout()
        self.c_user = QComboBox()
        for u in sorted(nucleo.usuarios_red or getattr(nucleo, "directorio", []), key=lambda u: u.get("nombre", "")):
            self.c_user.addItem(f"{u.get('nombre') or u['usuario']} ({u['usuario']})", u)
        b_add, b_del = QPushButton("Agregar"), QPushButton("Quitar")
        for b in (b_add, b_del):
            b.setProperty("secundario", True)
        b_add.clicked.connect(self._agregar)
        b_del.clicked.connect(lambda: self.t.currentRow() >= 0 and self.t.removeRow(self.t.currentRow()))
        fila.addWidget(self.c_user, 1)
        fila.addWidget(b_add)
        fila.addWidget(b_del)
        v.addLayout(fila)
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        self.b_g = QPushButton("Guardar")
        self.b_g.clicked.connect(self._guardar)
        b_c = QPushButton("Cerrar")
        b_c.setProperty("secundario", True)
        b_c.clicked.connect(self.reject)
        abajo.addWidget(self.b_g)
        abajo.addWidget(b_c)
        v.addLayout(abajo)
        puede = bool(raiz) and AU.puede_editar(self.lista, nucleo.cfg.usuario, nucleo.cfg.perfil)
        for w in (self.b_g, b_add, b_del, self.c_user, self.t):
            w.setEnabled(puede)
        if not puede:
            v.addWidget(QLabel("Solo lectura: únicamente un ejecutivo autorizado puede editarla.", objectName="sub"))

    def _fila(self, usuario: str, nombre: str, perfil: str):
        i = self.t.rowCount()
        self.t.insertRow(i)
        self.t.setItem(i, 0, QTableWidgetItem(usuario))
        self.t.setItem(i, 1, QTableWidgetItem(nombre))
        c = QComboBox()
        c.addItem("Supervisor (líder)", "supervisor")
        c.addItem("Ejecutivo", "ejecutivo")
        c.setCurrentIndex(1 if perfil == "ejecutivo" else 0)
        self.t.setCellWidget(i, 2, c)

    def _agregar(self):
        u = self.c_user.currentData()
        if not u:
            return
        usuarios = [self.t.item(i, 0).text() for i in range(self.t.rowCount())]
        if u["usuario"].lower() in usuarios:
            return
        self._fila(u["usuario"].lower(), u.get("nombre", ""), "supervisor")

    def _guardar(self):
        lista = {}
        for i in range(self.t.rowCount()):
            u = self.t.item(i, 0).text().strip().lower()
            if u:
                previo = (self.lista or {}).get(u, {})
                lista[u] = dict(previo, perfil=self.t.cellWidget(i, 2).currentData(), nombre=self.t.item(i, 1).text())
        if not any(d["perfil"] == "ejecutivo" for d in lista.values()):
            QMessageBox.warning(self, "Líderes autorizados", "Debe quedar al menos un ejecutivo en la lista.")
            return
        if not AU.autorizado(lista, self.n.cfg.usuario, self.n.cfg.perfil):
            QMessageBox.warning(self, "Líderes autorizados", "No puedes quitarte a ti mismo: perderías el acceso.")
            return
        try:
            AU.guardar(self.raiz, lista, self.n.cfg.usuario)
        except OSError as e:
            QMessageBox.warning(self, "Líderes autorizados", f"No pude guardar en la carpeta de red: {e}")
            return
        self.n._autorizados = AU.leer(self.raiz)
        self.accept()
