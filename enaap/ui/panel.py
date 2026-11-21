"""Panel principal: checklist del dia, correos, resumen, recordatorios, equipo y ajustes."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta

from PySide6.QtCore import QDateTime, Qt
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateTimeEdit,
                               QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSplitter, QTableWidget,
                               QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from ..config import NOMBRE_PERFIL
from ..models import NOMBRE_PRIORIDAD, PRIORIDADES, Correo, Recordatorio, parse_iso
from .ajustes import FormAjustes
from .estilo import COLOR_PRIORIDAD, QSS

ROL_REC, ROL_CORREO = Qt.UserRole, Qt.UserRole + 1


ORDENES_CORREO = (("prioridad", "Ordenar: prioridad"), ("antiguos", "Ordenar: más antiguos primero"),
                  ("nuevos", "Ordenar: más nuevos primero"))


TOPE_CHECKLIST = 250        # el checklist muestra los 250 primeros; la pestaña Correos, todos


def _boton(t, sec=True):
    b = QPushButton(t)
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    return b


def _fila(*ws):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    for x in ws:
        if x == "stretch":
            h.addStretch(1)
        else:
            h.addWidget(x)
    return w


def _fecha_txt(r: Recordatorio) -> str:
    d = r.inicio_dt          # reuniones: la hora en que ocurren, no la del aviso
    if not d:
        return ""
    if d.date() == date.today():
        return d.strftime("hoy %H:%M")
    if d.date() == date.today() + timedelta(days=1):
        return d.strftime("mañana %H:%M")
    return d.strftime("%d/%m %H:%M")


def _enlaces_txt(r: Recordatorio) -> str:
    m = []
    if r.enlaces.get("local"):
        m.append("Local")
    if r.enlaces.get("red"):
        m.append("Red")
    if r.enlaces.get("google"):
        m.append("Google")
    return " · ".join(m) or "—"


class Panel(QWidget):
    def __init__(self, nucleo, icono: QIcon):
        super().__init__(None, Qt.Window)
        self.n = nucleo
        self.setObjectName("panel")
        self.setWindowTitle("Agente Enaap")
        self.setWindowIcon(icono)
        self.setStyleSheet(QSS)
        self.resize(900, 640)
        self._construyendo = False

        lay = QVBoxLayout(self)
        cab = QHBoxLayout()
        self.l_titulo = QLabel(objectName="titulo")
        self.l_sub = QLabel(objectName="sub")
        col = QVBoxLayout()
        col.addWidget(self.l_titulo)
        col.addWidget(self.l_sub)
        cab.addLayout(col)
        cab.addStretch(1)
        lay.addLayout(cab)

        self.tabs = QTabWidget()
        self.tabs.currentChanged.connect(lambda _: self._refrescar_pestana(self.tabs.currentWidget()))
        lay.addWidget(self.tabs)
        self._construir_tabs()

        n = self.n
        # Con el panel cerrado no se redibuja nada: se marca "pendiente" y se refresca al abrirlo.
        self._sucio = True
        n.datos_cambio.connect(self._pedir_refresco)
        n.correos_cambio.connect(self._pedir_refresco)
        from PySide6.QtCore import QTimer
        self._t_refresco = QTimer(self, singleShot=True, interval=250, timeout=self._refresco_diferido)
        n.animo_cambio.connect(lambda a: self.l_sub.setText(self._subtitulo(a.frase)))
        n.resumen_listo.connect(lambda _: self.refrescar_resumen())
        n.equipo_cambio.connect(self.refrescar_equipo)
        n.google_conectado.connect(self._google_resultado)

    # ================================================================== tabs
    def _construir_tabs(self):
        self.tabs.clear()
        cfg = self.n.cfg
        self.w_hoy = self._tab_hoy()
        self.tabs.addTab(self.w_hoy, "✔ Pendientes de hoy")
        from .agenda import MiAgenda
        self.agenda_personal = MiAgenda(self.n)
        self.tabs.addTab(self.agenda_personal, "📅 Mi agenda")
        from .avance import PanelAvance
        self.avance = PanelAvance(self.n)
        self.tabs.addTab(self.avance, "📊 Avance")
        if cfg.puede("correo"):
            self.w_correos = self._tab_correos()
            self.tabs.addTab(self.w_correos, "✉ Correos")
            self.tabs.addTab(self._tab_resumen(), "☀ Resumen del día")
        self.w_recs = self._tab_recordatorios()
        self.tabs.addTab(self.w_recs, "⏰ Recordatorios")
        if cfg.permisos["ver_agenda_de"]:
            self.tabs.addTab(self._tab_equipo(), "👥 Agenda del equipo")
        self.tabs.addTab(self._tab_ajustes(), "⚙ Configuración")
        self.l_titulo.setText(f"Hola, {cfg.nombre_visible}")
        self.l_sub.setText(self._subtitulo(""))
        self.refrescar()

    def _subtitulo(self, frase: str) -> str:
        cfg = self.n.cfg
        if not cfg.carpeta_red:
            red = "sin carpeta de red"
        else:
            red = {True: "red conectada", False: "red no disponible", None: "conectando a la red…"}[self.n.red_ok]
        return f"Perfil {NOMBRE_PERFIL[cfg.perfil]} · {cfg.usuario} · {red}" + (f" — {frase}" if frase else "")

    # ------------------------------------------------------------------ hoy
    def _tab_hoy(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.e_rapido = QLineEdit(placeholderText="Agregar pendiente rápido y presiona Enter…")
        self.c_rapido = QComboBox()
        for p in PRIORIDADES:
            self.c_rapido.addItem(NOMBRE_PRIORIDAD[p], p)
        self.c_rapido.setCurrentIndex(2)
        b = _boton("Agregar", False)
        self.e_rapido.returnPressed.connect(self._agregar_rapido)
        b.clicked.connect(self._agregar_rapido)
        v.addWidget(_fila(self.e_rapido, self.c_rapido, b))
        self.c_orden_hoy = self._combo_orden()
        if self.n.cfg.puede("correo"):
            v.addWidget(_fila(QLabel("Correos pendientes:", objectName="sub"), self.c_orden_hoy, "stretch"))
        self.l_racha = QLabel()
        self.l_racha.setStyleSheet("font-size:13px;")
        v.addWidget(self.l_racha)
        self.l_estado_hoy = QLabel(objectName="sub", wordWrap=True)
        v.addWidget(self.l_estado_hoy)
        self.lista_hoy = QListWidget()
        self.lista_hoy.itemChanged.connect(self._check_cambio)
        self.lista_hoy.itemDoubleClicked.connect(self._abrir_item_hoy)
        v.addWidget(self.lista_hoy)
        v.addWidget(QLabel("Marca la casilla para tachar lo que ya gestionaste. Doble clic abre el detalle.",
                           objectName="sub"))
        return w

    def _agregar_rapido(self):
        t = self.e_rapido.text().strip()
        if not t:
            return
        destinos = ["local"] + (["red"] if self.n.cfg.carpeta_red else [])
        self.n.crear(t, destinos, prioridad=self.c_rapido.currentData())
        self.e_rapido.clear()

    def _seccion(self, texto):
        it = QListWidgetItem(texto)
        it.setFlags(Qt.NoItemFlags)
        f = QFont()
        f.setBold(True)
        it.setFont(f)
        it.setForeground(QColor("#188A5C"))
        self.lista_hoy.addItem(it)

    def _item_check(self, texto, color, hecho, datos, rol):
        it = QListWidgetItem(texto)
        it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
        it.setCheckState(Qt.Checked if hecho else Qt.Unchecked)
        it.setData(rol, datos)
        self._estilo_tachado(it, hecho, color)
        self.lista_hoy.addItem(it)

    @staticmethod
    def _estilo_tachado(it, hecho, color):
        f = it.font()
        f.setStrikeOut(hecho)
        it.setFont(f)
        it.setForeground(QColor("#8AA898") if hecho else QColor(color))

    def _mostrar_racha(self):
        h = self.n.historial
        r, hoy, meta = h.racha(), h.logros(), h.meta
        estado = "✅ meta de hoy cumplida" if hoy >= meta else f"faltan {meta - hoy} para la meta de hoy"
        self.l_racha.setText(f"<b>🔥 Racha: {r} día{'s' if r != 1 else ''}</b> &nbsp;·&nbsp; Hoy "
                             f"<b>{hoy}/{meta}</b> &nbsp;·&nbsp; <span style='color:#5C8B71'>{estado}</span>")

    def refrescar_hoy(self):
        self._mostrar_racha()
        self._construyendo = True
        self.lista_hoy.clear()
        recs = self.n.recordatorios()
        hoy = date.today()
        pend = [r for r in recs if r.pendiente and (not r.dt or r.dt.date() <= hoy + timedelta(days=1))]
        futuros = [r for r in recs if r.pendiente and r not in pend]
        hechos = [r for r in recs if not r.pendiente and (parse_iso(r.hecho_en) or datetime.min).date() == hoy]
        correos = self.n.correos_pendientes()
        de_hoy = self.n.atendidos.de_hoy()          # solo los atendidos HOY
        atendidos_hoy = [c for c in self.n.correos if c.id in de_hoy]

        self._seccion(f"Recordatorios y tareas ({len(pend)})")
        for r in pend:
            extra = []
            if r.vencido:
                extra.append("⏰ vencido")
            if r.origen == "reasignacion" and r.creado_por != self.n.cfg.usuario:
                extra.append(f"asignado por {r.creado_por_nombre}")
            txt = f"[{NOMBRE_PRIORIDAD[r.prioridad]}]  {r.titulo}"
            if _fecha_txt(r):
                txt += f"   · {_fecha_txt(r)}"
            if extra:
                txt += "   · " + " · ".join(extra)
            self._item_check(txt, COLOR_PRIORIDAD[r.prioridad], False, r.id, ROL_REC)
        if self.n.cfg.puede("correo"):
            self._seccion(f"Correos pendientes ({len(correos)})")
            varias = self._varias_cuentas()          # una sola vez (antes: por cada correo)
            ordenados = self._ordenar(correos)
            for c in ordenados[:TOPE_CHECKLIST]:
                cuenta = f"   · {c.cuenta}" if c.cuenta and varias else ""
                self._item_check(f"[{NOMBRE_PRIORIDAD[c.prioridad]}]  ✉ {c.asunto}   · {c.motivo}{cuenta}",
                                 COLOR_PRIORIDAD[c.prioridad], False, c.id, ROL_CORREO)
            if len(ordenados) > TOPE_CHECKLIST:
                mas = QListWidgetItem(f"   … y {len(ordenados) - TOPE_CHECKLIST} correos pendientes más: "
                                      "están todos en la pestaña ✉ Correos (Mostrar: solo pendientes).")
                mas.setFlags(Qt.ItemIsEnabled)
                mas.setForeground(QColor("#5C8B71"))
                self.lista_hoy.addItem(mas)
        if futuros:
            self._seccion(f"Próximos días ({len(futuros)})")
            for r in futuros[:20]:
                self._item_check(f"[{NOMBRE_PRIORIDAD[r.prioridad]}]  {r.titulo}   · {_fecha_txt(r)}",
                                 COLOR_PRIORIDAD[r.prioridad], False, r.id, ROL_REC)
        if hechos or atendidos_hoy:
            self._seccion("Completado hoy")
            for r in hechos:
                self._item_check(r.titulo, "#888", True, r.id, ROL_REC)
            for c in atendidos_hoy[:15]:
                self._item_check(f"✉ {c.asunto}", "#888", True, c.id, ROL_CORREO)
        self._construyendo = False

    def _varias_cuentas(self) -> bool:
        return len({c.cuenta for c in self.n.correos if c.cuenta}) > 1

    # ------------------------------------------------------------------ orden de correos
    def _combo_orden(self) -> QComboBox:
        c = QComboBox()
        for k, t in ORDENES_CORREO:
            c.addItem(t, k)
        c.setCurrentIndex(max(0, c.findData(self.n.cfg.orden_correos)))
        c.currentIndexChanged.connect(lambda _=0, c=c: self._cambiar_orden(c.currentData()))
        return c

    def _ordenar(self, correos: list) -> list:
        orden = self.n.cfg.orden_correos
        if orden == "antiguos":
            return sorted(correos, key=lambda c: c.recibido)
        if orden == "nuevos":
            return sorted(correos, key=lambda c: c.recibido, reverse=True)
        return sorted(correos, key=lambda c: (-c.puntaje, c.recibido))

    def _cambiar_orden(self, orden: str):
        if orden == self.n.cfg.orden_correos:
            return
        self.n.cfg.orden_correos = orden
        self.n.cfg.guardar()
        for c in (getattr(self, "c_orden_hoy", None), getattr(self, "c_orden_correos", None)):
            if c is not None and c.currentData() != orden:
                c.blockSignals(True)
                c.setCurrentIndex(c.findData(orden))
                c.blockSignals(False)
        self.refrescar_hoy()
        self.refrescar_correos()

    def _correos_visibles(self) -> list:
        """Lo que muestra la tabla (y lo que se exporta): Mostrar + filtro + orden."""
        from ..priority import normalizar
        base = self.n.correos if self.n.cfg.ver_correos == "todos" else self.n.correos_pendientes()
        texto = normalizar(self.e_filtro.text().strip()) if hasattr(self, "e_filtro") else ""
        if texto:
            palabras = texto.split()
            base = [c for c in base
                    if all(p in normalizar(f"{c.asunto} {c.remitente}") for p in palabras)]
        return self._ordenar(base)

    def _diagnostico_correo(self):
        est = self.n.estadisticas_correo
        dias = self.n.cfg.dias_correos
        limite = datetime.now() - timedelta(days=dias) if dias else None
        if not est:
            QMessageBox.information(self, "Correo", "Aún no he leído el correo. Pulsa «↻ Revisar ahora».")
            return
        filas, avisos = [], []
        for e in est:
            desde = f"{e['desde']:%d/%m/%Y}" if e.get("desde") else "—"
            filas.append(f"<tr><td>{html.escape(e.get('cuenta') or '')}</td><td>{html.escape(e['carpeta'])}</td>"
                         f"<td align='right'>{e['correos']}</td><td>{desde}</td></tr>")
            if e["carpeta"] in ("Bandeja de entrada",) or " · " not in e["carpeta"]:
                if limite and e.get("desde") and e["desde"] > limite + timedelta(days=2):
                    avisos.append(e)
        txt = (f"<p>Leo todos los correos de los <b>últimos {dias} días</b>"
               + (" incluidas subcarpetas" if self.n.cfg.todas_carpetas_correo else " (solo Bandeja de entrada)")
               + ". Enviados, borradores, papelera, spam y archivados no se leen.</p>"
               "<table cellpadding='4'><tr><th align='left'>Cuenta</th><th align='left'>Carpeta</th>"
               "<th>Correos</th><th align='left'>Desde</th></tr>" + "".join(filas) + "</table>")
        if avisos and any(c.get("cliente") == "thunderbird" for c in self.n.cfg.cuentas_correo):
            txt += ("<p style='color:#C6821E'><b>Puede que Thunderbird no tenga descargados los correos más "
                    "antiguos</b> de " + ", ".join(html.escape(e.get("cuenta") or e["carpeta"]) for e in avisos) +
                    ". En Thunderbird: clic derecho en la cuenta → <b>Configuración</b> → <b>Sincronización y "
                    "almacenamiento</b> → marca <b>«Mantener los mensajes de esta cuenta en este equipo»</b> y "
                    "<b>«Sincronizar todos los mensajes localmente sin importar su antigüedad»</b>.</p>")
        txt += ("<p>Si el correo está en una carpeta que no aparece aquí, revisa en Configuración → Correo que la "
                "opción de subcarpetas esté marcada, o amplía los días.</p>")
        caja = QMessageBox(self)
        caja.setWindowTitle("¿Qué correos leí?")
        caja.setTextFormat(Qt.RichText)
        caja.setText(txt)
        caja.exec()

    def _exportar_excel(self):
        import os
        import sys
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog
        from ..exportar import exportar_correos
        cs = self._correos_visibles()
        if not cs:
            QMessageBox.information(self, "Exportar", "No hay correos que exportar con el filtro actual.")
            return
        docs = Path.home() / "Documents"
        nombre = f"Enaap_correos_{datetime.now():%Y%m%d_%H%M}.xlsx"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar correos a Excel",
                                              str((docs if docs.is_dir() else Path.home()) / nombre),
                                              "Libro de Excel (*.xlsx)")
        if not ruta:
            return
        partes = ["solo pendientes" if self.n.cfg.ver_correos != "todos" else "todos los correos",
                  dict(ORDENES_CORREO)[self.n.cfg.orden_correos].replace("Ordenar: ", "orden: ")]
        if self.e_filtro.text().strip():
            partes.insert(0, f"filtro «{self.e_filtro.text().strip()}»")
        try:
            final = exportar_correos(cs, ruta, self.n.atendidos.datos, " · ".join(partes))
        except PermissionError:
            QMessageBox.warning(self, "Exportar", "No pude guardar: ¿el archivo está abierto en Excel?")
            return
        except Exception as e:
            QMessageBox.warning(self, "Exportar", f"No pude exportar:\n{e}")
            return
        if QMessageBox.question(self, "Exportar", f"Exporté {len(cs)} correo(s) a:\n{final}\n\n¿Abrirlo ahora?") \
                == QMessageBox.Yes:
            if sys.platform == "win32":
                os.startfile(str(final))       # noqa: S606
            else:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(final)))

    def _cambiar_ver(self):
        self.n.cfg.ver_correos = self.c_ver.currentData()
        self.n.cfg.guardar()
        self.refrescar_correos()

    def _rec(self, rid) -> Recordatorio | None:
        return next((r for r in self.n.agenda.mis_recordatorios() if r.id == rid), None)

    def _correo(self, cid) -> Correo | None:
        return next((c for c in self.n.correos if c.id == cid), None)

    def _check_cambio(self, it: QListWidgetItem):
        if self._construyendo:
            return
        hecho = it.checkState() == Qt.Checked
        self._estilo_tachado(it, hecho, "#16301F")
        if it.data(ROL_REC):
            r = self._rec(it.data(ROL_REC))
            if r:
                self.n.completar(r, hecho)
        elif it.data(ROL_CORREO):
            c = self._correo(it.data(ROL_CORREO))
            if c:
                self.n.atender_correo(c, hecho)

    def _abrir_item_hoy(self, it):
        if it.data(ROL_CORREO):
            c = self._correo(it.data(ROL_CORREO))
            if c:
                self.n.abrir_correo(c)
        elif it.data(ROL_REC):
            r = self._rec(it.data(ROL_REC))
            if r:
                QMessageBox.information(self, r.titulo, self._detalle(r))

    @staticmethod
    def _detalle(r: Recordatorio) -> str:
        hist = "\n".join(f"  {h['fecha']}: {h['accion']} ({h.get('por', '')})" for h in r.historial[-6:])
        return (f"{r.detalle}\n\nFecha: {_fecha_txt(r) or 'sin hora'}\nPrioridad: "
                f"{NOMBRE_PRIORIDAD[r.prioridad]}\nEnlazado en: {_enlaces_txt(r)}\n"
                f"Creado por: {r.creado_por_nombre or r.creado_por}\n\nHistorial:\n{hist}")

    # ------------------------------------------------------------------ correos
    def _tab_correos(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.c_ver = QComboBox()
        self.c_ver.addItem("Mostrar: solo pendientes", "pendientes")
        self.c_ver.addItem("Mostrar: todos los correos", "todos")
        self.c_ver.setCurrentIndex(max(0, self.c_ver.findData(self.n.cfg.ver_correos)))
        self.c_ver.currentIndexChanged.connect(self._cambiar_ver)
        self.c_orden_correos = self._combo_orden()
        self.e_filtro = QLineEdit(placeholderText="🔎 Filtrar por asunto o remitente…")
        self.e_filtro.setClearButtonEnabled(True)
        from PySide6.QtCore import QTimer
        self._t_filtro = QTimer(self, singleShot=True, interval=220, timeout=self.refrescar_correos)
        self.e_filtro.textChanged.connect(lambda _: self._t_filtro.start())   # espera a que termines de escribir
        v.addWidget(_fila(self.e_filtro, self.c_ver, self.c_orden_correos))
        from PySide6.QtWidgets import QTableView
        from .modelo_correos import ModeloCorreos
        self.m_correos = ModeloCorreos(self)
        self.t_correos = QTableView()
        self.t_correos.setModel(self.m_correos)
        self.t_correos.setWordWrap(False)
        self.t_correos.verticalHeader().setDefaultSectionSize(26)
        self.t_correos.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.t_correos.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t_correos.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t_correos.verticalHeader().hide()
        self.t_correos.setAlternatingRowColors(True)
        self.t_correos.doubleClicked.connect(lambda *_: self._correo_sel() and
                                             self.n.abrir_correo(self._correo_sel()))
        v.addWidget(self.t_correos)
        b_act = _boton("↻ Revisar ahora")
        b_rec = _boton("⏰ Recordármelo en…", False)
        b_ok = _boton("✔ Marcar atendido")
        b_abrir = _boton("Abrir")
        b_excel = _boton("📊 Exportar a Excel")
        b_excel.setToolTip("Exporta exactamente lo que ves: con el filtro, el «Mostrar» y el orden actuales")
        b_excel.clicked.connect(self._exportar_excel)
        b_diag = _boton("🩺 ¿Falta un correo?")
        b_diag.setToolTip("Muestra qué carpetas leí y desde qué fecha")
        b_diag.clicked.connect(self._diagnostico_correo)
        b_act.clicked.connect(self.n.revisar_correo)
        b_rec.clicked.connect(self._recordar_correo)
        b_ok.clicked.connect(lambda: self._correo_sel() and self.n.atender_correo(self._correo_sel()))
        b_abrir.clicked.connect(lambda: self._correo_sel() and self.n.abrir_correo(self._correo_sel()))
        self.l_correo_est = QLabel(objectName="sub")
        v.addWidget(_fila(b_act, b_rec, b_ok, b_abrir, b_excel, b_diag, "stretch", self.l_correo_est))
        return w

    def _correo_sel(self) -> Correo | None:
        i = self.t_correos.currentIndex()
        return self.m_correos.correo(i.row()) if i.isValid() else None

    def _recordar_correo(self):
        c = self._correo_sel()
        if not c:
            return
        opciones = {"30 minutos": 30, "1 hora": 60, "2 horas": 120, "Mañana 9:00": -1}
        elec, ok = QInputDialog.getItem(self, "Recordatorio", f"¿Cuándo te recuerdo «{c.asunto}»?",
                                        list(opciones), 1, False)
        if ok:
            mins = opciones[elec]
            if mins < 0:
                manana = (datetime.now() + timedelta(days=1)).replace(hour=9, minute=0, second=0)
                mins = int((manana - datetime.now()).total_seconds() // 60)
            self.n.recordatorio_desde_correo(c, mins)

    def refrescar_correos(self):
        if not hasattr(self, "t_correos"):
            return
        cs = self._correos_visibles()
        sel = self._correo_sel()
        self.m_correos.poner(cs, set(self.n.atendidos.datos))     # tabla virtual: instantaneo
        if sel is not None:
            fila = next((i for i, c in enumerate(cs) if c.id == sel.id), -1)
            if fila >= 0:
                self.t_correos.selectRow(fila)
        self._mostrar_estado_correo()
        dias = self.n.cfg.dias_correos
        periodo = f"últimos {dias} días" if dias else "últimos correos"
        estado = getattr(self.n, "estado_correo", "")
        self.l_correo_est.setStyleSheet("color:#C0433C" if estado.startswith("No pude") else "")
        filtro = f"{len(cs)} coinciden con «{self.e_filtro.text().strip()}» · " if self.e_filtro.text().strip() else ""
        self.l_correo_est.setText((f"{estado} · " if estado else "") +
                                  f"{filtro}{len(self.n.correos)} correos ({periodo}) · "
                                  f"{len(self.n.correos_pendientes())} pendientes · "
                                  f"actualizado {datetime.now():%H:%M}")

    # ------------------------------------------------------------------ resumen
    def _tab_resumen(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.tb_resumen = QTextBrowser()
        v.addWidget(self.tb_resumen)
        b = _boton("↻ Generar resumen ahora")
        b.clicked.connect(self.n.revisar_correo)
        v.addWidget(_fila(b, "stretch"))
        self.refrescar_resumen()
        return w

    def refrescar_resumen(self):
        if not hasattr(self, "tb_resumen"):
            return
        r = self.n.ultimo_resumen
        if not r:
            self.tb_resumen.setHtml("<p style='color:#5C8B71'>Aún no leo tu correo. "
                                    "Se generará automáticamente con la primera revisión del día.</p>")
            return
        filas = []
        varias = len({it.get("cuenta") for it in r["items"] if it.get("cuenta")}) > 1
        for it in r["items"]:
            col = COLOR_PRIORIDAD[it["prioridad"]]
            peso = "700" if not it["leido"] else "400"
            filas.append(
                f"<tr><td style='color:{col};font-weight:700;padding:4px 8px'>{it['prioridad_txt']}</td>"
                f"<td style='padding:4px 8px;color:#5C8B71'>{it['hora']}</td>"
                f"<td style='padding:4px 8px'>{html.escape(it['de'])}"
                + (f"<br><span style='color:#8AA898;font-size:11px'>{html.escape(it.get('cuenta', ''))}</span>"
                   if varias else "") + "</td>"
                f"<td style='padding:4px 8px;font-weight:{peso}'>{'📅 ' if it['convocatoria'] else ''}"
                f"{html.escape(it['asunto'])}<br><span style='color:#8AA898;font-weight:400'>"
                f"{html.escape(it['extracto'])}</span></td></tr>")
        urg = "".join(f"<li>{html.escape(u)}</li>" for u in r["urgentes"])
        self.tb_resumen.setHtml(
            f"<h2 style='color:#188A5C'>Resumen de tus últimos {len(r['items'])} correos</h2>"
            f"<p style='font-size:14px'>{html.escape(r['frase'])}</p>"
            + (f"<p><b>Atiende primero:</b></p><ul>{urg}</ul>" if urg else "")
            + f"<table cellspacing='0'>{''.join(filas)}</table>")

    # ------------------------------------------------------------------ recordatorios
    def _tab_recordatorios(self):
        w = QWidget()
        v = QVBoxLayout(w)
        g = QGroupBox("Nuevo recordatorio")
        f = QFormLayout(g)
        self.e_titulo = QLineEdit(placeholderText="¿Qué te recuerdo?")
        self.e_detalle = QPlainTextEdit()
        self.e_detalle.setMaximumHeight(60)
        self.k_hora = QCheckBox("Con fecha y hora")
        self.k_hora.setChecked(True)
        self.e_fecha = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600), calendarPopup=True)
        self.e_fecha.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.k_hora.toggled.connect(self.e_fecha.setEnabled)
        self.c_prio = QComboBox()
        for p in PRIORIDADES:
            self.c_prio.addItem(NOMBRE_PRIORIDAD[p], p)
        self.c_prio.setCurrentIndex(2)
        f.addRow("Título:", self.e_titulo)
        f.addRow("Detalle:", self.e_detalle)
        f.addRow(self.k_hora, self.e_fecha)
        f.addRow("Prioridad:", self.c_prio)
        self.k_destinos = {}
        from .agenda import NOMBRES_DESTINO, destino_por_defecto
        cajas = []
        for d in self.n.destinos_disponibles():
            k = QCheckBox(NOMBRES_DESTINO[d])
            k.setChecked(destino_por_defecto(self.n, d))
            self.k_destinos[d] = k
            cajas.append(k)
        f.addRow("Guardar en:", _fila(*cajas, "stretch"))
        b = _boton("Crear y enlazar", False)
        b.clicked.connect(self._crear_rec)
        f.addRow("", b)
        v.addWidget(g)

        self.t_recs = QTableWidget(0, 6)
        self.t_recs.setHorizontalHeaderLabels(["Título", "Cuándo", "Prioridad", "Estado", "Enlazado en", "Origen"])
        self.t_recs.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t_recs.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t_recs.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t_recs.verticalHeader().hide()
        self.t_recs.doubleClicked.connect(lambda *_: self._rec_sel() and
                                          QMessageBox.information(self, "Detalle", self._detalle(self._rec_sel())))
        v.addWidget(self.t_recs)
        b1, b2, b3 = _boton("✔ Hecho / reabrir"), _boton("⏸ Posponer 10 min"), _boton("🗑 Eliminar")
        b4 = _boton("📅 Agregar a Google")
        b4.setVisible(self.n.cfg.puede("google"))
        b4.clicked.connect(lambda: self._rec_sel() and self.n.abrir_en_google([self._rec_sel()]))
        b1.clicked.connect(lambda: self._rec_sel() and self.n.completar(self._rec_sel(), self._rec_sel().pendiente))
        b2.clicked.connect(lambda: self._rec_sel() and self.n.posponer(self._rec_sel(), 10))
        b3.clicked.connect(self._eliminar_rec)
        v.addWidget(_fila(b1, b2, b3, b4, "stretch"))
        return w

    def _crear_rec(self):
        t = self.e_titulo.text().strip()
        if not t:
            self.e_titulo.setFocus()
            return
        destinos = [d for d, k in self.k_destinos.items() if k.isChecked()]
        fecha = self.e_fecha.dateTime().toPython().replace(second=0, microsecond=0).isoformat() \
            if self.k_hora.isChecked() else None
        if "google" in destinos and not fecha:
            QMessageBox.information(self, "Google Calendar", "Para Google Calendar el recordatorio necesita fecha y hora.")
            return
        self.n.crear(t, destinos, detalle=self.e_detalle.toPlainText().strip(), fecha=fecha,
                     prioridad=self.c_prio.currentData())
        self.e_titulo.clear()
        self.e_detalle.clear()

    def _rec_sel(self) -> Recordatorio | None:
        r = self.t_recs.currentRow()
        it = self.t_recs.item(r, 0) if r >= 0 else None
        return self._rec(it.data(ROL_REC)) if it else None

    def _eliminar_rec(self):
        r = self._rec_sel()
        if r and QMessageBox.question(self, "Eliminar", f"¿Eliminar «{r.titulo}» de todos los lugares enlazados?") \
                == QMessageBox.Yes:
            self.n.eliminar(r)

    def refrescar_recs(self):
        recs = self.n.recordatorios()
        self.t_recs.setRowCount(len(recs))
        for i, r in enumerate(recs):
            vals = [r.titulo, _fecha_txt(r) or "—", NOMBRE_PRIORIDAD[r.prioridad],
                    ("vencido" if r.vencido else r.estado), _enlaces_txt(r), r.origen]
            for j, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if j == 0:
                    it.setData(ROL_REC, r.id)
                    f = it.font()
                    f.setStrikeOut(not r.pendiente)
                    it.setFont(f)
                if j == 2:
                    it.setForeground(QColor(COLOR_PRIORIDAD[r.prioridad]))
                self.t_recs.setItem(i, j, it)

    # ------------------------------------------------------------------ equipo
    def _tab_equipo(self):
        w = QWidget()
        v = QVBoxLayout(w)
        sp = QSplitter()
        self.l_usuarios = QListWidget()
        self.l_usuarios.currentItemChanged.connect(lambda *_: self.refrescar_agenda_usuario())
        sp.addWidget(self.l_usuarios)
        der = QWidget()
        dv = QVBoxLayout(der)
        dv.setContentsMargins(0, 0, 0, 0)
        self.t_equipo = QTableWidget(0, 5)
        self.t_equipo.setHorizontalHeaderLabels(["Título", "Cuándo", "Prioridad", "Estado", "Creado por"])
        self.t_equipo.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t_equipo.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t_equipo.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t_equipo.verticalHeader().hide()
        dv.addWidget(self.t_equipo)
        b_re = _boton("↪ Reasignar a…", False)
        b_nuevo = _boton("+ Nueva tarea para este usuario")
        b_mio = _boton("↪ Reasignar uno mío a este usuario")
        b_act = _boton("↻")
        b_re.clicked.connect(self._reasignar)
        b_nuevo.clicked.connect(self._tarea_para)
        b_mio.clicked.connect(self._reasignar_mio)
        b_act.clicked.connect(self.n.refrescar_equipo)
        dv.addWidget(_fila(b_re, b_nuevo, b_mio, "stretch", b_act))
        sp.addWidget(der)
        sp.setSizes([240, 640])
        v.addWidget(sp)
        self.l_equipo_est = QLabel(objectName="sub")
        v.addWidget(self.l_equipo_est)
        return w

    def refrescar_equipo(self):
        if not hasattr(self, "l_usuarios"):
            return
        actual = self.l_usuarios.currentItem().data(Qt.UserRole)["usuario"] if self.l_usuarios.currentItem() else None
        self.l_usuarios.blockSignals(True)
        self.l_usuarios.clear()
        usuarios = self.n.equipo          # copia en memoria: aqui nunca se lee la red
        for u in usuarios:
            pend = sum(1 for r in self.n.agendas_equipo.get(u["usuario"], []) if r.pendiente)
            ult = (parse_iso(u.get("ultima_conexion")) or datetime.min)
            en_linea = "🟢" if datetime.now() - ult < timedelta(minutes=5) else "⚪"
            it = QListWidgetItem(f"{en_linea} {u.get('nombre')}  ({u['usuario']})\n"
                                 f"    {NOMBRE_PERFIL.get(u.get('perfil'), '')} · {pend} pendientes")
            it.setData(Qt.UserRole, u)
            self.l_usuarios.addItem(it)
            if u["usuario"] == actual:
                self.l_usuarios.setCurrentItem(it)
        self.l_usuarios.blockSignals(False)
        if self.l_usuarios.currentItem() is None and self.l_usuarios.count():
            self.l_usuarios.setCurrentRow(0)
        self.refrescar_agenda_usuario()
        if self.n.red_ok is False:
            self.l_equipo_est.setText(f"⚠️ La carpeta {self.n.cfg.carpeta_red} no responde; "
                                      "reintento automático cada minuto.")
        elif self.n.equipo_actualizado is None:
            self.l_equipo_est.setText("Cargando agenda del equipo…")
        elif not usuarios:
            self.l_equipo_est.setText("No hay usuarios visibles: pide al equipo que inicie el Agente Enaap "
                                      "al menos una vez con la misma carpeta de red.")
        else:
            self.l_equipo_est.setText(f"{len(usuarios)} usuario(s) · actualizado "
                                      f"{self.n.equipo_actualizado:%H:%M:%S}")
        self.l_sub.setText(self._subtitulo(""))

    def _usuario_sel(self) -> dict | None:
        it = self.l_usuarios.currentItem()
        return it.data(Qt.UserRole) if it else None

    def refrescar_agenda_usuario(self):
        u = self._usuario_sel()
        recs = self.n.agendas_equipo.get(u["usuario"], []) if u else []
        recs = [r for r in recs if r.estado != "reasignado"]
        from ..priority import ordenar_recordatorios
        recs = ordenar_recordatorios(recs)
        self._recs_equipo = recs
        self.t_equipo.setRowCount(len(recs))
        for i, r in enumerate(recs):
            for j, val in enumerate([r.titulo, _fecha_txt(r) or "—", NOMBRE_PRIORIDAD[r.prioridad],
                                     "vencido" if r.vencido else r.estado, r.creado_por_nombre]):
                it = QTableWidgetItem(val)
                if j == 2:
                    it.setForeground(QColor(COLOR_PRIORIDAD[r.prioridad]))
                self.t_equipo.setItem(i, j, it)

    def _elegir_destino(self, excluir: str = "") -> dict | None:
        opciones = [u for u in self.n.usuarios_red if u["usuario"] != excluir and
                    (u.get("perfil") in self.n.cfg.permisos["ver_agenda_de"] or u["usuario"] == self.n.cfg.usuario)]
        if not opciones:
            QMessageBox.information(self, "Reasignar", "No hay otros usuarios disponibles.")
            return None
        etiquetas = [f"{u['nombre']} ({u['usuario']}) — {NOMBRE_PERFIL.get(u.get('perfil'), '')}" for u in opciones]
        elec, ok = QInputDialog.getItem(self, "Reasignar", "¿A quién se lo asigno?", etiquetas, 0, False)
        return opciones[etiquetas.index(elec)] if ok else None

    def _reasignar(self):
        fila = self.t_equipo.currentRow()
        u = self._usuario_sel()
        if fila < 0 or not u:
            return
        rec = self._recs_equipo[fila]
        dest = self._elegir_destino(excluir=u["usuario"])
        if dest:
            self.n.reasignar(rec, dest["usuario"], dest["nombre"])
            self.l_equipo_est.setText(f"Reasignando «{rec.titulo}» a {dest['nombre']}…")

    def _reasignar_mio(self):
        u = self._usuario_sel()
        mios = [r for r in self.n.recordatorios() if r.pendiente]
        if not u or not mios:
            return
        etiquetas = [r.titulo for r in mios]
        elec, ok = QInputDialog.getItem(self, "Reasignar", f"¿Qué tarea tuya pasas a {u['nombre']}?",
                                        etiquetas, 0, False)
        if ok:
            self.n.reasignar(mios[etiquetas.index(elec)], u["usuario"], u["nombre"])
            self.l_equipo_est.setText(f"Reasignando a {u['nombre']}…")

    def _tarea_para(self):
        u = self._usuario_sel()
        if not u:
            return
        t, ok = QInputDialog.getText(self, "Nueva tarea", f"Tarea para {u['nombre']}:")
        if ok and t.strip():
            prio, ok2 = QInputDialog.getItem(self, "Prioridad", "Prioridad:",
                                             [NOMBRE_PRIORIDAD[p] for p in PRIORIDADES], 1, False)
            p = PRIORIDADES[[NOMBRE_PRIORIDAD[x] for x in PRIORIDADES].index(prio)] if ok2 else "media"
            self.n.asignar_nuevo(u["usuario"], u["nombre"], t.strip(), prioridad=p)
            self.l_equipo_est.setText(f"Asignando tarea a {u['nombre']}…")

    # ------------------------------------------------------------------ ajustes
    def _tab_ajustes(self):
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        self.form = FormAjustes(self.n.cfg)
        self.form.guardado.connect(self._ajustes_guardados)
        self.form.conectar_google.connect(self._conectar_google)
        sc.setWidget(self.form)
        return sc

    def _ajustes_guardados(self, cfg):
        self.n.aplicar_config(cfg)
        self.ajustes_cambiados(cfg)
        QMessageBox.information(self, "Agente Enaap", "Configuración guardada.")
        self._construir_tabs()
        self.tabs.setCurrentIndex(self.tabs.count() - 1)

    def ajustes_cambiados(self, cfg):     # lo reemplaza la app
        pass

    def _conectar_google(self):
        cfg = self.form.leer()
        cfg.guardar()
        self.n.aplicar_config(cfg)
        if self.n.google_modo != "api":
            QMessageBox.information(self, "Google", "No hay credencial: Enaap usará el modo navegador "
                                    "(abre el evento en Google Calendar y solo pulsas Guardar).")
            return
        if self.n.conectar_google():
            self.form.b_google.setText("Esperando el permiso en el navegador… (pulsa para reabrir)")

    def _google_resultado(self, ok: bool, error: str):
        # El aviso al usuario lo muestra la app (ventana de espera); aqui solo el boton.
        if hasattr(self, "form"):
            self.form.b_google.setText("✅ Conectado · reconectar" if ok else "Conectar con Google")

    # ------------------------------------------------------------------ refresco
    def _mostrar_estado_correo(self):
        est = getattr(self.n, "estado_correo", "")
        color = "#C0433C" if est.startswith("No pude") else "#5C8B71"
        txt = f"<span style='color:{color}'>✉ {html.escape(est)}</span>" if est else ""
        if hasattr(self, "l_estado_hoy"):
            self.l_estado_hoy.setText(txt)
            self.l_estado_hoy.setVisible(bool(est))

    def _pedir_refresco(self):
        self._sucio = True
        if self.isVisible():
            self._t_refresco.start()        # agrupa varias señales seguidas en un solo redibujo

    def _refresco_diferido(self):
        if self.isVisible():
            self.refrescar()

    def showEvent(self, e):
        super().showEvent(e)
        if self._sucio:
            self._t_refresco.start(0)

    def refrescar(self):
        """Refresca solo la pestaña visible; las demás quedan marcadas y se refrescan al
        entrar en ellas (con miles de correos, redibujar todo trababa la interfaz)."""
        self._sucio = False
        if hasattr(self, "l_correo_est") or hasattr(self, "l_estado_hoy"):
            self._mostrar_estado_correo()
        actual = self.tabs.currentWidget() if hasattr(self, "tabs") else None
        self._pestanas_sucias = {"hoy", "recs", "correos"}
        self._refrescar_pestana(actual)

    def _refrescar_pestana(self, w):
        sucias = getattr(self, "_pestanas_sucias", set())
        if w is getattr(self, "w_hoy", None) and "hoy" in sucias:
            sucias.discard("hoy")
            self.refrescar_hoy()
        elif w is getattr(self, "w_recs", None) and "recs" in sucias:
            sucias.discard("recs")
            self.refrescar_recs()
        elif w is getattr(self, "w_correos", None) and "correos" in sucias:
            sucias.discard("correos")
            self.refrescar_correos()
