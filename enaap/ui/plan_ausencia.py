"""Dialogos de «Plan del día» y «Me ausento» (traspaso de pendientes)."""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QDate, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QFormLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QStyledItemDelegate,
                               QVBoxLayout)

from .. import ausencia as AU
from .estilo import COLORS, QSS
from .iconos import icono, pixmap

TIPO = {"reunion": ("reunion", "#3E7CB1", "#E6EEF7"), "tarea": ("hoy", "#188A5C", "#E3F1E8"),
        "correos": ("correo", "#C6821E", "#FDF1E4"), "foco": ("foco", "#7A4FC9", "#EFE8FB"),
        "almuerzo": ("resumen", "#8AA898", "#EDF3EE")}
PRIO_COLOR = {"critica": "#C0433C", "alta": "#C6821E", "media": "#188A5C", "baja": "#8AA898"}


def _boton(texto, sec=True, ic=None):
    b = QPushButton(f" {texto}" if ic else texto)
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    if ic:
        b.setIcon(icono(ic, "#12704A" if sec else "#FFFFFF", 16))
    return b


class _Linea(QStyledItemDelegate):
    """Cada bloque: hora a la izquierda, linea de tiempo con punto e icono, titulo y detalle."""

    def sizeHint(self, opt, idx):
        b = idx.data(Qt.UserRole)
        return QSize(opt.rect.width(), 34 if b is None else 58)

    def paint(self, p: QPainter, opt, idx):
        b = idx.data(Qt.UserRole)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(opt.rect)
        if b is None:                                    # cabecera de grupo
            f = QFont("Archivo")
            f.setPixelSize(12)
            f.setWeight(QFont.Bold)
            p.setFont(f)
            p.setPen(QColor(COLORS["text_dim"]))
            p.drawText(r.adjusted(14, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, idx.data(Qt.DisplayRole))
            p.restore()
            return
        ic, color, fondo = TIPO.get(b.tipo, TIPO["tarea"])
        f = QFont("Archivo")
        f.setPixelSize(13)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(COLORS["text"]))
        p.drawText(QRectF(r.left() + 10, r.top() + 8, 54, 20), Qt.AlignLeft, f"{b.inicio:%H:%M}")
        f.setPixelSize(11)
        f.setWeight(QFont.Normal)
        p.setFont(f)
        p.setPen(QColor(COLORS["text_muted"]))
        p.drawText(QRectF(r.left() + 10, r.top() + 28, 54, 18), Qt.AlignLeft, f"{b.minutos} min")
        x = r.left() + 80
        p.setPen(QColor("#DCE7DE"))
        p.drawLine(int(x), int(r.top()), int(x), int(r.bottom()))
        caja = QRectF(x - 14, r.top() + 12, 28, 28)
        camino = QPainterPath()
        camino.addRoundedRect(caja, 9, 9)
        p.fillPath(camino, QColor(fondo))
        p.drawPixmap(int(caja.left() + 6), int(caja.top() + 6), pixmap(ic, color, 16, 2.1))
        izq, der = x + 26, r.right() - 12
        f.setPixelSize(14)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(COLORS["text"] if b.tipo != "almuerzo" else COLORS["text_muted"]))
        p.drawText(QRectF(izq, r.top() + 9, der - izq, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(b.titulo, Qt.ElideRight, int(der - izq)))
        detalle = b.detalle
        if b.tipo == "tarea" and b.prioridad in ("critica", "alta"):
            detalle = ("prioridad " + {"critica": "crítica", "alta": "alta"}[b.prioridad]) + (f" · {detalle}" if detalle else "")
        if detalle:
            f.setPixelSize(12)
            f.setWeight(QFont.Normal)
            p.setFont(f)
            p.setPen(QColor(PRIO_COLOR.get(b.prioridad, COLORS["text_dim"]) if "vencida" in detalle or b.prioridad == "critica"
                            else COLORS["text_dim"]))
            p.drawText(QRectF(izq, r.top() + 30, der - izq, 18), Qt.AlignLeft | Qt.AlignVCenter, detalle)
        p.restore()


class DialogoPlan(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Plan del día")
        self.setStyleSheet(QSS)
        self.resize(560, 640)
        v = QVBoxLayout(self)
        self.l_cab = QLabel()
        v.addWidget(self.l_cab)
        self.lista = QListWidget()
        self.lista.setItemDelegate(_Linea(self.lista))
        self.lista.setStyleSheet("QListWidget::item, QListWidget::item:selected, QListWidget::item:hover "
                                 "{ background: transparent; }")
        v.addWidget(self.lista, 1)
        self.l_manana = QLabel(wordWrap=True, objectName="sub")
        v.addWidget(self.l_manana)
        fila = QHBoxLayout()
        self.b_avisos = _boton("Ponerme avisos", True, "recordatorio")
        self.b_avisos.setToolTip("A las tareas sin hora les pongo aviso a la hora del plan")
        self.b_foco = _boton("Empezar concentración", False, "foco")
        b_rehacer = _boton("Rehacer", True, "refrescar")
        b_cerrar = _boton("Cerrar")
        self.b_avisos.clicked.connect(self._avisos)
        self.b_foco.clicked.connect(self._foco)
        b_rehacer.clicked.connect(self.armar)
        b_cerrar.clicked.connect(self.accept)
        for b in (self.b_avisos, self.b_foco, b_rehacer):
            fila.addWidget(b)
        fila.addStretch(1)
        fila.addWidget(b_cerrar)
        v.addLayout(fila)
        self.armar()

    def armar(self):
        self.plan = self.n.plan_del_dia()
        self.lista.clear()
        ocupado = sum(b.minutos for b in self.plan.bloques if b.tipo in ("tarea", "correos", "foco"))
        tareas = sum(len(b.ids) for b in self.plan.bloques if b.tipo in ("tarea", "foco"))
        self.l_cab.setText(f"<b style='font-size:24px;font-weight:800;color:#16301F'>Tu plan para hoy</b><br><span style='color:#4A7560'>"
                           f"{self.plan.inicio:%H:%M} – {self.plan.fin:%H:%M} · {tareas} tarea(s) · "
                           f"{ocupado // 60} h {ocupado % 60} min de trabajo planificado · "
                           f"{self.plan.libre_min // 60} h {self.plan.libre_min % 60} min libres</span>")
        if not self.plan.bloques:
            it = QListWidgetItem("No queda jornada hoy o no tienes pendientes. ¡Bien!")
            self.lista.addItem(it)
        manana_hdr = False
        for b in self.plan.bloques:
            if b.inicio.hour >= 13 and not manana_hdr:
                cab = QListWidgetItem("Tarde")
                cab.setFlags(Qt.NoItemFlags)
                self.lista.addItem(cab)
                manana_hdr = True
            it = QListWidgetItem()
            it.setData(Qt.UserRole, b)
            self.lista.addItem(it)
        if self.plan.para_manana:
            self.l_manana.setText("No cabe hoy (queda para mañana): " + ", ".join(self.plan.para_manana[:6])
                                  + (f" y {len(self.plan.para_manana) - 6} más" if len(self.plan.para_manana) > 6 else ""))
        else:
            self.l_manana.setText("")
        self._primer_foco = next((b for b in self.plan.bloques if b.tipo == "foco"), None)
        self.b_foco.setVisible(self._primer_foco is not None and not self.n.foco)

    def _avisos(self):
        n = self.n.aplicar_plan(self.plan)
        QMessageBox.information(self, "Plan del día", f"Listo: puse aviso a {n} tarea(s) que no tenían hora."
                                if n else "Todas las tareas del plan ya tenían hora.")

    def _foco(self):
        if self._primer_foco:
            self.n.iniciar_foco(self._primer_foco.minutos)
            self.accept()


class DialogoAusencia(QDialog):
    """«Me ausento»: fechas, motivo y a quién pasar los pendientes."""

    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        cfg = nucleo.cfg
        self.setWindowTitle("Me ausento")
        self.setStyleSheet(QSS)
        self.resize(500, 420)
        v = QVBoxLayout(self)
        activa = cfg.ausencia_estado in ("programada", "activa")
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Traspaso por ausencia</b><br><span style='color:#4A7560'>"
                           "El primer día paso tus pendientes al equipo; al volver te devuelvo lo que siga "
                           "pendiente.</span>", wordWrap=True))
        if activa:
            estado = QLabel(f"<b>Ahora:</b> {AU.resumen(cfg)} — "
                            + ("pendientes ya traspasados." if cfg.ausencia_estado == "activa" else "programada."))
            estado.setStyleSheet("background: #FBF0DA; color: #7A5010; border-radius: 10px; padding: 8px 12px;")
            v.addWidget(estado)
        f = QFormLayout()
        hoy = date.today()
        desde = AU.a_fecha(cfg.ausencia_desde) if activa else hoy
        hasta = AU.a_fecha(cfg.ausencia_hasta) if activa else hoy + timedelta(days=7)
        self.e_desde = QDateEdit(QDate(desde.year, desde.month, desde.day), calendarPopup=True)
        self.e_hasta = QDateEdit(QDate(hasta.year, hasta.month, hasta.day), calendarPopup=True)
        for e in (self.e_desde, self.e_hasta):
            e.setDisplayFormat("dd/MM/yyyy")
        self.c_motivo = QComboBox(editable=True)
        self.c_motivo.addItems(["Vacaciones", "Licencia", "Descanso médico", "Comisión de servicio", "Capacitación"])
        if cfg.ausencia_motivo:
            self.c_motivo.setCurrentText(cfg.ausencia_motivo)
        self.c_a = QComboBox()
        self.c_a.addItem("Repartir entre el equipo (a quien tenga menos carga)", "auto")
        personas = [u for u in (nucleo.usuarios_red or nucleo.equipo) if u.get("usuario") != cfg.usuario]
        for u in personas:
            self.c_a.addItem(f"Todo a {u.get('nombre') or u['usuario']}", u["usuario"])
        self.c_a.setCurrentIndex(max(0, self.c_a.findData(cfg.ausencia_a)))
        self.k_devolver = QCheckBox("Al volver, devolverme lo que siga pendiente")
        self.k_devolver.setChecked(cfg.ausencia_devolver)
        f.addRow("Desde:", self.e_desde)
        f.addRow("Hasta (inclusive):", self.e_hasta)
        f.addRow("Motivo:", self.c_motivo)
        f.addRow("Mis pendientes:", self.c_a)
        f.addRow("", self.k_devolver)
        v.addLayout(f)
        cuantos = len(AU.que_traspasar(nucleo.agenda.mis_recordatorios(), hasta))
        self.l_info = QLabel(f"Se pasarían {cuantos} pendiente(s): los que vencen durante la ausencia, los vencidos "
                             "y los sin fecha. Las reuniones y los que se repiten se quedan contigo.",
                             wordWrap=True, objectName="sub")
        v.addWidget(self.l_info)
        if not cfg.carpeta_red:
            aviso = QLabel("Necesitas la carpeta compartida configurada para traspasar pendientes.")
            aviso.setStyleSheet("color: #C0433C;")
            v.addWidget(aviso)
        v.addStretch(1)
        fila = QHBoxLayout()
        if activa:
            b_volvi = _boton("Ya volví" if cfg.ausencia_estado == "activa" else "Cancelar ausencia", True, "refrescar")
            b_volvi.clicked.connect(self._volvi)
            fila.addWidget(b_volvi)
        fila.addStretch(1)
        b_no = _boton("Cerrar")
        b_si = _boton("Guardar ausencia", False, "check")
        b_si.setEnabled(bool(cfg.carpeta_red))
        b_no.clicked.connect(self.reject)
        b_si.clicked.connect(self._guardar)
        fila.addWidget(b_no)
        fila.addWidget(b_si)
        v.addLayout(fila)

    def _guardar(self):
        desde, hasta = self.e_desde.date().toPython(), self.e_hasta.date().toPython()
        if hasta < desde:
            QMessageBox.information(self, "Ausencia", "La fecha final no puede ser antes que la inicial.")
            return
        self.n.programar_ausencia(desde, hasta, self.c_motivo.currentText().strip(), self.c_a.currentData(),
                                  self.k_devolver.isChecked())
        cuando = "hoy mismo" if desde <= date.today() else f"el {desde:%d/%m}"
        QMessageBox.information(self, "Ausencia", f"Listo. Paso tus pendientes {cuando} y te los devuelvo al volver "
                                f"({hasta + timedelta(days=1):%d/%m})." if self.k_devolver.isChecked() else
                                f"Listo. Paso tus pendientes {cuando}.")
        self.accept()

    def _volvi(self):
        self.n.cancelar_ausencia()
        self.accept()
