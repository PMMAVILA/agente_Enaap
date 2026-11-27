"""Casos con plazo: registrar (tipo, titulo, plantilla), cerrar, editar tipos y el pop-up de alerta."""

from __future__ import annotations

import html
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from .. import casos as CA
from .estilo import QSS


class DialogoCaso(QDialog):
    def __init__(self, nucleo, parent=None, correo=None):
        super().__init__(parent)
        self.n, self.correo = nucleo, correo
        self.setWindowTitle("Nuevo caso")
        self.setStyleSheet(QSS)
        self.resize(620, 640)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:17px'>Nuevo caso</b><br><span style='color:#4A7560'>Elige el tipo: "
                           "el plazo se calcula solo y tu líder recibe la alerta.</span>", wordWrap=True))
        f = QFormLayout()
        self.tipos = nucleo.tipos_caso()
        self.c_tipo = QComboBox()
        for t in self.tipos:
            self.c_tipo.addItem(f"{t['nombre']}  ·  {CA.plazo_texto(t)}", t)
        self.e_titulo = QLineEdit(placeholderText="Resumen corto: «Cliente solicita baja del servicio»")
        self.e_numero = QLineEdit(placeholderText="N° de caso / ticket (opcional)")
        self.e_cliente = QLineEdit(placeholderText="Nombre o código del cliente (opcional)")
        self.c_lider = QComboBox()
        lideres = nucleo.lideres()
        for u in lideres:
            self.c_lider.addItem(f"Derivar a {u.get('nombre') or u['usuario']} (líder)", u)
        self.c_lider.addItem("Lo atiendo yo", None)
        i = next((k for k, u in enumerate(lideres) if u["usuario"] == nucleo.cfg.caso_lider), 0)
        self.c_lider.setCurrentIndex(i if lideres else self.c_lider.count() - 1)
        self.l_vence = QLabel()
        f.addRow("Tipo de caso:", self.c_tipo)
        f.addRow("Título:", self.e_titulo)
        f.addRow("N° de caso:", self.e_numero)
        f.addRow("Cliente:", self.e_cliente)
        f.addRow("Responsable:", self.c_lider)
        f.addRow("Plazo:", self.l_vence)
        v.addLayout(f)
        v.addWidget(QLabel("<b>Detalle</b> <span style='color:#6B8577'>(plantilla del tipo; complétala)</span>"))
        self.e_texto = QPlainTextEdit()
        v.addWidget(self.e_texto, 1)
        if not nucleo.cfg.carpeta_red or not lideres:
            v.addWidget(QLabel("Sin carpeta de red o sin supervisores registrados: el caso queda en tu agenda.",
                               objectName="sub", wordWrap=True))
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        b_no, b_si = QPushButton("Cancelar"), QPushButton("Registrar caso")
        b_no.setProperty("secundario", True)
        b_no.clicked.connect(self.reject)
        b_si.clicked.connect(self._registrar)
        abajo.addWidget(b_no)
        abajo.addWidget(b_si)
        v.addLayout(abajo)
        self._editado = False
        self.e_texto.textChanged.connect(lambda: setattr(self, "_editado", self._editado or self.e_texto.hasFocus()))
        self.c_tipo.currentIndexChanged.connect(lambda *_: self._cambio_tipo())
        for e in (self.e_numero, self.e_cliente):
            e.textChanged.connect(lambda *_: self._cambio_tipo(solo_si_no_editado=True))
        if correo is not None:
            self.e_titulo.setText(correo.asunto[:120])
            self.e_numero.setText(CA.detectar_numero(f"{correo.asunto} {correo.cuerpo[:2000]}"))
            self.e_cliente.setText(correo.remitente.split("<")[0].strip().strip('"'))
        self._cambio_tipo()
        self.t = QTimer(self, interval=30_000, timeout=self._pintar_vence)
        self.t.start()

    def _cambio_tipo(self, solo_si_no_editado: bool = False):
        if solo_si_no_editado and self._editado:
            self._pintar_vence()
            return
        t = self.c_tipo.currentData()
        texto = CA.completar_plantilla(t.get("plantilla", ""), self.e_cliente.text().strip(), self.e_numero.text().strip())
        if self.correo is not None and self.correo.cuerpo:
            texto += "\n\n— Correo —\n" + self.correo.cuerpo.strip()[:1500]
        self.e_texto.blockSignals(True)
        self.e_texto.setPlainText(texto)
        self.e_texto.blockSignals(False)
        self._editado = False
        self._pintar_vence()

    def _pintar_vence(self):
        t = self.c_tipo.currentData()
        vence = CA.vencimiento(t, datetime.now(), self.n.cfg.jornada_fin)
        hoy = vence.date() == datetime.now().date()
        self.l_vence.setText(f"<b>{CA.plazo_texto(t)}</b> · vence {'hoy' if hoy else vence.strftime('%a %d/%m')} "
                             f"a las {vence:%H:%M}")

    def _registrar(self):
        if not self.e_titulo.text().strip():
            QMessageBox.information(self, "Caso", "Ponle un título al caso.")
            self.e_titulo.setFocus()
            return
        self.rec = self.n.crear_caso(self.c_tipo.currentData(), self.e_titulo.text(), self.e_texto.toPlainText(),
                                     self.e_numero.text(), self.e_cliente.text(), self.c_lider.currentData(),
                                     self.correo)
        self.accept()


def cerrar(nucleo, rec, parent=None) -> bool:
    d = QDialog(parent)
    d.setWindowTitle("Cerrar caso")
    d.setStyleSheet(QSS)
    d.resize(480, 300)
    v = QVBoxLayout(d)
    v.addWidget(QLabel(f"<b>{html.escape(rec.titulo)}</b>", wordWrap=True))
    k = QCheckBox("Se informó al cliente la solución")
    nota = QPlainTextEdit(placeholderText="Cómo se resolvió (opcional)")
    v.addWidget(k)
    v.addWidget(nota, 1)
    fila = QHBoxLayout()
    fila.addStretch(1)
    b_no, b_si = QPushButton("Cancelar"), QPushButton("Cerrar caso")
    b_no.setProperty("secundario", True)
    b_no.clicked.connect(d.reject)

    def ok():
        if not k.isChecked() and QMessageBox.question(
                d, "Cerrar caso", "No marcaste que se informó al cliente. ¿Cerrar igual?") != QMessageBox.Yes:
            return
        d.accept()
    b_si.clicked.connect(ok)
    fila.addWidget(b_no)
    fila.addWidget(b_si)
    v.addLayout(fila)
    if d.exec():
        nucleo.cerrar_caso(rec, k.isChecked(), nota.toPlainText())
        return True
    return False


class PopupCaso(QFrame):
    """Alerta siempre visible (abajo a la derecha) para el lider o el ejecutivo."""
    accion = Signal(str, object)          # ("tomar" | "abrir" | "cerrar" | "luego", rec o aviso)

    COLORES = {"nuevo": ("#3E7CB1", "#E6EEF7", "📋 Nuevo caso derivado"),
               "por_vencer": ("#C6821E", "#FBF0DA", "⏰ Caso por vencer"),
               "vencido": ("#C0433C", "#FBE7E5", "⛔ Caso vencido"),
               "ejecutivo": ("#C0433C", "#FBE7E5", "⛔ Caso vencido en tu equipo")}

    def __init__(self, nivel: str, titulo: str, lineas: list[str], dato, tomado: bool = True):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.dato = dato
        borde, fondo, cab = self.COLORES.get(nivel, self.COLORES["nuevo"])
        self.setStyleSheet(QSS + f"QFrame#pop {{ background: {fondo}; border: 2px solid {borde}; border-radius: 14px; }}")
        self.setObjectName("pop")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel(f"<b style='color:{borde}; font-size:15px'>{cab}</b>"))
        v.addWidget(QLabel(f"<b style='font-size:14px'>{html.escape(titulo)}</b>", wordWrap=True))
        for x in lineas:
            v.addWidget(QLabel(html.escape(x), wordWrap=True))
        fila = QHBoxLayout()
        botones = []
        if nivel != "ejecutivo":
            if not tomado:
                botones.append(("tomar", "✋ Lo tomo", False))
            botones += [("abrir", "Ver", True), ("cerrar", "Cerrar caso", True)]
        else:
            botones.append(("abrir", "Ver tablero", True))
        botones.append(("luego", "En 10 min" if nivel != "ejecutivo" else "Entendido", True))
        for clave, texto, sec in botones:
            b = QPushButton(texto)
            b.setProperty("secundario", sec)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, c=clave: (self.accion.emit(c, self.dato), self.close()))
            fila.addWidget(b)
        v.addLayout(fila)
        self.setFixedWidth(460)
        self.adjustSize()

    def mostrar(self, apilado: int = 0):
        pant = QGuiApplication.primaryScreen().availableGeometry()
        self.move(pant.right() - self.width() - 20, pant.bottom() - self.height() - 20 - apilado)
        self.show()
        self.raise_()


class DialogoTiposCaso(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Tipos de caso")
        self.setStyleSheet(QSS)
        self.resize(820, 520)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:17px'>Tipos de caso</b><br><span style='color:#4A7560'>Plazo en "
                           "horas (por ejemplo 2, 48, 0.5) o «fin_dia» para «dentro del mismo día». En la plantilla "
                           "puedes usar {cliente}, {numero} y {fecha}.</span>", wordWrap=True))
        self.t = QTableWidget(0, 3)
        self.t.setHorizontalHeaderLabels(["Tipo", "Plazo", "Plantilla"])
        self.t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.t.setColumnWidth(0, 200)
        self.t.setColumnWidth(1, 90)
        self.t.verticalHeader().setDefaultSectionSize(70)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.cellDoubleClicked.connect(self._editar_plantilla)
        for tp in nucleo.tipos_caso():
            self._fila(tp)
        v.addWidget(self.t, 1)
        fila = QHBoxLayout()
        b_mas, b_menos = QPushButton("Agregar tipo"), QPushButton("Quitar")
        for b in (b_mas, b_menos):
            b.setProperty("secundario", True)
        b_mas.clicked.connect(lambda: self._fila({"nombre": "", "plazo": "24", "plantilla": "Cliente: {cliente}\n"
                                                                                       "N° de caso: {numero}\n"}))
        b_menos.clicked.connect(lambda: self.t.currentRow() >= 0 and self.t.removeRow(self.t.currentRow()))
        fila.addWidget(b_mas)
        fila.addWidget(b_menos)
        fila.addStretch(1)
        self.k_equipo = QCheckBox("Usar estos tipos para todo el equipo (carpeta de red)")
        self.k_equipo.setVisible(bool(nucleo.cfg.carpeta_red) and nucleo.cfg.perfil in ("supervisor", "ejecutivo"))
        fila.addWidget(self.k_equipo)
        b_g = QPushButton("Guardar")
        b_g.clicked.connect(self._guardar)
        fila.addWidget(b_g)
        v.addLayout(fila)

    def _fila(self, tp: dict):
        i = self.t.rowCount()
        self.t.insertRow(i)
        self.t.setItem(i, 0, QTableWidgetItem(tp.get("nombre", "")))
        self.t.setItem(i, 1, QTableWidgetItem(str(tp.get("plazo", ""))))
        it = QTableWidgetItem(tp.get("plantilla", "").replace("\n", " ⏎ "))
        it.setData(Qt.UserRole, tp.get("plantilla", ""))
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        it.setToolTip("Doble clic para editar la plantilla")
        self.t.setItem(i, 2, it)

    def _editar_plantilla(self, fila: int, col: int):
        if col != 2:
            return
        from PySide6.QtWidgets import QInputDialog
        it = self.t.item(fila, 2)
        texto, ok = QInputDialog.getMultiLineText(self, "Plantilla", "Texto que se precarga al elegir este tipo:",
                                                  it.data(Qt.UserRole) or "")
        if ok:
            it.setData(Qt.UserRole, texto)
            it.setText(texto.replace("\n", " ⏎ "))

    def _guardar(self):
        tipos = []
        for i in range(self.t.rowCount()):
            nombre = (self.t.item(i, 0).text() if self.t.item(i, 0) else "").strip()
            plazo = (self.t.item(i, 1).text() if self.t.item(i, 1) else "").strip() or "24"
            if nombre:
                tipos.append({"nombre": nombre, "plazo": plazo,
                              "plantilla": (self.t.item(i, 2).data(Qt.UserRole) or "") if self.t.item(i, 2) else ""})
        if not tipos:
            QMessageBox.information(self, "Tipos de caso", "Deja al menos un tipo.")
            return
        self.n.guardar_tipos_caso(tipos, self.k_equipo.isChecked())
        self.accept()
