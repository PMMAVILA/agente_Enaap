"""Detalle de un pendiente con sus subtareas (pasos) y barra de avance."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout)

from ..models import NOMBRE_PRIORIDAD
from .estilo import QSS
from .iconos import icono


def barra_texto(hechos: int, total: int, ancho: int = 6) -> str:
    """«▰▰▰▱▱▱ 3/6 pasos» para mostrar en listas."""
    if not total:
        return ""
    llenos = round(ancho * hechos / total)
    return f"{'▰' * llenos}{'▱' * (ancho - llenos)} {hechos}/{total} pasos"


def _boton(texto, sec=True, ic=None):
    b = QPushButton(f" {texto}" if ic else texto)
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    if ic:
        b.setIcon(icono(ic, "#12704A" if sec else "#FFFFFF", 16))
    return b


class DialogoDetalle(QDialog):
    def __init__(self, nucleo, rec, cuando: str = "", parent=None, ajena: bool = False):
        super().__init__(parent)
        self.n, self.rec, self.ajena = nucleo, rec, ajena
        self.setWindowTitle(rec.titulo)
        self.setStyleSheet(QSS)
        self.resize(560, 560)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"<b style='font-size:17px'>{rec.titulo}</b><br><span style='color:#4A7560'>"
                           f"{cuando or 'sin hora'} · prioridad {NOMBRE_PRIORIDAD[rec.prioridad].lower()}"
                           + (f" · creado por {rec.creado_por_nombre}" if rec.creado_por_nombre else "")
                           + (f" · de {rec.asignado_a_nombre or rec.asignado_a}" if ajena else "") + "</span>",
                           wordWrap=True))
        from PySide6.QtCore import QDate
        from PySide6.QtWidgets import QCheckBox, QDateEdit
        fila_c = QHBoxLayout()
        self.k_comp = QCheckBox("Comprometido para")
        self.e_comp = QDateEdit(calendarPopup=True)
        self.e_comp.setDisplayFormat("dd/MM/yyyy")
        if rec.compromiso:
            self.e_comp.setDate(QDate.fromString(rec.compromiso[:10], "yyyy-MM-dd"))
            self.k_comp.setChecked(True)
        else:
            self.e_comp.setDate(QDate.currentDate().addDays(1))
            self.e_comp.setEnabled(False)
        self.k_comp.toggled.connect(self.e_comp.setEnabled)
        from ..compromiso import texto
        self.l_comp = QLabel(texto(rec.compromiso), objectName="sub")
        fila_c.addWidget(self.k_comp)
        fila_c.addWidget(self.e_comp)
        fila_c.addWidget(self.l_comp)
        fila_c.addStretch(1)
        v.addLayout(fila_c)
        self.e_detalle = QPlainTextEdit(rec.detalle, placeholderText="Notas de la tarea…")
        self.e_detalle.setMaximumHeight(100)
        v.addWidget(self.e_detalle)
        from PySide6.QtWidgets import QStackedWidget, QWidget
        from .modernos import Segmentos
        self.seg = Segmentos([("pasos", "Pasos", "#188A5C"), ("bitacora", "Bitácora", "#188A5C")])
        self.pest = QStackedWidget()
        self.seg.elegido.connect(lambda k: self.pest.setCurrentIndex(0 if k == "pasos" else 1))
        fila_seg = QHBoxLayout()
        fila_seg.addWidget(self.seg)
        fila_seg.addStretch(1)
        v.addLayout(fila_seg)
        w_pasos = QWidget()
        vp = QVBoxLayout(w_pasos)
        vp.setContentsMargins(0, 6, 0, 0)
        cab = QHBoxLayout()
        self.barra = QProgressBar(textVisible=True)
        self.barra.setFixedHeight(18)
        self.barra.setStyleSheet("QProgressBar { background: #EDF3EE; border: none; border-radius: 9px; color: #16301F;"
                                 " font-size: 11px; font-weight: 600; text-align: center; }"
                                 "QProgressBar::chunk { background: #188A5C; border-radius: 9px; }")
        cab.addWidget(self.barra, 1)
        vp.addLayout(cab)
        self.lista = QListWidget()
        self.lista.itemChanged.connect(self._cambio)
        vp.addWidget(self.lista, 1)
        fila = QHBoxLayout()
        self.e_paso = QLineEdit(placeholderText="Nuevo paso y Enter (p. ej. «Pedir datos a contabilidad»)")
        self.e_paso.returnPressed.connect(self._agregar)
        b_quitar = _boton("Quitar", True, "cerrar")
        b_quitar.clicked.connect(self._quitar)
        fila.addWidget(self.e_paso, 1)
        fila.addWidget(b_quitar)
        vp.addLayout(fila)
        self.pest.addWidget(w_pasos)
        # bitacora: comentarios con fecha y autor (tuyos y de tu equipo)
        w_bit = QWidget()
        vb = QVBoxLayout(w_bit)
        vb.setContentsMargins(0, 6, 0, 0)
        self.l_bit = QListWidget()
        self.l_bit.setWordWrap(True)
        self.l_bit.setSelectionMode(QListWidget.NoSelection)
        vb.addWidget(self.l_bit, 1)
        fb = QHBoxLayout()
        self.e_com = QLineEdit(placeholderText="Escribe un avance o comentario y Enter (p. ej. «Ya pedí la firma»)")
        self.e_com.returnPressed.connect(self._comentar)
        b_com = _boton("Comentar", False, "check")
        b_com.clicked.connect(self._comentar)
        fb.addWidget(self.e_com, 1)
        fb.addWidget(b_com)
        vb.addLayout(fb)
        self.pest.addWidget(w_bit)
        v.addWidget(self.pest, 1)
        self._llenar_bitacora()
        abajo = QHBoxLayout()
        self.b_hecho = _boton("Marcar tarea como hecha" if rec.pendiente else "Reabrir tarea", True, "check")
        self.b_hecho.clicked.connect(self._alternar_hecho)
        b_guardar = _boton("Guardar", False, "check")
        b_guardar.clicked.connect(self._guardar)
        abajo.addWidget(self.b_hecho)
        abajo.addStretch(1)
        abajo.addWidget(b_guardar)
        v.addLayout(abajo)
        self._llenando = True
        for p in rec.pasos:
            self._item(p["texto"], p.get("hecho", False))
        self._llenando = False
        self._barra()
        if ajena:                                   # tarea de otra persona: solo se comenta
            self.e_detalle.setReadOnly(True)
            for w in (self.k_comp, self.e_comp, self.e_paso, b_quitar, self.b_hecho, b_guardar):
                w.setVisible(False)
            self.lista.setEnabled(False)
            self.seg.elegir("bitacora")
            self.e_com.setFocus()

    def _llenar_bitacora(self):
        from datetime import datetime
        self.l_bit.clear()
        for c in reversed(self.rec.bitacora or []):
            try:
                f = datetime.fromisoformat(c["fecha"]).strftime("%d/%m %H:%M")
            except (KeyError, ValueError):
                f = ""
            quien = "Tú" if c.get("por") == self.n.cfg.usuario else (c.get("por_nombre") or c.get("por") or "")
            it = QListWidgetItem(f"{f} · {quien}\n{c.get('texto', '')}")
            self.l_bit.addItem(it)
        if not self.rec.bitacora:
            it = QListWidgetItem("Sin comentarios todavía. Anota avances, acuerdos o bloqueos: quedan con fecha y autor.")
            it.setFlags(Qt.NoItemFlags)
            self.l_bit.addItem(it)
        n = len(self.rec.bitacora or [])
        self.seg.poner_cuentas({"pasos": len(self.rec.pasos) or None, "bitacora": n or None})

    def _comentar(self):
        t = self.e_com.text().strip()
        if not t:
            return
        if not self.ajena:                      # no perder lo editado en pasos/notas
            self.rec.pasos = self._pasos()
            self.rec.detalle = self.e_detalle.toPlainText().strip()
        self.n.comentar(self.rec, t)
        self.e_com.clear()
        self._llenar_bitacora()

    def _item(self, texto, hecho=False):
        it = QListWidgetItem(texto)
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
        it.setCheckState(Qt.Checked if hecho else Qt.Unchecked)
        self._tachar(it)
        self.lista.addItem(it)

    @staticmethod
    def _tachar(it):
        f = it.font()
        f.setStrikeOut(it.checkState() == Qt.Checked)
        it.setFont(f)

    def _pasos(self) -> list[dict]:
        return [{"texto": self.lista.item(i).text().strip(), "hecho": self.lista.item(i).checkState() == Qt.Checked}
                for i in range(self.lista.count()) if self.lista.item(i).text().strip()]

    def _barra(self):
        pasos = self._pasos()
        hechos = sum(1 for p in pasos if p["hecho"])
        self.barra.setVisible(bool(pasos))
        self.barra.setMaximum(max(1, len(pasos)))
        self.barra.setValue(hechos)
        self.barra.setFormat(f"{hechos} de {len(pasos)} pasos")

    def _cambio(self, it):
        if self._llenando:
            return
        self.lista.blockSignals(True)
        self._tachar(it)
        self.lista.blockSignals(False)
        self._barra()
        pasos = self._pasos()
        if pasos and all(p["hecho"] for p in pasos) and self.rec.pendiente and it.checkState() == Qt.Checked:
            self._guardar(cerrar=False)
            if QMessageBox.question(self, "Pasos", "¡Completaste todos los pasos! ¿Marco la tarea como hecha?") \
                    == QMessageBox.Yes:
                self.n.completar(self.rec, True)
                self.accept()

    def _agregar(self):
        t = self.e_paso.text().strip()
        if t:
            self._llenando = True
            self._item(t)
            self._llenando = False
            self.e_paso.clear()
            self._barra()

    def _quitar(self):
        r = self.lista.currentRow()
        if r >= 0:
            self.lista.takeItem(r)
            self._barra()

    def _guardar(self, cerrar: bool = True):
        self.rec.pasos = self._pasos()
        self.rec.detalle = self.e_detalle.toPlainText().strip()
        self.rec.compromiso = self.e_comp.date().toString("yyyy-MM-dd") if self.k_comp.isChecked() else None
        self.n.guardar(self.rec)
        self.n._cambio()
        if cerrar:
            self.accept()

    def _alternar_hecho(self):
        self._guardar(cerrar=False)
        self.n.completar(self.rec, self.rec.pendiente)
        self.accept()
