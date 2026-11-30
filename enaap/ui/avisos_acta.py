"""Dialogos de «Enviar aviso al equipo» y «Acta de reunión»."""

from __future__ import annotations

import html
from datetime import datetime, timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from ..acta import Acta, TareaActa
from ..avisos import destinatarios_txt
from ..models import NOMBRE_PRIORIDAD, PRIORIDADES
from .estilo import QSS
from .iconos import icono


def _boton(texto, sec=True, ic=None):
    b = QPushButton(f" {texto}" if ic else texto)
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    if ic:
        b.setIcon(icono(ic, "#12704A" if sec else "#FFFFFF", 16))
    return b


# =============================================================================== avisos
class DialogoAviso(QDialog):
    """Escribir un aviso para el equipo (o algunas personas) y ver quien leyo los anteriores."""

    def __init__(self, nucleo, parent=None, para: list[str] | None = None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Enviar aviso al equipo")
        self.setStyleSheet(QSS)
        self.resize(560, 560)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Aviso para el equipo</b><br><span style='color:#4A7560'>"
                           "Aparece en el globo de Enaap de cada persona. Verás quién lo leyó.</span>"))
        self.e_texto = QPlainTextEdit(placeholderText="Ej.: Hoy a las 4 pm hay corte de sistema; guarden su avance.")
        self.e_texto.setMaximumHeight(110)
        v.addWidget(self.e_texto)
        self.r_todos = QRadioButton("Todo el equipo")
        self.r_algunos = QRadioButton("Solo algunas personas:")
        self.l_personas = QListWidget()
        self.l_personas.setMaximumHeight(130)
        for u in self.n.equipo:
            it = QListWidgetItem(f"{u.get('nombre') or u['usuario']}  ({u['usuario']})")
            it.setData(Qt.UserRole, u["usuario"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if para and u["usuario"] in para else Qt.Unchecked)
            self.l_personas.addItem(it)
        (self.r_algunos if para else self.r_todos).setChecked(True)
        self.l_personas.setEnabled(bool(para))
        self.r_algunos.toggled.connect(self.l_personas.setEnabled)
        v.addWidget(self.r_todos)
        v.addWidget(self.r_algunos)
        v.addWidget(self.l_personas)
        fila = QHBoxLayout()
        self.k_urgente = QCheckBox("Urgente (Enaap salta al frente)")
        self.c_dura = QComboBox()
        for t, d in (("Vigente hoy", 1), ("3 días", 3), ("1 semana", 7)):
            self.c_dura.addItem(t, d)
        fila.addWidget(self.k_urgente)
        fila.addStretch(1)
        fila.addWidget(self.c_dura)
        v.addLayout(fila)

        v.addWidget(QLabel("<b>Avisos que enviaste</b>"))
        self.l_enviados = QListWidget()
        v.addWidget(self.l_enviados, 1)
        self._llenar_enviados()
        self.n.avisos_cambio.connect(self._llenar_enviados)

        botones = QHBoxLayout()
        botones.addStretch(1)
        b_no = _boton("Cerrar")
        b_si = _boton("Enviar aviso", False, "enviado")
        b_no.clicked.connect(self.reject)
        b_si.clicked.connect(self._enviar)
        botones.addWidget(b_no)
        botones.addWidget(b_si)
        v.addLayout(botones)

    def _llenar_enviados(self):
        nombres = {u["usuario"]: u.get("nombre") or u["usuario"] for u in self.n.usuarios_red}
        total_equipo = len(self.n.equipo)
        self.l_enviados.clear()
        for a in self.n.avisos_enviados[:15]:
            leidos = a.get("leidos", [])
            total = total_equipo if "*" in a.get("para", []) else len(a.get("para", []))
            quienes = ", ".join(x.get("nombre", x.get("usuario", "")) for x in leidos[:4])
            it = QListWidgetItem(f"«{a['texto'][:70]}»\n{a['creado'][11:16]} · para {destinatarios_txt(a, nombres)}"
                                 f" · leyeron {len(leidos)} de {total or '?'}" + (f": {quienes}" if quienes else ""))
            self.l_enviados.addItem(it)
        if not self.n.avisos_enviados:
            self.l_enviados.addItem("Todavía no enviaste avisos.")

    def _enviar(self):
        texto = self.e_texto.toPlainText().strip()
        if not texto:
            self.e_texto.setFocus()
            return
        if self.r_todos.isChecked():
            para = ["*"]
        else:
            para = [self.l_personas.item(i).data(Qt.UserRole) for i in range(self.l_personas.count())
                    if self.l_personas.item(i).checkState() == Qt.Checked]
            if not para:
                QMessageBox.information(self, "Aviso", "Marca al menos una persona.")
                return
        self.n.enviar_aviso(texto, para, self.k_urgente.isChecked(), self.c_dura.currentData())
        self.e_texto.clear()
        QMessageBox.information(self, "Aviso", "Aviso enviado. Aparecerá en el Enaap de cada persona en menos de "
                                "un minuto.")


def responder_aviso(nucleo, aviso: dict, parent=None) -> None:
    from PySide6.QtWidgets import QInputDialog
    texto, ok = QInputDialog.getMultiLineText(parent, "Responder aviso",
                                              f"{aviso.get('de_nombre', '')} escribió:\n«{aviso['texto'][:200]}»\n\n"
                                              "Tu respuesta:")
    if ok and texto.strip():
        nucleo.responder_aviso(aviso, texto.strip())


# =============================================================================== acta
def _plazo(dias):
    if dias is None:
        return None
    base = datetime.now().replace(second=0, microsecond=0)
    if dias == 0:
        return base.replace(hour=17, minute=0) if base.hour < 17 else base + timedelta(hours=1)
    return (base + timedelta(days=dias)).replace(hour=9, minute=0)


def _selector_plazo():
    """Plazo con fecha y hora concretas (calendario al desplegar); propone mañana 9:00."""
    from PySide6.QtCore import QDateTime, QLocale
    from PySide6.QtWidgets import QDateTimeEdit
    e = QDateTimeEdit(calendarPopup=True)
    e.setLocale(QLocale(QLocale.Spanish, QLocale.Peru))
    e.setDisplayFormat("ddd dd/MM/yyyy  HH:mm")
    e.setMinimumDateTime(QDateTime.currentDateTime().addSecs(-60))
    e.setDateTime(QDateTime(_plazo(1)))
    e.setToolTip("Fecha y hora límite de la tarea (despliega el calendario para elegir el día)")
    return e


class DialogoActa(QDialog):
    def __init__(self, nucleo, reunion: dict | None = None, parent=None):
        super().__init__(parent)
        self.n = nucleo
        reunion = reunion or {}
        self.inicio = reunion.get("inicio") or datetime.now().replace(second=0, microsecond=0)
        self.setWindowTitle("Acta de reunión")
        self.setStyleSheet(QSS)
        self.resize(720, 640)
        v = QVBoxLayout(self)
        from .estilo import encabezado
        v.addWidget(QLabel(encabezado("Acta de reunión", "Acuerdos y tareas: las de otras personas quedan en su agenda")))
        f = QFormLayout()
        self.e_titulo = QLineEdit(reunion.get("titulo", ""), placeholderText="Reunión")
        self.e_asist = QLineEdit(placeholderText="Ej.: Juan, María, Luis")
        f.addRow("Reunión:", self.e_titulo)
        f.addRow("Fecha:", QLabel(f"{self.inicio:%d/%m/%Y %H:%M}" + (f" · {reunion['lugar']}" if reunion.get("lugar") else "")))
        f.addRow("Asistentes:", self.e_asist)
        v.addLayout(f)
        previa, tareas = nucleo.pendientes_acta_anterior(reunion.get("titulo", ""), self.inicio) \
            if reunion.get("titulo") else (None, [])
        if previa and tareas:
            marcas = {"hecha": "✔", "pendiente": "○", "?": "·"}
            filas = "".join(
                f"<br>{marcas[t['estado']]} {html.escape(t['titulo'])} <span style='color:#4A7560'>— "
                f"{html.escape(t.get('responsable_nombre', ''))}"
                + (" · <b style='color:#C0433C'>vencida</b>" if t.get("vencida") else "")
                + (" · sin datos" if t["estado"] == "?" else "") + "</span>" for t in tareas)
            hechas = sum(1 for t in tareas if t["estado"] == "hecha")
            caja = QLabel(f"<b>Tareas del acta anterior ({previa['inicio'][8:10]}/{previa['inicio'][5:7]}):</b> "
                          f"{hechas} de {len(tareas)} cumplidas{filas}", wordWrap=True)
            caja.setStyleSheet("background: #F4F8F5; border: 1px solid #DCE7DE; border-radius: 12px; padding: 10px 12px;")
            v.addWidget(caja)
        v.addWidget(QLabel("<b>Acuerdos</b> <span style='color:#4A7560'>(uno por línea)</span>"))
        self.e_acuerdos = QPlainTextEdit(placeholderText="Se aprueba el cronograma…\nSe enviará el informe el viernes…")
        self.e_acuerdos.setMinimumHeight(120)
        v.addWidget(self.e_acuerdos)
        v.addWidget(QLabel("<b>Tareas</b> <span style='color:#4A7560'>(se crean solas; las de otra persona "
                           "quedan asignadas en su agenda)</span>"))
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels(["Tarea", "Responsable", "Plazo", "Prioridad"])
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c, ancho in ((1, 180), (2, 220), (3, 120)):
            self.t.setColumnWidth(c, ancho)
        self.t.verticalHeader().hide()
        self.t.verticalHeader().setDefaultSectionSize(40)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        v.addWidget(self.t, 1)
        fila = QHBoxLayout()
        b_mas = _boton("Agregar tarea", True, "mas")
        b_menos = _boton("Quitar", True, "cerrar")
        b_mas.clicked.connect(self._agregar_fila)
        b_menos.clicked.connect(lambda: self.t.currentRow() >= 0 and self.t.removeRow(self.t.currentRow()))
        fila.addWidget(b_mas)
        fila.addWidget(b_menos)
        fila.addStretch(1)
        b_no = _boton("Cancelar")
        b_si = _boton("Guardar acta", False, "check")
        b_no.clicked.connect(self.reject)
        b_si.clicked.connect(self._guardar)
        fila.addWidget(b_no)
        fila.addWidget(b_si)
        v.addLayout(fila)
        self._agregar_fila()

    def _responsables(self) -> list[tuple[str, str]]:
        out = [("", f"Yo ({self.n.cfg.nombre_visible})")]
        if self.n.cfg.carpeta_red and self.n.cfg.permisos["ver_agenda_de"]:
            out += [(u["usuario"], u.get("nombre") or u["usuario"]) for u in self.n.equipo]
        return out

    def _agregar_fila(self):
        i = self.t.rowCount()
        self.t.insertRow(i)
        self.t.setItem(i, 0, QTableWidgetItem(""))
        c = QComboBox()
        for u, nombre in self._responsables():
            c.addItem(nombre, u)
        self.t.setCellWidget(i, 1, c)
        self.t.setCellWidget(i, 2, _selector_plazo())
        pr = QComboBox()
        for x in PRIORIDADES:
            pr.addItem(NOMBRE_PRIORIDAD[x], x)
        pr.setCurrentIndex(PRIORIDADES.index("media"))
        self.t.setCellWidget(i, 3, pr)
        self.t.setCurrentCell(i, 0)
        self.t.editItem(self.t.item(i, 0))

    def acta(self) -> Acta:
        tareas = []
        for i in range(self.t.rowCount()):
            it = self.t.item(i, 0)
            if not it or not it.text().strip():
                continue
            c = self.t.cellWidget(i, 1)
            tareas.append(TareaActa(it.text().strip(), c.currentData() or "",
                                    "" if not c.currentData() else c.currentText(),
                                    self.t.cellWidget(i, 2).dateTime().toPython().replace(second=0, microsecond=0),
                                    self.t.cellWidget(i, 3).currentData()))
        return Acta(self.e_titulo.text().strip() or "Reunión", self.inicio, self.e_asist.text().strip(),
                    self.e_acuerdos.toPlainText(), tareas)

    def _guardar(self):
        a = self.acta()
        if not a.acuerdos.strip() and not a.tareas:
            QMessageBox.information(self, "Acta", "Escribe al menos un acuerdo o una tarea.")
            return
        ruta = self.n.guardar_acta(a)
        caja = QMessageBox(self)
        caja.setWindowTitle("Acta guardada")
        caja.setTextFormat(Qt.RichText)
        caja.setText(f"<b>Acta guardada.</b> Se crearon {len(a.tareas)} tarea(s).<br><small>{html.escape(ruta)}</small>"
                     + ("<br><small>También quedó en la carpeta compartida.</small>" if self.n.cfg.carpeta_red else ""))
        b_copiar = caja.addButton("Copiar texto", QMessageBox.ActionRole)
        b_correo = caja.addButton("Enviar por correo", QMessageBox.ActionRole)
        caja.addButton("Listo", QMessageBox.AcceptRole)
        caja.exec()
        if caja.clickedButton() is b_copiar:
            QApplication.clipboard().setText(a.texto())
        elif caja.clickedButton() is b_correo:
            from urllib.parse import quote
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(f"mailto:?subject={quote('Acta: ' + a.titulo)}&body={quote(a.texto())}"))
        self.accept()
