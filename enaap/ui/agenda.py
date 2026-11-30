"""Mi agenda: calendario personal con reuniones, sesiones, recordatorios y Google Calendar."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta

from PySide6.QtCore import QDate, QDateTime, QLocale, Qt, QTime, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QFont, QTextCharFormat
from PySide6.QtWidgets import (QCalendarWidget, QCheckBox, QComboBox, QDateTimeEdit, QDialog,
                               QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QSplitter, QTimeEdit, QVBoxLayout, QWidget)

from ..models import NOMBRE_PRIORIDAD, PRIORIDADES, Recordatorio
from .estilo import COLOR_PRIORIDAD, COLORS, QSS

ROL = Qt.UserRole
NOMBRES_DESTINO = {"local": "Este equipo", "red": "Carpeta compartida", "google": "Google Calendar",
                   "outlook": "Outlook", "thunderbird": "Thunderbird"}

ICONO_FUENTE = {"reunion": "👥", "recordatorio": "⏰", "google": "🌐", "outlook": "📘", "thunderbird": "🐦"}
NOMBRE_FUENTE = {"google": "Google Calendar", "outlook": "Outlook", "thunderbird": "Thunderbird"}


def destino_por_defecto(n, d: str) -> bool:
    """Lo creado nuevo se sincroniza con todo lo que este conectado y sea automatico."""
    if d in ("local", "outlook"):
        return True
    if d == "red":
        return bool(n.cfg.carpeta_red)
    if d == "google":
        return n.google_modo == "api" and n.google.conectado()
    return False        # Thunderbird pide confirmar cada importacion: se marca a mano


def _boton(t, sec=True):
    b = QPushButton(t)
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    return b


def _boton_ic(texto, ic, sec=True):
    from .iconos import icono
    b = _boton(f" {texto}", sec)
    b.setIcon(icono(ic, "#12704A" if sec else "#FFFFFF", 16))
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
        from .estilo import encabezado
        f.addRow(QLabel(encabezado("Nueva reunión o sesión", "Se agenda y se sincroniza con los destinos que marques")))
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
        self.k_dest = {}
        fila = QWidget()
        h = QHBoxLayout(fila)
        h.setContentsMargins(0, 0, 0, 0)
        for d in nucleo.destinos_disponibles():
            k = QCheckBox(NOMBRES_DESTINO[d])
            k.setChecked(destino_por_defecto(nucleo, d))
            if d == "thunderbird":
                k.setToolTip("Thunderbird te pedirá confirmar la importación con un clic")
            self.k_dest[d] = k
            h.addWidget(k)
        h.addStretch(1)
        f.addRow("Sincronizar con:", fila)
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


class DialogoPreparar(QDialog):
    """Correos relacionados con una reunion, para llegar preparado."""

    def __init__(self, nucleo, titulo: str, uid: str, cuando: str, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem
        self.n = nucleo
        self.setWindowTitle(f"Preparar: {titulo}")
        self.setStyleSheet(QSS)
        self.resize(640, 420)
        v = QVBoxLayout(self)
        correos, self.claves = nucleo.preparar(titulo, uid)
        cab = QLabel(f"<b style='font-size:24px;font-weight:800;color:#16301F'>{html.escape(titulo)}</b><br>"
                     f"<span style='color:#4A7560'>{html.escape(cuando)} · palabras clave: "
                     f"{html.escape(', '.join(self.claves) or '—')}</span>")
        v.addWidget(cab)
        self.lista = QListWidget()
        self._correos = correos
        for c in correos:
            it = QListWidgetItem(f"{c.asunto}\n{c.remitente} · {c.recibido:%d/%m %H:%M}")
            it.setData(Qt.UserRole, c.id)
            self.lista.addItem(it)
        if not correos:
            self.lista.addItem("No encontré correos relacionados en los últimos días.")
        self.lista.itemDoubleClicked.connect(self._abrir)
        v.addWidget(self.lista, 1)
        fila = QHBoxLayout()
        self.b_ver = _boton("Ver en Correos")
        self.b_ver.setEnabled(bool(self.claves))
        b_cerrar = _boton("Cerrar", False)
        b_cerrar.clicked.connect(self.reject)
        fila.addWidget(QLabel("Doble clic abre el correo.", objectName="sub"))
        fila.addStretch(1)
        fila.addWidget(self.b_ver)
        fila.addWidget(b_cerrar)
        v.addLayout(fila)

    def _abrir(self, it):
        cid = it.data(Qt.UserRole)
        c = next((x for x in self._correos if x.id == cid), None)
        if c:
            self.n.abrir_correo(c)


class MiAgenda(QWidget):
    pedir_correos = Signal(str)        # filtro para la seccion Correos (desde «Preparar»)

    def _pdf(self):
        from .mi_tiempo import exportar_agenda_pdf
        exportar_agenda_pdf(self.n, self)

    def __init__(self, nucleo):
        super().__init__()
        self.n = nucleo
        v = QVBoxLayout(self)
        barra = QHBoxLayout()
        self.b_hoy = _boton("Hoy")
        self.c_vista = QComboBox()
        self.c_vista.addItem("Vista: día", "dia")
        self.c_vista.addItem("Vista: semana", "semana")
        self.c_vista.addItem("Vista: línea de tiempo", "linea")
        self.b_nueva = _boton_ic("Nueva reunión", "mas", False)
        self.b_nueva.setToolTip("Nueva reunión o sesión")
        self.b_google = _boton_ic("Actualizar", "refrescar")
        self.b_google.setToolTip("Volver a leer Google, Outlook y Thunderbird")
        self.b_pdf = _boton_ic("PDF semana", "resumen")
        self.b_pdf.setToolTip("Una página con tus reuniones, compromisos y tareas de la semana, para imprimir o enviar")
        self.b_pdf.clicked.connect(self._pdf)
        self.l_estado = QLabel(objectName="sub")
        for w in (self.b_hoy, self.c_vista, self.b_nueva, self.b_google, self.b_pdf):
            barra.addWidget(w)
        barra.addStretch(1)
        v.addLayout(barra)
        self.l_estado.setWordWrap(True)
        filtros = QHBoxLayout()
        filtros.addWidget(QLabel("Mostrar:", objectName="sub"))
        self._filtros_estado = filtros
        self.k_fuentes = {}
        for k, t in (("enaap", "⏰ Enaap"), ("google", "🌐 Google"), ("outlook", "📘 Outlook"),
                     ("thunderbird", "🐦 Thunderbird")):
            c = QCheckBox(t)
            c.setChecked(True)
            c.toggled.connect(lambda _=False: self.refrescar())
            self.k_fuentes[k] = c
            filtros.addWidget(c)
        filtros.addStretch(1)
        filtros.addWidget(self.l_estado, 1)            # el estado de los calendarios, a la derecha de los filtros
        v.addLayout(filtros)

        sp = QSplitter()
        self.cal = QCalendarWidget()
        self.cal.setGridVisible(False)
        self.cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.cal.setLocale(QLocale(QLocale.Spanish, QLocale.Peru))
        self.cal.setFirstDayOfWeek(Qt.Monday)          # despues del idioma (que lo cambia a domingo)
        self.cal.setMinimumWidth(320)
        self.cal.setFixedHeight(310)
        col_cal = QWidget()
        cv = QVBoxLayout(col_cal)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.addWidget(self.cal)
        cv.addStretch(1)            # el calendario no se estira; la lista de la derecha si
        sp.addWidget(col_cal)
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
        self.b_hecho = _boton_ic("Hecho", "check")
        self.b_hecho.setToolTip("Marcar hecho o reabrir")
        self.b_abrir = _boton("Detalle")
        self.b_gcal = _boton_ic("Google", "agenda")
        self.b_gcal.setToolTip("Agregar a Google Calendar")
        self.b_tb = _boton_ic("Thunderbird", "correo")
        self.b_tb.setVisible(bool(nucleo.perfiles_thunderbird()))
        self.b_tb.setToolTip("Lo agrega al calendario «Agente Enaap» de Thunderbird (sin importar archivos). "
                             "La primera vez, vuelve a abrir Thunderbird para verlo.")
        self.b_tb.clicked.connect(self._a_thunderbird)
        self.b_prep = _boton_ic("Preparar", "correo")
        self.b_prep.setToolTip("Correos relacionados con esta reunión")
        self.b_prep.clicked.connect(self._preparar)
        self.b_prep.setVisible(nucleo.cfg.puede("correo"))
        self.b_acta = _boton_ic("Acta", "resumen")
        self.b_acta.setToolTip("Anotar acuerdos y tareas de esta reunión")
        self.b_acta.clicked.connect(self._acta)
        for b in (self.b_hecho, self.b_abrir, self.b_prep, self.b_acta, self.b_gcal, self.b_tb):
            fila.addWidget(b)
        fila.addStretch(1)
        dv.addLayout(fila)
        sp.addWidget(der)
        sp.setSizes([340, 560])
        from PySide6.QtWidgets import QStackedWidget
        from .linea_tiempo import VistaLinea
        self.pila_vistas = QStackedWidget()
        self.pila_vistas.addWidget(sp)
        self.vista_linea = VistaLinea(nucleo, None, "mio")
        self.pila_vistas.addWidget(self.vista_linea)
        v.addWidget(self.pila_vistas, 1)   # el calendario y la lista ocupan el alto disponible
        v.addWidget(QLabel("Las reuniones que llegan por correo (convocatorias) se agendan solas y te aviso antes "
                           "de que empiecen. Los días con actividad aparecen resaltados.", objectName="sub",
                           wordWrap=True))

        self.b_gcal.setVisible(nucleo.cfg.puede("google"))

        self.b_hoy.clicked.connect(lambda: self.cal.setSelectedDate(QDate.currentDate()))
        self.c_vista.currentIndexChanged.connect(lambda _: self._cambiar_vista())
        self.cal.selectionChanged.connect(self.refrescar)
        self.cal.currentPageChanged.connect(lambda *_: self._marcar_dias())
        self.b_nueva.clicked.connect(self._nueva)
        self.b_google.clicked.connect(self.n.refrescar_agendas_externas)
        self.b_hecho.clicked.connect(self._hecho)
        self.b_abrir.clicked.connect(lambda: self._abrir(self.lista.currentItem()))
        self.b_gcal.clicked.connect(self._a_google)
        nucleo.datos_cambio.connect(self._pedir)
        nucleo.agenda_google_cambio.connect(self._pedir)
        self._sucio = False
        self._marcados: set[date] = set()
        self.refrescar()

    def _cambiar_vista(self):
        linea = self.c_vista.currentData() == "linea"
        self.pila_vistas.setCurrentIndex(1 if linea else 0)
        if linea:
            from .modernos import entrar
            self.vista_linea.refrescar()
            entrar(self.vista_linea, 8, 200)
        else:
            self.refrescar()

    def _pedir(self):
        if self.isVisible():
            self.refrescar()
        else:
            self._sucio = True

    def showEvent(self, e):
        super().showEvent(e)
        if self._sucio:
            self._sucio = False
            self.refrescar()

    # ------------------------------------------------------------------ datos
    def _entradas(self) -> list[dict]:
        """Enaap (local/red) + Google + Outlook + Thunderbird, sin duplicados."""
        out = []
        ver = {k: c.isChecked() for k, c in self.k_fuentes.items()}
        if ver.get("enaap", True):
            for r in self.n.recordatorios():
                ini = r.inicio_dt
                if not ini:
                    continue
                en = [NOMBRE_FUENTE[k] for k in ("google", "outlook", "thunderbird") if r.enlaces.get(k)]
                if r.enlaces.get("red"):
                    en.insert(0, "Carpeta compartida")
                ext = r.externo or {}
                if ext and not ver.get(ext.get("fuente", ""), True):
                    continue
                out.append({"tipo": "reunion" if r.es_reunion else "recordatorio", "inicio": ini,
                            "fin": r.fin_dt, "titulo": r.titulo, "lugar": r.lugar, "rec": r,
                            "prioridad": r.prioridad, "hecho": not r.pendiente, "sincronizado": en,
                            "fuente_ext": ext.get("fuente", ""),
                            "calendario": ext.get("calendario") or NOMBRE_FUENTE.get(ext.get("fuente", ""), "")})
        for ev in self.n.eventos_externos():
            fuente = ev.get("fuente") or "google"
            if not ver.get(fuente, True):
                continue
            out.append({"tipo": fuente, "inicio": ev["inicio"], "fin": ev["fin"], "titulo": ev["titulo"],
                        "lugar": ev.get("lugar", ""), "ev": ev, "prioridad": "media", "hecho": False,
                        "todo_el_dia": ev.get("todo_el_dia"),
                        "calendario": ev.get("calendario") or NOMBRE_FUENTE.get(fuente, "")})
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
            icono = ICONO_FUENTE.get(e.get("fuente_ext") or e["tipo"], ICONO_FUENTE[e["tipo"]])
            externo = e["tipo"] in NOMBRE_FUENTE or bool(e.get("fuente_ext"))
            extra = []
            if e["lugar"]:
                extra.append(f"📍 {e['lugar']}")
            if externo:
                extra.append(e.get("calendario") or NOMBRE_FUENTE.get(e["tipo"], ""))
                if e.get("hecho") and e.get("fuente_ext"):
                    extra.append("✔ atendida")
            else:
                extra.append(NOMBRE_PRIORIDAD[e["prioridad"]])
                if e.get("sincronizado"):
                    extra.append("🔗 " + ", ".join(e["sincronizado"]))
            it = QListWidgetItem(f"{hora}   {icono}  {e['titulo']}" + (f"\n          {' · '.join(extra)}"
                                                                      if extra else ""))
            it.setData(ROL, e)
            col = "#8AA898" if e["hecho"] else (COLORS["text"] if externo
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
        partes = []
        if self.n.google_modo == "api" and self.n.google.conectado():
            partes.append(f"⚠️ Google: {self.n.eventos_google_error[:40]}" if self.n.eventos_google_error
                          else f"Google {len(self.n.eventos_google)}")
        elif self.n.cfg.puede("google"):
            partes.append("Google sin conectar")
        if self.n.outlook_cal is not None:
            partes.append(f"Outlook {len(self.n.eventos_outlook)}")
        if self.n.cfg.agenda_thunderbird and self.n.perfiles_thunderbird():
            partes.append(f"⚠️ Thunderbird: {self.n.eventos_thunderbird_error[:40]}"
                          if self.n.eventos_thunderbird_error else f"Thunderbird {len(self.n.eventos_thunderbird)}")
        self.l_estado.setText(("Eventos leídos: " + " · ".join(partes)) if partes else "")

    # ------------------------------------------------------------------ acciones
    def _sel(self) -> dict | None:
        it = self.lista.currentItem()
        return it.data(ROL) if it else None

    def _nueva(self):
        if DialogoReunion(self.n, _a_date(self.cal.selectedDate()), self).exec():
            self.refrescar()

    def _preparar(self):
        e = self._sel()
        if not e:
            QMessageBox.information(self, "Preparar", "Elige una reunión de la lista.")
            return
        uid = (e.get("ev") or {}).get("uid", "") or (e["rec"].ical_uid if e.get("rec") else "")
        cuando = f"{e['inicio']:%d/%m %H:%M}" + (f" · {e['lugar']}" if e.get("lugar") else "")
        d = DialogoPreparar(self.n, e["titulo"], uid or "", cuando, self)
        d.b_ver.clicked.connect(lambda: (d.accept(), self.pedir_correos.emit(" ".join(d.claves[:2]))))
        d.exec()

    def _acta(self):
        from .avisos_acta import DialogoActa
        e = self._sel()
        reunion = {"titulo": e["titulo"], "inicio": e["inicio"], "lugar": e.get("lugar", "")} if e else None
        DialogoActa(self.n, reunion, self).exec()

    def _hecho(self):
        e = self._sel()
        if e and e.get("rec"):
            self.n.completar(e["rec"], e["rec"].pendiente)
        elif e and e.get("ev"):                          # evento de Outlook / Google / Thunderbird
            self.n.atender_externo(e["ev"])
            self.l_estado.setText(f"«{e['titulo'][:40]}» quedó atendido: no te lo vuelvo a recordar")

    def _a_thunderbird(self):
        e = self._sel()
        if e and e.get("rec"):
            try:
                self.n.enviar_a_thunderbird(e["rec"])
                self.l_estado.setText(f"«{e['rec'].titulo[:40]}» está en el calendario «Agente Enaap» de Thunderbird")
            except Exception as ex:
                QMessageBox.warning(self, "Thunderbird", str(ex))

    def _a_google(self):
        e = self._sel()
        if e and e.get("rec"):
            self.n.abrir_en_google([e["rec"]])

    def _abrir(self, it):
        e = it.data(ROL) if it else None
        if not e:
            return
        if e["tipo"] in NOMBRE_FUENTE:
            ev = e["ev"]
            if ev.get("enlace"):
                QDesktopServices.openUrl(QUrl(ev["enlace"]))
            else:
                QMessageBox.information(self, ev["titulo"], f"{ev['inicio']:%d/%m/%Y %H:%M}"
                                        + (f" – {ev['fin']:%H:%M}" if ev.get("fin") else "")
                                        + f"\nCalendario: {e.get('calendario')}\nLugar: {ev.get('lugar') or '—'}"
                                        + (f"\n\n{ev.get('detalle', '')[:500]}" if ev.get("detalle") else ""))
            return
        r: Recordatorio = e["rec"]
        cuando = f"{r.inicio_dt:%d/%m/%Y %H:%M}" + (f" – {r.fin_dt:%H:%M}" if r.fin_dt else "")
        aviso = f"{r.dt:%d/%m %H:%M}" if r.dt else "—"
        QMessageBox.information(self, r.titulo, html.unescape(
            f"{r.detalle}\n\nCuándo: {cuando}\nAviso: {aviso}\nLugar: {r.lugar or '—'}\n"
            f"Prioridad: {NOMBRE_PRIORIDAD[r.prioridad]}\nOrigen: {r.origen}"))
