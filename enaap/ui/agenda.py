"""Mi agenda: calendario personal con reuniones, sesiones, recordatorios y Google Calendar."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta

from PySide6.QtCore import QDate, QDateTime, QLocale, Qt, QTime, QUrl
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QFont, QTextCharFormat
from PySide6.QtWidgets import (QCalendarWidget, QCheckBox, QComboBox, QDateTimeEdit, QDialog,
                               QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QSplitter, QTimeEdit, QVBoxLayout, QWidget)

from ..models import NOMBRE_PRIORIDAD, PRIORIDADES, Recordatorio
from .estilo import COLOR_PRIORIDAD, COLORS, QSS

ROL = Qt.UserRole


def _boton(t, sec=True):
    b = QPushButton(t)
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    return b


def _a_date(q: QDate) -> date:
    return date(q.year(), q.month(), q.day())


class DialogoReunion(QDialog):
    """Nueva reunion / sesion con hora de inicio, fin y aviso previo."""

    def __init__(self, nucleo, dia: date, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Nueva reunión / sesión")
        self.setStyleSheet(QSS)
        self.setMinimumWidth(460)
        f = QFormLayout(self)
        self.e_titulo = QLineEdit(placeholderText="Ej.: Sesión de seguimiento con supervisores")
        ahora = datetime.now()
        hora = (ahora + timedelta(hours=1)).replace(minute=0) if dia == ahora.date() else ahora.replace(hour=9, minute=0)
        self.e_inicio = QDateTimeEdit(QDateTime(QDate(dia.year, dia.month, dia.day), QTime(hora.hour, 0)),
                                      calendarPopup=True)
        self.e_inicio.setLocale(QLocale(QLocale.Spanish, QLocale.Peru))
        self.e_inicio.setDisplayFormat("dddd dd/MM/yyyy  HH:mm")
        self.e_fin = QTimeEdit(QTime(min(23, hora.hour + 1), 0))
        self.e_fin.setDisplayFormat("HH:mm")
        self.c_aviso = QComboBox()
        for m in (0, 5, 10, 15, 30, 60, 120, 1440):
            self.c_aviso.addItem("al empezar" if m == 0 else (f"{m} min antes" if m < 60 else
                                 ("1 día antes" if m == 1440 else f"{m // 60} h antes")), m)
        self.c_aviso.setCurrentIndex(3)
        self.e_lugar = QLineEdit(placeholderText="Sala, enlace de Teams/Meet/Zoom…")
        self.e_detalle = QPlainTextEdit()
        self.e_detalle.setMaximumHeight(70)
        self.c_prio = QComboBox()
        for p in PRIORIDADES:
            self.c_prio.addItem(NOMBRE_PRIORIDAD[p], p)
        self.c_prio.setCurrentIndex(1)
        f.addRow("Título:", self.e_titulo)
        f.addRow("Empieza:", self.e_inicio)
        f.addRow("Termina:", self.e_fin)
        f.addRow("Avisarme:", self.c_aviso)
        f.addRow("Lugar:", self.e_lugar)
        f.addRow("Detalle:", self.e_detalle)
        f.addRow("Prioridad:", self.c_prio)
        nombres = {"local": "Este equipo", "red": "Carpeta compartida", "google": "Google Calendar"}
        self.k_dest = {}
        fila = QWidget()
        h = QHBoxLayout(fila)
        h.setContentsMargins(0, 0, 0, 0)
        for d in nucleo.cfg.permisos["destinos"]:
            k = QCheckBox(nombres[d])
            k.setChecked(d == "local" or (d == "google" and nucleo.google_modo == "api"
                                          and nucleo.google.conectado()))
            self.k_dest[d] = k
            h.addWidget(k)
        f.addRow("Guardar en:", fila)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Agendar")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.button(QDialogButtonBox.Cancel).setProperty("secundario", True)
        bb.accepted.connect(self._aceptar)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def _aceptar(self):
        if not self.e_titulo.text().strip():
            self.e_titulo.setFocus()
            return
        ini = self.e_inicio.dateTime().toPython()
        t = self.e_fin.time()
        fin = ini.replace(hour=t.hour(), minute=t.minute())
        if fin <= ini:
            fin = ini + timedelta(hours=1)
        destinos = [d for d, k in self.k_dest.items() if k.isChecked()] or ["local"]
        self.n.nueva_reunion(self.e_titulo.text().strip(), ini, fin, self.c_aviso.currentData(), destinos,
                             lugar=self.e_lugar.text().strip(), detalle=self.e_detalle.toPlainText().strip(),
                             prioridad=self.c_prio.currentData())
        self.accept()


class MiAgenda(QWidget):
    def __init__(self, nucleo):
        super().__init__()
        self.n = nucleo
        v = QVBoxLayout(self)
        barra = QHBoxLayout()
        self.b_hoy = _boton("Hoy")
        self.c_vista = QComboBox()
        self.c_vista.addItem("Vista: día", "dia")
        self.c_vista.addItem("Vista: semana", "semana")
        self.b_nueva = _boton("+ Nueva reunión / sesión", False)
        self.b_google = _boton("↻ Google")
        self.l_estado = QLabel(objectName="sub")
        for w in (self.b_hoy, self.c_vista, self.b_nueva, self.b_google):
            barra.addWidget(w)
        barra.addStretch(1)
        barra.addWidget(self.l_estado)
        v.addLayout(barra)

        sp = QSplitter()
        self.cal = QCalendarWidget()
        self.cal.setGridVisible(False)
        self.cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.cal.setLocale(QLocale(QLocale.Spanish, QLocale.Peru))
        self.cal.setFirstDayOfWeek(Qt.Monday)          # despues del idioma (que lo cambia a domingo)
        self.cal.setMinimumWidth(320)
        sp.addWidget(self.cal)
        der = QWidget()
        dv = QVBoxLayout(der)
        dv.setContentsMargins(0, 0, 0, 0)
        self.l_dia = QLabel(objectName="titulo")
        dv.addWidget(self.l_dia)
        self.lista = QListWidget()
        self.lista.setWordWrap(True)
        self.lista.itemDoubleClicked.connect(self._abrir)
        dv.addWidget(self.lista)
        fila = QHBoxLayout()
        self.b_hecho = _boton("✔ Hecho / reabrir")
        self.b_abrir = _boton("Ver detalle")
        self.b_gcal = _boton("📅 Agregar a Google")
        for b in (self.b_hecho, self.b_abrir, self.b_gcal):
            fila.addWidget(b)
        fila.addStretch(1)
        dv.addLayout(fila)
        sp.addWidget(der)
        sp.setSizes([340, 560])
        v.addWidget(sp)
        v.addWidget(QLabel("Las reuniones que llegan por correo (convocatorias) se agendan solas y te aviso antes "
                           "de que empiecen. Los días con actividad aparecen resaltados.", objectName="sub",
                           wordWrap=True))

        self.b_gcal.setVisible(nucleo.cfg.puede("google"))
        self.b_google.setVisible(nucleo.cfg.puede("google"))
        self.b_hoy.clicked.connect(lambda: self.cal.setSelectedDate(QDate.currentDate()))
        self.c_vista.currentIndexChanged.connect(lambda _: self.refrescar())
        self.cal.selectionChanged.connect(self.refrescar)
        self.cal.currentPageChanged.connect(lambda *_: self._marcar_dias())
        self.b_nueva.clicked.connect(self._nueva)
        self.b_google.clicked.connect(self.n.refrescar_agenda_google)
        self.b_hecho.clicked.connect(self._hecho)
        self.b_abrir.clicked.connect(lambda: self._abrir(self.lista.currentItem()))
        self.b_gcal.clicked.connect(self._a_google)
        nucleo.datos_cambio.connect(self.refrescar)
        nucleo.agenda_google_cambio.connect(self.refrescar)
        self._marcados: set[date] = set()
        self.refrescar()

    # ------------------------------------------------------------------ datos
    def _entradas(self) -> list[dict]:
        """Recordatorios con fecha + eventos de Google (sin duplicar los creados por Enaap)."""
        out = []
        ids = set()
        for r in self.n.recordatorios():
            ini = r.inicio_dt
            if not ini:
                continue
            ids.add(r.id)
            out.append({"tipo": "reunion" if r.es_reunion else "recordatorio", "inicio": ini,
                        "fin": r.fin_dt, "titulo": r.titulo, "lugar": r.lugar, "rec": r,
                        "prioridad": r.prioridad, "hecho": not r.pendiente,
                        "google": bool(r.enlaces.get("google"))})
        for ev in self.n.eventos_google:
            if ev.get("enaap_id") in ids:
                continue
            out.append({"tipo": "google", "inicio": ev["inicio"], "fin": ev["fin"], "titulo": ev["titulo"],
                        "lugar": ev.get("lugar", ""), "ev": ev, "prioridad": "media", "hecho": False,
                        "todo_el_dia": ev.get("todo_el_dia")})
        return out

    def _rango(self) -> tuple[date, date]:
        d = _a_date(self.cal.selectedDate())
        if self.c_vista.currentData() == "semana":
            ini = d - timedelta(days=d.weekday())
            return ini, ini + timedelta(days=6)
        return d, d

    # ------------------------------------------------------------------ vista
    def _marcar_dias(self):
        for d in self._marcados:
            self.cal.setDateTextFormat(QDate(d.year, d.month, d.day), QTextCharFormat())
        self._marcados = set()
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Bold)
        fmt.setForeground(QBrush(QColor(COLORS["accent"])))
        fmt.setBackground(QBrush(QColor(COLORS["card_selected"])))
        urg = QTextCharFormat(fmt)
        urg.setForeground(QBrush(QColor(COLORS["danger"])))
        por_dia: dict[date, bool] = {}
        for e in self._entradas():
            if e["hecho"]:
                continue
            d = e["inicio"].date()
            por_dia[d] = por_dia.get(d, False) or e["prioridad"] == "critica"
        for d, critico in por_dia.items():
            self.cal.setDateTextFormat(QDate(d.year, d.month, d.day), urg if critico else fmt)
            self._marcados.add(d)

    def refrescar(self):
        self._marcar_dias()
        ini, fin = self._rango()
        entradas = sorted([e for e in self._entradas() if ini <= e["inicio"].date() <= fin],
                          key=lambda e: (e["inicio"].date(), not e.get("todo_el_dia"), e["inicio"]))
        dias_es = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
        if ini == fin:
            hoy = " (hoy)" if ini == date.today() else ""
            self.l_dia.setText(f"{dias_es[ini.weekday()].capitalize()} {ini:%d/%m/%Y}{hoy}")
        else:
            self.l_dia.setText(f"Semana del {ini:%d/%m} al {fin:%d/%m/%Y}")
        self.lista.clear()
        dia_actual = None
        for e in entradas:
            d = e["inicio"].date()
            if ini != fin and d != dia_actual:
                dia_actual = d
                cab = QListWidgetItem(f"{dias_es[d.weekday()].capitalize()} {d:%d/%m}")
                cab.setFlags(Qt.NoItemFlags)
                f = QFont()
                f.setBold(True)
                cab.setFont(f)
                cab.setForeground(QColor(COLORS["accent"]))
                self.lista.addItem(cab)
            if e.get("todo_el_dia"):
                hora = "Todo el día"
            elif e["fin"] and e["tipo"] != "recordatorio":
                hora = f"{e['inicio']:%H:%M}–{e['fin']:%H:%M}"
            else:
                hora = f"{e['inicio']:%H:%M}"
            icono = {"reunion": "👥", "recordatorio": "⏰", "google": "🌐"}[e["tipo"]]
            extra = []
            if e["lugar"]:
                extra.append(f"📍 {e['lugar']}")
            if e["tipo"] == "google":
                extra.append("Google Calendar")
            elif e.get("google"):
                extra.append("también en Google")
            if e["tipo"] != "google":
                extra.append(NOMBRE_PRIORIDAD[e["prioridad"]])
            it = QListWidgetItem(f"{hora}   {icono}  {e['titulo']}" + (f"\n          {' · '.join(extra)}"
                                                                      if extra else ""))
            it.setData(ROL, e)
            col = "#8AA898" if e["hecho"] else (COLORS["text"] if e["tipo"] == "google"
                                                else COLOR_PRIORIDAD[e["prioridad"]])
            it.setForeground(QColor(col))
            if e["hecho"]:
                f = it.font()
                f.setStrikeOut(True)
                it.setFont(f)
            self.lista.addItem(it)
        if not entradas:
            vacio = QListWidgetItem("Nada agendado. Usa «+ Nueva reunión / sesión» para agregar algo.")
            vacio.setFlags(Qt.NoItemFlags)
            vacio.setForeground(QColor(COLORS["text_dim"]))
            self.lista.addItem(vacio)
        n_g = len(self.n.eventos_google)
        if self.n.google_modo == "api" and self.n.google.conectado():
            est = (f"⚠️ Google: {self.n.eventos_google_error[:60]}" if self.n.eventos_google_error
                   else f"Google Calendar: {n_g} evento(s) sincronizado(s)")
        elif self.n.cfg.puede("google"):
            est = "Google Calendar sin conectar (Configuración)"
        else:
            est = ""
        self.l_estado.setText(est)

    # ------------------------------------------------------------------ acciones
    def _sel(self) -> dict | None:
        it = self.lista.currentItem()
        return it.data(ROL) if it else None

    def _nueva(self):
        if DialogoReunion(self.n, _a_date(self.cal.selectedDate()), self).exec():
            self.refrescar()

    def _hecho(self):
        e = self._sel()
        if e and e.get("rec"):
            self.n.completar(e["rec"], e["rec"].pendiente)

    def _a_google(self):
        e = self._sel()
        if e and e.get("rec"):
            self.n.abrir_en_google([e["rec"]])

    def _abrir(self, it):
        e = it.data(ROL) if it else None
        if not e:
            return
        if e["tipo"] == "google":
            if e["ev"].get("enlace"):
                QDesktopServices.openUrl(QUrl(e["ev"]["enlace"]))
            return
        r: Recordatorio = e["rec"]
        cuando = f"{r.inicio_dt:%d/%m/%Y %H:%M}" + (f" – {r.fin_dt:%H:%M}" if r.fin_dt else "")
        aviso = f"{r.dt:%d/%m %H:%M}" if r.dt else "—"
        QMessageBox.information(self, r.titulo, html.unescape(
            f"{r.detalle}\n\nCuándo: {cuando}\nAviso: {aviso}\nLugar: {r.lugar or '—'}\n"
            f"Prioridad: {NOMBRE_PRIORIDAD[r.prioridad]}\nOrigen: {r.origen}"))
