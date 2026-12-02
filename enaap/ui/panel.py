"""Panel principal: checklist del dia, correos, resumen, recordatorios, equipo y ajustes."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta

from PySide6.QtCore import QDate, QDateTime, QPoint, Qt, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateTimeEdit, QFrame, QMenu,
                               QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QPushButton, QSplitter, QTableWidget,
                               QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from ..config import NOMBRE_PERFIL
from ..models import NOMBRE_PRIORIDAD, PRIORIDADES, Correo, Recordatorio, parse_iso
from .ajustes import FormAjustes
from .estilo import COLOR_PRIORIDAD, QSS
from .iconos import icono as icono_svg
from .iconos import pixmap
from .lista_hoy import ListaHoy
from .modernos import Anillo, Aviso, BarraSuperior, Confeti, Mosaico, RachaSemana, entrar, flotar_texto

ROL_REC, ROL_CORREO = Qt.UserRole, Qt.UserRole + 1


ORDENES_CORREO = (("prioridad", "Ordenar: prioridad"), ("compromiso", "Ordenar: fecha de compromiso"),
                  ("antiguos", "Ordenar: más antiguos primero"), ("nuevos", "Ordenar: más nuevos primero"))


TOPE_CHECKLIST = 250        # el checklist muestra los 250 primeros; la pestaña Correos, todos


def _boton(t, sec=True):
    b = QPushButton(t)
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    return b


def _boton_ic(texto, ic, sec=True, tip=""):
    b = _boton(f" {texto}", sec)
    b.setIcon(icono_svg(ic, "#12704A" if sec else "#FFFFFF", 16))
    if tip:
        b.setToolTip(tip)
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


def _hace(d: datetime) -> str:
    if not d:
        return ""
    s = (datetime.now() - d).total_seconds()
    if s < 3600:
        return f"hace {max(1, int(s // 60))} min"
    if s < 86400:
        return f"hace {int(s // 3600)} h"
    return f"hace {int(s // 86400)} d"


def _asset(nombre: str) -> str:
    from ..app import ruta_asset
    return ruta_asset(nombre)


def _enlaces_txt(r: Recordatorio) -> str:
    m = []
    if r.enlaces.get("local"):
        m.append("Local")
    if r.enlaces.get("red"):
        m.append("Red")
    if r.enlaces.get("google"):
        m.append("Google")
    return " · ".join(m) or "—"


# Seccion: (texto de la pestaña, icono, titulo de la barra superior)
SECCIONES = {
    "hoy": ("✔ Pendientes de hoy", "hoy", "Hoy"),
    "agenda": ("📅 Mi agenda", "agenda", "Mi agenda"),
    "avance": ("📊 Avance", "avance", "Avance"),
    "correos": ("✉ Correos", "correo", "Correos"),
    "resumen": ("☀ Resumen del día", "resumen", "Resumen del día"),
    "recs": ("⏰ Recordatorios", "recordatorio", "Recordatorios"),
    "tablero": ("📋 Tablero del equipo", "tablero", "Tablero del equipo"),
    "equipo": ("👥 Agenda del equipo", "equipo", "Agenda del equipo"),
    "ajustes": ("⚙ Configuración", "ajustes", "Configuración"),
}


NAV_CORTO = {"agenda": "Agenda", "resumen": "Resumen", "tablero": "Tablero", "equipo": "Equipo"}
SUBTITULOS = {
    "agenda": "Tus reuniones y tareas con hora, de todas tus agendas",
    "avance": "Tu racha, tu meta y cómo va la semana",
    "correos": "Tu bandeja priorizada y agrupada por conversación",
    "resumen": "Lo último que llegó a tu correo",
    "recs": "Todos tus recordatorios, con fecha, prioridad y destinos",
    "tablero": "La carga y el estado de cada persona del equipo",
    "equipo": "Las tareas de tu equipo, con su bitácora",
    "ajustes": "Tus preferencias, ordenadas por tema",
}


def _fecha_larga() -> str:
    d = date.today()
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
             "octubre", "noviembre", "diciembre"]
    return f"{dias[d.weekday()]} {d.day} de {meses[d.month - 1]}"


def _saludo_hora() -> str:
    h = datetime.now().hour
    return "Buenos días" if h < 12 else ("Buenas tardes" if h < 19 else "Buenas noches")


class Panel(QWidget):
    pedir_paleta = Signal()            # Ctrl+K o el buscador de la barra superior
    pedir_reporte = Signal()           # «Reporte semanal» (lo genera la app)
    pedir_plan = Signal()              # «Plan del día»
    pedir_historial = Signal()         # «Historial de atendidos»
    pedir_plantillas = Signal()        # editar plantillas de respuesta
    pedir_retos = Signal()
    pedir_plantillas_tareas = Signal()
    pedir_ausencia = Signal()          # «Me ausento»

    def __init__(self, nucleo, icono: QIcon):
        super().__init__(None, Qt.Window)
        self.n = nucleo
        self.setObjectName("panel")
        self.setWindowTitle("Agente Enaap")
        self.setWindowIcon(icono)
        self.setStyleSheet(QSS)
        from .modernos import poner_animaciones
        poner_animaciones(getattr(nucleo.cfg, "animaciones", "siempre"))
        from PySide6.QtGui import QGuiApplication
        pant = QGuiApplication.primaryScreen()
        disp = pant.availableGeometry() if pant else None
        self.resize(min(1280, disp.width() - 40) if disp else 1280, min(780, disp.height() - 60) if disp else 780)
        self.setMinimumSize(900, 600)
        self._construyendo = False

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        # --- barra superior: marca a la izquierda, menu en pildora al centro, acciones a la derecha
        cab = QWidget()
        hc = QHBoxLayout(cab)
        hc.setContentsMargins(0, 0, 0, 0)
        hc.setSpacing(10)
        logo = QLabel()
        from PySide6.QtGui import QPixmap
        px = QPixmap(_asset("enaap_128.png"))
        if not px.isNull():
            logo.setPixmap(px.scaled(34, 34, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        marca = QLabel("<b style='font-size:15px'>Enaap</b><br>"
                       "<span style='color:#6B8A78;font-size:11px'>tu asistente del día</span>")
        hc.addWidget(logo)
        hc.addWidget(marca)

        acciones = QWidget()
        ha = QHBoxLayout(acciones)
        ha.setContentsMargins(0, 0, 0, 0)
        ha.setSpacing(6)
        self.b_buscar = QPushButton("  Buscar")
        self.b_buscar.setIcon(icono_svg("buscar", "#6B8A78", 16))
        self.b_buscar.setCursor(Qt.PointingHandCursor)
        self.b_buscar.setToolTip("Buscar o crear (Ctrl+K)")
        self.b_buscar.setStyleSheet("QPushButton { background: #FFFFFF; color: #6B8A78; border: 1px solid #E3ECE6;"
                                    " border-radius: 19px; padding: 0 14px; height: 38px; font-weight: 500; }"
                                    " QPushButton:hover { border-color: #188A5C; color: #0D5A3C; }")
        self.b_buscar.setFixedHeight(38)
        self.b_buscar.clicked.connect(self.pedir_paleta.emit)
        ha.addWidget(self.b_buscar)
        self.b_ajustes = QPushButton()
        self.b_ajustes.setIcon(icono_svg("ajustes", "#3D5F4C", 17))
        self.b_ajustes.setToolTip("Configuración")
        self.b_ajustes.setCursor(Qt.PointingHandCursor)
        self.b_ajustes.setFixedSize(38, 38)
        self.b_ajustes.setStyleSheet("QPushButton { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 19px;"
                                     " padding: 0; } QPushButton:hover { border-color: #188A5C; background: #F4F8F5; }"
                                     " QPushButton[activo=\"true\"] { background: #0D5A3C; border-color: #0D5A3C; }")
        self.b_ajustes.clicked.connect(lambda: (self._sonar_ui("tic"), self.ir_a("ajustes")))
        ha.addWidget(self.b_ajustes)
        self.b_usuario = QPushButton()
        self.b_usuario.setFixedSize(38, 38)
        self.b_usuario.setCursor(Qt.PointingHandCursor)
        self.b_usuario.clicked.connect(lambda: self.ir_a("ajustes"))
        ha.addWidget(self.b_usuario)
        self.b_nuevo = QPushButton("  Nuevo")
        self.b_nuevo.setIcon(icono_svg("mas", "#FFFFFF", 16))
        self.b_nuevo.setCursor(Qt.PointingHandCursor)
        self.b_nuevo.setFixedHeight(38)
        self.b_nuevo.setStyleSheet("QPushButton { background: #0D5A3C; border-radius: 19px; padding: 0 16px; }"
                                   " QPushButton:hover { background: #188A5C; } QPushButton::menu-indicator { width: 0; }")
        menu_nuevo = QMenu(self.b_nuevo)
        menu_nuevo.addAction(icono_svg("tablero"), "Caso (cancelación, NC, OCC, visita…)", lambda: self.nuevo_caso())
        menu_nuevo.addAction(icono_svg("ajustes"), "Editar tipos de caso…", self._tipos_caso)
        menu_nuevo.addSeparator()
        menu_nuevo.addAction(icono_svg("recordatorio"), "Recordatorio", lambda: self.ir_a("recs"))
        menu_nuevo.addAction(icono_svg("reunion"), "Reunión o sesión", self._nueva_reunion)
        menu_nuevo.addAction(icono_svg("hoy"), "Pendiente rápido", self._foco_rapido)
        menu_nuevo.addSeparator()
        menu_nuevo.addAction(icono_svg("agenda"), "Plan del día", self.pedir_plan.emit)
        menu_nuevo.addAction(icono_svg("tablero"), "Desde una plantilla de tareas…", self.pedir_plantillas_tareas.emit)
        menu_nuevo.addAction(icono_svg("salir"), "Me ausento (vacaciones, licencia…)", self.pedir_ausencia.emit)
        menu_nuevo.addAction(icono_svg("foco"), "Bloque de concentración",
                             lambda: self.n.terminar_foco(False) if self.n.foco else self.n.iniciar_foco())
        self.b_nuevo.setMenu(menu_nuevo)
        ha.addWidget(self.b_nuevo)

        from . import tema
        self._cristal = tema.es_cristal()
        self._dock = tema.usa_dock()
        if self._dock:
            # cristal / medianoche: cabecera (marca, buscador al centro, acciones) y menu vertical flotante a la izquierda
            from .cristal import Dock
            ha.removeWidget(self.b_buscar)
            self.b_buscar.setText("  Pregúntale a Enaap o busca…   Ctrl+K")
            self.b_buscar.setMinimumWidth(360)
            self.b_buscar.setStyleSheet(
                "QPushButton { background: rgba(255,255,255,0.07); color: #A7BEB1; border: 1px solid"
                " rgba(255,255,255,0.11); border-radius: 19px; padding: 0 16px; text-align: left; font-weight: 500; }"
                " QPushButton:hover { background: rgba(255,255,255,0.11); border-color: rgba(111,221,168,0.5);"
                " color: #ECF3EF; }")
            cabecera = QWidget()
            hcab = QHBoxLayout(cabecera)
            hcab.setContentsMargins(22, 14, 22, 6)
            hcab.addWidget(cab)
            hcab.addStretch(1)
            hcab.addWidget(self.b_buscar)
            hcab.addStretch(1)
            hcab.addWidget(acciones)
            raiz.addWidget(cabecera)
            self.lateral = Dock()
            fijo = " QPushButton { min-height: 38px; max-height: 38px; }"     # la regla global no los achica
            for b in (self.b_buscar, self.b_ajustes, self.b_nuevo):
                b.setStyleSheet(b.styleSheet() + fijo)
        else:
            self.lateral = BarraSuperior(cab, acciones)      # se llama «lateral» por compatibilidad
            raiz.addWidget(self.lateral)
            cabecera = self.lateral
        self.lateral.elegido.connect(self._ir_a)
        self.lateral.al_elegir = lambda _i: self._sonar_ui("tic")

        # --- contenido: titulo grande + subtitulo, y la seccion
        der = QWidget()
        dv = QVBoxLayout(der)
        dv.setContentsMargins(30, 10, 30, 18)
        dv.setSpacing(14)
        sup = QVBoxLayout()
        sup.setSpacing(0)
        self.l_titulo = QLabel(objectName="titulo")
        self.l_titulo.setStyleSheet("font-size: 32px; font-weight: 800; color: #16301F;")
        self.l_subtitulo = QLabel(objectName="sub")
        self.l_subtitulo.setStyleSheet("font-size: 13px; color: #4A7560;")
        sup.addWidget(self.l_titulo)
        sup.addWidget(self.l_subtitulo)
        dv.addLayout(sup)

        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.tabs.setDocumentMode(True)
        self.tabs.currentChanged.connect(self._pestana_cambio)
        dv.addWidget(self.tabs, 1)
        if self._dock:
            cuerpo = QHBoxLayout()
            cuerpo.setContentsMargins(14, 6, 0, 0)
            cuerpo.setSpacing(0)
            cuerpo.addWidget(self.lateral)
            cuerpo.addWidget(der, 1)
            raiz.addLayout(cuerpo, 1)
        else:
            raiz.addWidget(der, 1)

        # sin la barra blanca de Windows: minimizar / maximizar / cerrar en la cabecera, con el estilo del tema
        from . import marco
        self.marco = None
        if getattr(self.n.cfg, "ventana_integrada", True):
            self.marco = marco.MarcoIntegrado(self, raiz, [cabecera, cab])
            ha.addWidget(self.marco.botones)
        marco.APLICADA = self.marco is not None

        self.aviso = Aviso(self)
        self.aviso.al_mostrar = lambda: self._sonar_ui("suave")
        self.confeti = Confeti(self)
        self._meta_avisada = None

        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.pedir_paleta.emit)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self._foco_rapido)

        self._construir_tabs()

        n = self.n
        # Con el panel cerrado no se redibuja nada: se marca "pendiente" y se refresca al abrirlo.
        self._sucio = True
        n.datos_cambio.connect(self._pedir_refresco)
        n.correos_cambio.connect(self._pedir_refresco)
        from PySide6.QtCore import QTimer
        self._t_refresco = QTimer(self, singleShot=True, interval=250, timeout=self._refresco_diferido)
        n.animo_cambio.connect(lambda a: self._poner_sub(self._subtitulo(a.frase)))
        n.resumen_listo.connect(lambda _: self.refrescar_resumen())
        n.equipo_cambio.connect(self.refrescar_equipo)
        n.google_conectado.connect(self._google_resultado)

    def paintEvent(self, e):
        if getattr(self, "_cristal", False):
            if e.rect() == self.rect():
                self._camino_esm = None                      # repintado completo: paneles al dia
            from PySide6.QtGui import QPainter
            from .tema import pintar_fondo
            p = QPainter(self)
            pintar_fondo(p, self.rect())
            from .tema import actual
            if actual() == "paisaje":
                self._esmerilar(p)
            return
        super().paintEvent(e)

    def _esmerilar(self, p):
        """Vidrio esmerilado: detras de cada panel se pinta el fondo desenfocado (no se ven los marcos
        ni las montañas nitidas a traves de las tarjetas)."""
        from PySide6.QtCore import QPoint, QRectF
        from PySide6.QtGui import QPainterPath
        from PySide6.QtWidgets import (QAbstractScrollArea, QComboBox, QFrame, QGroupBox, QLabel, QLineEdit, QPushButton,
                                       QStackedWidget, QTabWidget, QWidget)
        import time
        from .tema import fondo_esmerilado
        esm = fondo_esmerilado(self.rect())
        p.setRenderHint(p.RenderHint.Antialiasing)
        previo = getattr(self, "_camino_esm", None)          # se recalcula a lo sumo cada 0,3 s
        if previo and time.monotonic() - previo[0] < 0.3 and previo[1] == self.size():
            p.save()
            p.setClipPath(previo[2])
            p.drawPixmap(0, 0, esm)
            p.restore()
            return
        camino = QPainterPath()
        camino.setFillRule(Qt.WindingFill)               # paneles anidados se suman (no se anulan)
        tipos = (QFrame, QAbstractScrollArea, QGroupBox, QPushButton, QLineEdit, QComboBox)
        area = 0.45 * self.width() * self.height()
        for w in self.findChildren(QWidget):
            if not isinstance(w, tipos) or isinstance(w, (QLabel, QStackedWidget, QTabWidget)) or not w.isVisible() \
                    or w.width() < 34 or w.height() < 30:
                continue
            css = w.styleSheet().replace(" ", "")
            if "background:transparent" in css or (w.width() * w.height() > area and not css):
                continue                                  # contenedores de pagina: el paisaje se ve entre paneles
            if isinstance(w, QFrame) and not isinstance(w, QAbstractScrollArea) and w.frameShape() == QFrame.NoFrame \
                    and not w.styleSheet() and not w.objectName():
                continue                                  # contenedores sin forma propia
            if isinstance(w, QAbstractScrollArea) and w.frameShape() == QFrame.NoFrame:
                continue
            vis = w.visibleRegion().boundingRect()           # solo lo que se ve (no lo tapado por un scroll)
            if vis.isEmpty() and w.graphicsEffect() is not None:
                vis = w.rect()                               # con sombra Qt no informa la region visible
            if vis.isEmpty():
                continue
            esq = w.mapTo(self, QPoint(0, 0))
            entero = vis.size() == w.size()
            r = QRectF(esq.x() + vis.x(), esq.y() + vis.y(), vis.width(), vis.height())
            radio = min(22.0, r.height() / 2) if entero else 0.0
            camino.addRoundedRect(r, radio, radio)
        self._camino_esm = (time.monotonic(), self.size(), camino)
        p.save()
        p.setClipPath(camino)
        p.drawPixmap(0, 0, esm)
        p.restore()

    # ================================================================== secciones
    def _construir_tabs(self):
        self.tabs.blockSignals(True)
        self.tabs.clear()
        self.lateral.limpiar()
        self._claves: list[str] = []
        cfg = self.n.cfg

        def agregar(clave, w):
            texto, ic, _ = SECCIONES[clave]
            self.tabs.addTab(w, texto)
            k = self.lateral.agregar(NAV_CORTO.get(clave, SECCIONES[clave][2]), ic)
            if clave == "ajustes":                       # va como engranaje a la derecha
                self.lateral.botones[k].hide()
            self._claves.append(clave)

        self.w_hoy = self._tab_hoy()
        agregar("hoy", self.w_hoy)
        from .agenda import MiAgenda
        self.agenda_personal = MiAgenda(self.n)
        self.agenda_personal.pedir_correos.connect(self.ver_correos_filtrados)
        agregar("agenda", self.agenda_personal)
        from .avance import PanelAvance
        self.avance = PanelAvance(self.n)
        agregar("avance", self.avance)
        if cfg.puede("correo"):
            self.w_correos = self._tab_correos()
            agregar("correos", self.w_correos)
            agregar("resumen", self._tab_resumen())
        self.w_recs = self._tab_recordatorios()
        agregar("recs", self.w_recs)
        if cfg.permisos["ver_agenda_de"]:
            from .tablero import TableroEquipo
            self.tablero = TableroEquipo(self.n)
            self.tablero.ver_agenda.connect(self._agenda_de)
            self.tablero.pedir_reporte.connect(self.pedir_reporte.emit)
            self.tablero.pedir_retos.connect(self.pedir_retos.emit)
            agregar("tablero", self.tablero)
            agregar("equipo", self._tab_equipo())
        agregar("ajustes", self._tab_ajustes())
        self.tabs.blockSignals(False)
        self.lateral.elegir(0, emitir=False)
        self._nombre_usuario = cfg.nombre_visible
        self._poner_sub(self._subtitulo(""))
        self._pestana_cambio(0)
        self.refrescar()

    def _ir_a(self, i: int):
        if i != self.tabs.currentIndex():
            from .modernos import transicion
            antes = self.tabs.grab() if self.tabs.isVisible() else None
            hacia_la_derecha = i > self.tabs.currentIndex()
            self.tabs.setCurrentIndex(i)
            self.tabs.currentWidget().ensurePolished()
            transicion(self.tabs, antes, dx=36 if hacia_la_derecha else -36)

    def ir_a(self, clave: str):
        """Abre una seccion por su clave (hoy, agenda, avance, correos, resumen, recs, equipo, ajustes)."""
        if clave in getattr(self, "_claves", []):
            i = self._claves.index(clave)
            self.lateral.elegir(i, emitir=False)
            self._ir_a(i)

    def _pestana_cambio(self, i: int):
        self._camino_esm = None                       # otra pagina: otros paneles de vidrio
        if getattr(self, "_cristal", False):
            from PySide6.QtCore import QTimer
            QTimer.singleShot(60, self.update)
        if 0 <= i < len(getattr(self, "_claves", [])):
            self.lateral.elegir(i, emitir=False)
            clave = self._claves[i]
            self.l_titulo.setText(SECCIONES[clave][2])
            self.l_subtitulo.setText(_fecha_larga().capitalize() if clave == "hoy" else SUBTITULOS.get(clave, ""))
            self.b_ajustes.setProperty("activo", clave == "ajustes")
            self.b_ajustes.setIcon(icono_svg("ajustes", "#FFFFFF" if clave == "ajustes" else "#3D5F4C", 17))
            self.b_ajustes.style().unpolish(self.b_ajustes)
            self.b_ajustes.style().polish(self.b_ajustes)
        self._refrescar_pestana(self.tabs.currentWidget())

    def _subtitulo(self, frase: str) -> str:
        cfg = self.n.cfg
        if not cfg.carpeta_red:
            red = "sin carpeta de red"
        else:
            red = {True: "red conectada", False: "red no disponible", None: "conectando a la red…"}[self.n.red_ok]
        return f"{NOMBRE_PERFIL[cfg.perfil]} · {cfg.usuario}<br>{red}"

    def _poner_sub(self, texto: str) -> None:
        """Estado del usuario en el boton redondo con sus iniciales (punto verde = red conectada)."""
        nombre = getattr(self, "_nombre_usuario", "") or self.n.cfg.nombre_visible
        ini = "".join(p[0] for p in nombre.split()[:2]).upper() or "?"
        ok = self.n.red_ok is True or not self.n.cfg.carpeta_red
        self.b_usuario.setText(ini)
        self.b_usuario.setToolTip(f"<b>{nombre}</b><br>{texto}")
        borde = "#2FA876" if ok else "#C6821E"
        self.b_usuario.setStyleSheet(f"QPushButton {{ background: #E3F1E8; color: #0D5A3C; border: 2px solid {borde};"
                                     " border-radius: 19px; font-weight: 800; font-size: 12px; padding: 0; }"
                                     " QPushButton:hover { background: #D4EBDD; }"
                                     " QPushButton { min-height: 38px; max-height: 38px; }")

    def _poner_correos(self, correos) -> None:
        crit = sum(1 for c in correos if getattr(c, "prioridad", "") == "critica")
        self.mos_correos.poner(str(len(correos)), f"{crit} crítico{'s' if crit != 1 else ''}" if crit else "Al día con lo urgente")

    def _sonar_ui(self, nombre: str) -> None:
        from .. import sonidos
        sonidos.tocar_ui(self.n.cfg, nombre)

    def _foco_rapido(self):
        self.ir_a("hoy")
        self.e_rapido.setFocus()

    def _nueva_reunion(self):
        self.ir_a("agenda")
        self.agenda_personal._nueva()

    # ------------------------------------------------------------------ hoy
    def _tab_hoy(self):
        w = QWidget()
        exterior = QHBoxLayout(w)
        exterior.setContentsMargins(0, 0, 0, 0)
        exterior.setSpacing(16)
        col_izq = QWidget()
        exterior.addWidget(col_izq, 1)
        v = QVBoxLayout(col_izq)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)

        # portada jade: saludo, racha de la semana, anillo de la meta y Enaap
        self.portada = QFrame(objectName="portada")
        self.portada.setStyleSheet(
            "QFrame#portada { border-radius: 22px; background: qlineargradient(x1:0, y1:0, x2:1, y2:1,"
            " stop:0 #1E9A68, stop:1 #0D5A3C); } QLabel { background: transparent; color: #FFFFFF; }"
            if not self._cristal else
            "QFrame#portada { border-radius: 24px; border: 1px solid rgba(255,255,255,0.12);"
            " background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(47,181,124,0.34),"
            " stop:0.6 rgba(30,110,90,0.18), stop:1 rgba(255,255,255,0.05)); }"
            " QLabel { background: transparent; color: #FFFFFF; }")
        self.portada.setFixedHeight(126)
        hp = QHBoxLayout(self.portada)
        hp.setContentsMargins(24, 12, 20, 12)
        hp.setSpacing(20)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.l_hero = QLabel()
        self.l_hero.setStyleSheet("font-size: 22px; font-weight: 800;")
        self.l_hero_msg = QLabel(wordWrap=True)
        self.l_hero_msg.setStyleSheet("font-size: 13px; color: #D4F0E0;")
        self.racha_semana = RachaSemana()
        self.l_racha = QLabel()
        self.l_racha.setStyleSheet("font-size: 12px; color: #D4F0E0; font-weight: 600;")
        col.addWidget(self.l_hero)
        col.addWidget(self.l_hero_msg)
        col.addSpacing(2)
        col.addWidget(self.racha_semana)
        col.addWidget(self.l_racha)
        self.l_racha.hide()                 # la racha ya esta en su tarjeta: la portada queda baja y sin cruces
        col.addStretch(1)
        hp.addLayout(col)
        hp.addStretch(1)
        if self._cristal:
            from .cristal import Medidor
            self.anillo = Medidor(150, 104)
        else:
            self.anillo = Anillo(98, 10, pista="#38FFFFFF")
        hp.addWidget(self.anillo, 0, Qt.AlignVCenter)
        self.l_enaap = QLabel()
        from PySide6.QtGui import QPixmap
        px = QPixmap(_asset("enaap_feliz.png"))
        if not px.isNull():
            self.l_enaap.setPixmap(px.scaled(100, 108, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        hp.addWidget(self.l_enaap, 0, Qt.AlignBottom)
        v.addWidget(self.portada)

        # mosaicos
        self.w_mosaicos = QWidget()
        fila = QHBoxLayout(self.w_mosaicos)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(14)
        self.m_racha = Mosaico("llama", "#FDF1E4", "#C6821E", "Racha")
        self.m_hechos = Mosaico("check", "#E3F1E8", "#188A5C", "Resueltos hoy", oscuro=True)
        self.m_reunion = Mosaico("reunion", "#E6EEF7", "#3E7CB1", "Próxima reunión")
        self.mos_correos = Mosaico("correo", "#FBE7E5", "#C0433C", "Correos por atender")
        for m in (self.m_racha, self.m_hechos, self.m_reunion, self.mos_correos):
            m.compactar()
            fila.addWidget(m)
        self.mos_correos.setVisible(self.n.cfg.puede("correo"))
        v.addWidget(self.w_mosaicos)

        # agregar rapido con lenguaje natural
        caja = QFrame(objectName="rapido")
        caja.setStyleSheet("QFrame#rapido { background: #FFFFFF; border: 1px solid #DCE7DE; border-radius: 16px; }"
                           "QLineEdit { border: none; background: transparent; font-size: 14px; padding: 6px 4px; }"
                           "QLabel { background: transparent; }")
        hr = QHBoxLayout(caja)
        hr.setContentsMargins(14, 6, 8, 6)
        ic = QLabel()
        ic.setPixmap(pixmap("mas", "#188A5C", 18, 2.4))
        self.e_rapido = QLineEdit(placeholderText="Agrega algo: «Llamar a Juan mañana 10am», «Reunión con TI jueves 15:30»…")
        self.e_rapido.returnPressed.connect(self._agregar_rapido)
        self.e_rapido.textChanged.connect(self._previsualizar_rapido)
        self.l_interp = QLabel()
        self.l_interp.setStyleSheet("color: #188A5C; font-weight: 600; font-size: 12px; background: #E3F1E8;"
                                    " border-radius: 9px; padding: 3px 9px;")
        self.l_interp.hide()
        self.c_rapido = QComboBox()
        for p in PRIORIDADES:
            self.c_rapido.addItem(NOMBRE_PRIORIDAD[p], p)
        self.c_rapido.setCurrentIndex(2)
        self.c_rapido.setStyleSheet("QComboBox { border: none; background: #F4F8F5; }")
        b = _boton("Agregar", False)
        b.clicked.connect(self._agregar_rapido)
        hr.addWidget(ic)
        hr.addWidget(self.e_rapido, 1)
        hr.addWidget(self.l_interp)
        hr.addWidget(self.c_rapido)
        hr.addWidget(b)
        v.addWidget(caja)

        self.c_orden_hoy = self._combo_orden()
        self.l_estado_hoy = QLabel(objectName="sub", wordWrap=True)
        b_plan = _boton_ic("Plan del día", "agenda")
        b_plan.setToolTip("Enaap acomoda tus pendientes en los huecos libres de tu agenda")
        b_plan.clicked.connect(self.pedir_plan.emit)
        from .modernos import Segmentos
        opciones = [("todo", "Todo", ""), ("tareas", "Tareas", "")]
        if self.n.cfg.puede("correo"):
            opciones += [("correos", "Correos", ""), ("opcionales", "Opcionales", "")]
        opciones.append(("hecho", "Hecho hoy", ""))
        self.seg_hoy = Segmentos(opciones)
        self.seg_hoy.botones["todo"].setToolTip("Tareas, reuniones y correos por atender (sin opcionales)")
        if "opcionales" in self.seg_hoy.botones:
            self.seg_hoy.botones["opcionales"].setToolTip("En copia, enviados a un grupo, comunicados, cumpleaños…")
        self.seg_hoy.elegido.connect(self._cambiar_vista_hoy)
        b_hist = _boton_ic("Historial", "resumen")
        b_hist.setToolTip("Correos atendidos y tareas terminadas, día por día")
        b_hist.clicked.connect(self.pedir_historial.emit)
        self.c_proy = QComboBox()
        self.c_proy.setToolTip("Ver solo las tareas de un proyecto")
        self.c_proy.currentIndexChanged.connect(lambda *_: self.refrescar_hoy())
        self.c_proy.hide()
        self.c_proy.setMinimumWidth(220)
        b_kan = _boton_ic("Vistas", "tablero")
        b_kan.setToolTip("Kanban, matriz urgente/importante, objetivos de la semana y expedientes")
        m_vistas = QMenu(b_kan)
        m_vistas.addAction(icono_svg("tablero"), "Kanban (Por hacer · En curso · Bloqueada · Hecho)", self._kanban)
        m_vistas.addAction(icono_svg("hoy"), "Matriz urgente / importante", self._matriz)
        m_vistas.addAction(icono_svg("avance"), "Objetivos de la semana", self._objetivos)
        m_vistas.addAction(icono_svg("resumen"), "Expedientes y documentos", lambda: self._expedientes())
        if self.n.cfg.perfil in ("supervisor", "ejecutivo"):
            m_vistas.addSeparator()
            m_vistas.addAction(icono_svg("tablero"), "📋 Casos del equipo", self._casos_equipo)
        b_kan.setMenu(m_vistas)
        # resumen plegable: deja todo el alto a la lista
        self.b_resumen = _boton_ic("Resumen", "panel")
        self.b_resumen.setToolTip("Oculta o muestra el saludo y las tarjetas para dar más espacio a la lista")
        self.b_resumen.clicked.connect(lambda: self._plegar_resumen(not getattr(self, "_resumen_oculto", False)))
        self.c_orden_hoy.setToolTip("Orden de los correos")
        self.c_orden_hoy.setMinimumWidth(170)
        extra = [self.c_orden_hoy] if self.n.cfg.puede("correo") else []
        # botones de solo icono (el nombre en el tooltip): las pestañas no se aprietan
        for b, nombre in ((b_hist, "Historial de atendidos"), (b_plan, "Plan del día"), (self.b_resumen, None)):
            b.setText("")
            b.setFixedSize(40, 36)
            b.setStyleSheet("QPushButton { padding: 0; }")
            if nombre:
                b.setToolTip(f"{nombre}: " + b.toolTip() if b.toolTip() else nombre)
        from PySide6.QtWidgets import QSizePolicy as _SP
        self.seg_hoy.setSizePolicy(_SP.Fixed, _SP.Fixed)
        self.c_orden_hoy.setMinimumWidth(150)
        v.addWidget(_fila(self.seg_hoy, "stretch", *extra, b_kan, b_hist, b_plan, self.b_resumen))
        self._fila2_hoy = _fila(self.c_proy, self.l_estado_hoy, "stretch")      # solo si hay algo que mostrar
        v.addWidget(self._fila2_hoy)
        from PySide6.QtCore import QTimer as _QT
        _QT.singleShot(0, self._ajustar_fila2_hoy)
        self.lista_hoy = ListaHoy()
        self.lista_hoy.marcado.connect(self._marcado_hoy)
        self.lista_hoy.abrir.connect(self._abrir_item_hoy)
        self.lista_hoy.menu.connect(self._menu_item_hoy)
        self.lista_hoy.plegadas = set(getattr(self.n.cfg, "hoy_secciones_plegadas", []) or [])
        self.lista_hoy.plegado.connect(self._seccion_plegada)
        v.addWidget(self.lista_hoy, 1)
        # a la derecha, a toda la altura: «Lo siguiente»
        from .siguiente import PanelSiguiente
        self.siguiente = PanelSiguiente((self.n.cfg.nombre_visible or "").split(" ")[0])
        self.siguiente.accion.connect(self._accion_siguiente)
        exterior.addWidget(self.siguiente)
        self._plegar_resumen(bool(getattr(self.n.cfg, "hoy_resumen_oculto", False)), guardar=False)
        return w

    # ------------------------------------------------------------------ «Lo siguiente»
    def _refrescar_siguiente(self):
        from .. import siguiente as S
        try:
            self.siguiente.poner(S.items(self.n.recordatorios(), self.n.eventos_externos()))
        except Exception:
            import logging
            logging.getLogger(__name__).exception("No pude armar «Lo siguiente»")

    def _accion_siguiente(self, clave: str, it):
        r, t = it.rec, it.titulo[:40]
        if clave == "abrir":
            from .detalle import DialogoDetalle
            if r is not None:
                DialogoDetalle(self.n, r, _fecha_txt(r), self).exec()
            else:
                self.ir_a("agenda")
        elif clave == "preparar":
            from .agenda import DialogoPreparar
            uid = (it.evento or {}).get("uid", "") or (getattr(r, "ical_uid", "") if r else "")
            cuando = f"{it.cuando:%d/%m %H:%M}" + (f" · {it.detalle}" if it.detalle else "")
            d = DialogoPreparar(self.n, it.titulo, uid or "", cuando, self)
            d.b_ver.clicked.connect(lambda: (d.accept(), self.ver_correos_filtrados(" ".join(d.claves[:2]))))
            d.exec()
        elif clave == "mas15" and r is not None:
            self.n.mover_minutos(r, 15)
            hora = r.inicio_dt or r.dt
            self.aviso.mostrar(f"«{t}» pasó a las {hora:%H:%M}" if hora else f"«{t}» movida 15 min",
                               lambda: self.n.mover_minutos(r, -15))
        elif clave == "avisar15":
            nuevo = self.n.avisarme_en(f"Reunión: {it.titulo}", 15)
            self.aviso.mostrar("Te aviso en 15 min (la reunión no se movió para los invitados)",
                               lambda: self.n.eliminar(nuevo))
        elif clave == "tomar" and r is not None:
            self.n.tomar_caso(r)
            self.aviso.mostrar(f"Tomaste «{t}»: el agente ya lo ve")
        elif clave == "cerrar" and r is not None:
            self._cerrar_caso(r)
        elif clave == "respondi" and r is not None:
            self.n.cumplir_promesa(r)
            self.aviso.mostrar("Promesa cumplida ✔")
        elif clave == "hecho" and r is not None:
            self.n.completar(r)
            self.aviso.mostrar(f"«{t}» listo", lambda: self.n.completar(r, False))
        elif clave == "acta":
            from .avisos_acta import DialogoActa
            DialogoActa(self.n, {"titulo": it.titulo, "inicio": it.cuando, "lugar": it.detalle}, self).exec()
        self.refrescar_hoy()

    def _previsualizar_rapido(self, texto: str):
        from ..lenguaje import interpretar
        i = interpretar(texto) if texto.strip() else None
        desc = i.descripcion if i else ""
        self.l_interp.setText(desc)
        self.l_interp.setVisible(bool(desc))

    def _agregar_rapido(self):
        t = self.e_rapido.text().strip()
        if not t:
            return
        from ..lenguaje import interpretar
        i = interpretar(t)
        if not i.es_reunion and not self._seguir_si_duplicada(i.titulo or t):
            return
        destinos = ["local"] + (["red"] if self.n.cfg.carpeta_red else [])
        prioridad = i.prioridad if i.prioridad != "media" else self.c_rapido.currentData()
        if i.es_reunion and i.fecha and i.con_hora:
            self.n.nueva_reunion(i.titulo, i.fecha, i.fecha + timedelta(hours=1), 15, destinos, prioridad=prioridad,
                                 repetir=i.repetir, proyecto=i.proyecto)
            txt = f"Reunión creada · {i.descripcion}"
        else:
            fecha = i.fecha.isoformat() if i.fecha and i.con_hora else (
                i.fecha.replace(hour=9).isoformat() if i.fecha and i.fecha.date() > date.today() else None)
            self.n.crear(i.titulo, destinos, prioridad=prioridad, fecha=fecha, repetir=i.repetir, proyecto=i.proyecto)
            txt = "Agregado" + (f" · {i.descripcion}" if i.descripcion else " a tus pendientes de hoy")
        self.e_rapido.clear()
        self.aviso.mostrar(txt)

    def _mostrar_racha(self):
        h = self.n.historial
        r, hoy, meta = h.racha(), h.logros(), max(1, h.meta)
        foco = self.n.minutos_foco_hoy()
        self.l_racha.setText(f"Racha de {r} día{'s' if r != 1 else ''}" +
                             (" · ¡meta de hoy cumplida!" if hoy >= meta else f" · faltan {meta - hoy} para la meta") +
                             (f" · {foco} min concentrado" if foco else ""))
        self.anillo.poner(hoy / meta, f"{hoy}/{meta}", "meta de hoy")
        letras = "LMMJVSD"
        lunes = date.today() - timedelta(days=date.today().weekday())
        dias = []
        for k in range(7):
            d = lunes + timedelta(days=k)
            c = h.cumplido(d) if d <= date.today() else None
            if d == date.today():
                estado = "hecho" if hoy >= meta else "hoy"
            elif d > date.today():
                estado = "futuro"
            elif c:
                estado = "hecho"
            elif c is None:
                estado = "libre"
            else:
                estado = "falta"
            dias.append((letras[k], estado))
        self.racha_semana.poner(dias)
        self.m_racha.poner(f"{r} día{'s' if r != 1 else ''}", f"Mejor racha: {h.mejor_racha()} días")
        serie = [x["logros"] for x in h.serie(14)]
        self.m_hechos.poner(str(hoy), f"Meta {meta} · {sum(serie[-7:])} en los últimos 7 días")
        self.m_hechos.poner_serie(serie)
        # celebrar una vez al dia al llegar a la meta
        if hoy >= meta and self._meta_avisada not in (None, date.today()) and self.isVisible():
            self.confeti.lanzar()
        if hoy >= meta:
            self._meta_avisada = date.today()
        elif self._meta_avisada is None or self._meta_avisada != date.today():
            self._meta_avisada = date.min

    def _proxima_reunion(self) -> str:
        ahora = datetime.now()
        cands = [(r.inicio_dt, r.titulo) for r in self.n.recordatorios()
                 if r.pendiente and r.es_reunion and r.inicio_dt and r.inicio_dt >= ahora]
        cands += [(ev["inicio"], ev["titulo"]) for ev in self.n.eventos_externos()
                  if not ev.get("todo_el_dia") and ev["inicio"] >= ahora]
        if not cands:
            self._reunion_titulo = "Nada más por hoy"
            return "Sin reuniones"
        ini, titulo = min(cands)
        cuando = f"{ini:%H:%M}" if ini.date() == ahora.date() else (
            f"mañana {ini:%H:%M}" if ini.date() == ahora.date() + timedelta(days=1) else f"{ini:%d/%m %H:%M}")
        self.m_reunion.setToolTip(titulo)
        self._reunion_titulo = titulo
        return cuando

    def _fila_rec(self, r: Recordatorio, completado=False) -> dict:
        extra = []
        if r.vencido and not completado:
            extra.append("vencido")
        if r.es_reunion and r.lugar:
            extra.append(r.lugar)
        if r.origen == "reasignacion" and r.creado_por != self.n.cfg.usuario:
            extra.append(f"asignado por {r.creado_por_nombre}")
        if r.pasos:
            from .detalle import barra_texto
            extra.insert(0, barra_texto(*r.avance_pasos))
        if r.repetir:
            from ..repetir import describir
            extra.append(f"↻ {describir(r.repetir)}")
        if r.proyecto:
            extra.insert(0, f"#{r.proyecto}")
        ap = r.aprobacion or {}
        if ap.get("estado") == "pendiente":
            extra.insert(0, f"⏳ espera visto bueno de {ap.get('supervisor_nombre', '').split(' ')[0]}")
        elif ap.get("estado") == "observada" and r.pendiente:
            extra.insert(0, f"✏ observada: {ap.get('comentario', '')[:60]}")
        elif ap.get("estado") == "aprobada":
            extra.insert(0, "✅ aprobada")
        if r.bloqueado_por and ap.get("estado") != "pendiente":
            desde = parse_iso(r.bloqueado_desde)
            extra.insert(0, f"⛔ esperando a {r.bloqueado_por}" + (f" desde el {desde:%d/%m}" if desde else ""))
        if r.en_curso and not completado:
            desde = parse_iso(r.en_curso_desde)
            extra.insert(0, "🔵 en curso" + (f" desde {desde:%H:%M}" if desde and desde.date() == date.today()
                                             else (f" desde el {desde:%d/%m}" if desde else "")))
        from ..tiempos import texto as t_txt
        if r.cron_inicio:
            extra.insert(0, f"⏱ {t_txt(r.segundos_trabajados)} en marcha")
        elif (r.tiempo_seg or 0) >= 60:
            extra.append(f"⏱ {t_txt(r.tiempo_seg)}")
        if r.bitacora:                                   # ultimo comentario de la bitacora
            u = r.bitacora[-1]
            quien = "tú" if u.get("por") == self.n.cfg.usuario else (u.get("por_nombre") or "").split(" ")[0]
            extra.append(f"💬 {quien}: {u.get('texto', '')[:60]}")
        if r.detalle and not extra:
            extra.append(r.detalle.splitlines()[0][:80])
        from ..compromiso import texto as comp_txt
        hora = "" if completado else (comp_txt(r.compromiso) or _fecha_txt(r))
        return {"tipo": "rec", "id": r.id, "titulo": r.titulo, "detalle": " · ".join(extra),
                "prio": r.prioridad, "hecho": completado, "completado": completado,
                "hora": hora, "vencido": r.vencido and not completado}

    def nuevo_caso(self, correo=None):
        from .casos import DialogoCaso
        d = DialogoCaso(self.n, self, correo)
        if d.exec():
            c = d.rec.caso
            self.aviso.mostrar(f"Caso registrado · vence {c['vence'][11:16]}" +
                               (f" · derivado a {c.get('lider_nombre', '')}" if c.get("seguimiento") else ""))
            self.refrescar_hoy()

    def _casos_equipo(self):
        if not self.n.soy_lider():
            QMessageBox.information(self, "Casos", "Solo los líderes autorizados ven todos los casos del equipo.")
            return
        from .casos import DialogoCasosEquipo
        DialogoCasosEquipo(self.n, self).exec()

    def _promesa(self, r):
        from .casos import pedir_promesa
        if pedir_promesa(self.n, r, self):
            self.aviso.mostrar("Promesa anotada: te aviso antes de la hora")

    def _cerrar_caso(self, r):
        from .casos import cerrar
        if cerrar(self.n, r, self):
            self.aviso.mostrar("Caso cerrado ✔")

    def _tipos_caso(self):
        from .casos import DialogoTiposCaso
        DialogoTiposCaso(self.n, self).exec()

    def _matriz(self):
        from .matriz import DialogoMatriz
        DialogoMatriz(self.n, self).exec()
        self.refrescar_hoy()

    def _objetivos(self):
        from .objetivos import DialogoObjetivos
        DialogoObjetivos(self.n, self).exec()
        self.refrescar_hoy()

    def _expedientes(self, elegir: str = ""):
        from .expedientes import DialogoExpedientes
        DialogoExpedientes(self.n, self, elegir).exec()

    def _pedir_visto_bueno(self, r):
        from .aprobaciones import pedir
        if pedir(self.n, r, self):
            self.aviso.mostrar("Pedí el visto bueno: queda bloqueada hasta que respondan")

    def _kanban(self):
        from .kanban import DialogoKanban
        DialogoKanban(self.n, self).exec()
        self.refrescar_hoy()

    def _seguir_si_duplicada(self, titulo: str) -> bool:
        """Avisa si ya hay una tarea parecida pendiente. True = crear igual."""
        parecidas = self.n.similares(titulo)
        if not parecidas:
            return True
        lista = "\n".join(f"• {r.titulo}" for r in parecidas)
        return QMessageBox.question(self, "¿Tarea repetida?", f"Ya tienes pendiente algo parecido:\n\n{lista}\n\n"
                                    "¿La creo igual?") == QMessageBox.Yes

    def _llenar_proyectos(self):
        proyectos = self.n.proyectos()
        actual = self.c_proy.currentData()
        self.c_proy.blockSignals(True)
        self.c_proy.clear()
        self.c_proy.addItem("Todos los proyectos", None)
        for p, h, t in proyectos:
            self.c_proy.addItem(f"#{p}  · {h}/{t} ({round(100 * h / t) if t else 0}%)", p)
        i = self.c_proy.findData(actual)
        self.c_proy.setCurrentIndex(i if i >= 0 else 0)
        self.c_proy.blockSignals(False)
        self.c_proy.setVisible(bool(proyectos))
        self._ajustar_fila2_hoy()

    def _ajustar_fila2_hoy(self):
        if hasattr(self, "_fila2_hoy"):
            self._fila2_hoy.setVisible(not self.c_proy.isHidden() or not self.l_estado_hoy.isHidden())

    def _plegar_resumen(self, ocultar: bool, guardar: bool = True):
        self._resumen_oculto = ocultar
        self.portada.setVisible(not ocultar)
        self.w_mosaicos.setVisible(not ocultar)
        self.b_resumen.setIcon(icono_svg("mas" if ocultar else "ocultar", "#12704A", 16))
        self.b_resumen.setToolTip("Mostrar el saludo y las tarjetas" if ocultar else
                                  "Ocultar el saludo y las tarjetas (más espacio para la lista)")
        if guardar:
            self.n.cfg.hoy_resumen_oculto = ocultar
            self.n.cfg.guardar()

    def _seccion_plegada(self, _titulo: str, _plegada: bool):
        self.n.cfg.hoy_secciones_plegadas = sorted(self.lista_hoy.plegadas)
        self.n.cfg.guardar()

    def contar_insignias(self) -> tuple[int, int]:
        """(pendientes de Hoy, conversaciones de correo por atender) para el menu. Se calcula siempre,
        este en la pestaña que este (antes quedaba congelado si no estabas en Hoy)."""
        hoy = date.today()
        recs = self.n.recordatorios()
        casos = sum(1 for r in recs if r.pendiente and r.caso)
        resto = [r for r in recs if r.pendiente and not r.caso and not r.bloqueado_por]
        curso = [r for r in resto if not r.es_reunion and (r.en_curso or r.cron_inicio)]
        pend = [r for r in resto if r not in curso and (not r.dt or r.dt.date() <= hoy + timedelta(days=1))]
        n_corr = 0
        if self.n.cfg.puede("correo"):
            correos = self.n.correos_pendientes()
            if self.n.cfg.agrupar_hilos:
                from ..hilos import agrupar
                n_corr = len(agrupar(correos))
            else:
                n_corr = len(correos)
        return len(pend) + len(curso) + casos + n_corr, n_corr

    def _actualizar_insignias(self):
        if not getattr(self, "_claves", None):
            return
        n_hoy, n_corr = self.contar_insignias()
        if "hoy" in self._claves:
            self.lateral.poner_insignia(self._claves.index("hoy"), str(n_hoy) if n_hoy else "")
        if "correos" in self._claves:
            self.lateral.poner_insignia(self._claves.index("correos"), str(n_corr) if n_corr else "")

    def refrescar_hoy(self):
        self._mostrar_racha()
        recs = self.n.recordatorios()
        hoy = date.today()
        self._llenar_proyectos()
        proy = self.c_proy.currentData()
        if proy:
            recs = [r for r in recs if r.proyecto == proy]
        casos_hoy = [r for r in recs if r.pendiente and r.caso]
        recs = [r for r in recs if not (r.pendiente and r.caso)]
        bloqueadas = [r for r in recs if r.pendiente and r.bloqueado_por]
        curso = [r for r in recs if r.pendiente and not r.bloqueado_por and not r.es_reunion
                 and (r.en_curso or r.cron_inicio)]
        pend = [r for r in recs if r.pendiente and not r.bloqueado_por and r not in curso
                and (not r.dt or r.dt.date() <= hoy + timedelta(days=1))]
        futuros = [r for r in recs if r.pendiente and r not in pend and not r.bloqueado_por and r not in curso]
        hechos = [r for r in recs if not r.pendiente and (parse_iso(r.hecho_en) or datetime.min).date() == hoy]
        correos = self.n.correos_pendientes() if self.n.cfg.puede("correo") else []
        de_hoy = self.n.atendidos.de_hoy()          # solo los atendidos HOY
        atendidos_hoy = [c for c in self.n.correos if c.id in de_hoy]

        from .. import casos as _CA
        vencidos = sum(1 for r in pend + curso if r.vencido) + sum(1 for r in casos_hoy if _CA.estado(r.caso)[0] == "vencido")
        total = len(pend) + len(curso) + len(casos_hoy) + len(correos)
        nombre = self.n.cfg.nombre_visible.split()[0]
        self.l_hero.setText(f"{_saludo_hora()}, {nombre}")
        n_seg = len(getattr(self.n, "seguimientos", []))
        if total == 0:
            partes = ["Todo al día. ¡Excelente trabajo!"]
        else:
            partes = [f"{total} pendiente{'s' if total != 1 else ''}"]
            if casos_hoy:
                partes.append(f"{len(casos_hoy)} caso{'s' if len(casos_hoy) != 1 else ''}")
            if curso:
                partes.append(f"{len(curso)} en curso")
            if vencidos:
                partes.append(f"{vencidos} vencido{'s' if vencidos != 1 else ''}")
            criticos = sum(1 for x in pend + curso + casos_hoy + correos if x.prioridad == "critica")
            if criticos:
                partes.append(f"{criticos} crítico{'s' if criticos != 1 else ''}")
        if n_seg:
            partes.append(f"{n_seg} enviado{'s' if n_seg != 1 else ''} sin respuesta")
        msg = " · ".join(partes)
        if self.n.foco:
            self.l_hero.setText(f"Concentrado hasta las {self.n.foco['fin']:%H:%M}")
        from .. import ausencia as AU
        if self.n.cfg.ausencia_estado:
            msg = AU.resumen(self.n.cfg).capitalize() + (" · tus pendientes están con el equipo"
                                                        if self.n.cfg.ausencia_estado == "activa" else " (programada)")
        self.l_hero_msg.setText(msg)
        self.m_reunion.poner(self._proxima_reunion(), getattr(self, "_reunion_titulo", "")[:38])
        self._refrescar_siguiente()
        self._poner_correos(correos)

        secciones = []
        n_corr = len(correos)
        avisos = getattr(self.n, "avisos_pendientes", [])
        if avisos:
            secciones.append(("Avisos del equipo", [
                {"tipo": "aviso", "id": a["id"], "titulo": a["texto"][:120], "prio": "urgente" if a.get("urgente") else "aviso",
                 "hecho": False, "detalle": f"de {a.get('de_nombre', '')} · {a.get('creado', '')[11:16]}",
                 "hora": ""} for a in avisos], "✔ entendido · doble clic: responder"))
        if casos_hoy:
            from .. import casos as CA
            filas_c = []
            for r in sorted(casos_hoy, key=lambda r: r.caso.get("vence", "")):
                c = r.caso
                e, resta = CA.estado(c)
                quien = (f"esperando a {c.get('lider_nombre', '').split(' ')[0]}" + (" · ✋ ya lo tomó" if c.get("tomado")
                                                                                   else " · ⚠ sin tomar")
                         if c.get("seguimiento") else
                         (f"de {c.get('creado_por_nombre', '').split(' ')[0]} · " if c.get("creado_por") != self.n.cfg.usuario else "")
                         + ("✋ lo tomaste" if c.get("tomado") else "⚠ sin tomar"))
                ep = CA.estado_promesa(c)
                if c.get("promesa") and ep != "cumplida":
                    quien = (f"📞 {'¡incumplida! ' if ep == 'incumplida' else ''}promesa {c['promesa'][11:16]}"
                             + ("" if c["promesa"][:10] == date.today().isoformat() else f" del {c['promesa'][8:10]}/{c['promesa'][5:7]}")
                             + " · " + quien)
                if c.get("coberturas"):
                    quien += " · ↪ por cobertura"
                det = " · ".join(x for x in (f"{CA.EMOJI.get(e, '')} {c.get('tipo', '')}",
                                             f"N° {c['numero']}" if c.get("numero") else "", c.get("cliente", ""), quien) if x)
                filas_c.append({"tipo": "rec", "id": r.id, "titulo": r.titulo, "detalle": det,
                                "prio": "critica" if e in ("rojo", "vencido") else ("alta" if e == "ambar" else "media"),
                                "hecho": False, "hora": CA.texto_restante(resta), "vencido": e == "vencido"})
            secciones.append(("Casos", filas_c, "por vencimiento · clic derecho: tomar o cerrar"))
        from ..objetivos import avance as av_obj
        objs = self.n.objetivos().de()
        if objs:
            todos = self.n.agenda.mis_recordatorios()
            filas_o = []
            for o in objs:
                h_, t_, pct = av_obj(o, todos)
                filas_o.append({"tipo": "objetivo", "id": o["id"], "titulo": o["texto"], "prio": "objetivo",
                                "hecho": pct >= 100, "completado": pct >= 100,
                                "detalle": f"{'▰' * round(pct / 20)}{'▱' * (5 - round(pct / 20))} {int(pct)}%"
                                           + (f" · {h_}/{t_} tareas" if any(r.objetivo == o["id"] for r in todos)
                                              else " · sin tareas vinculadas"),
                                "hora": ""})
            secciones.append(("Objetivos de la semana", filas_o, "doble clic: editar"))
        if curso:
            secciones.append(("En curso", [self._fila_rec(r) for r in curso], "lo que ya estás atendiendo"))
        secciones += [("Tareas y reuniones", [self._fila_rec(r) for r in pend] or
                      [{"tipo": "nota", "titulo": "Nada pendiente por ahora. Escribe arriba para agregar algo."}], "")]
        if bloqueadas:
            secciones.append(("Esperando a otros (bloqueadas)", [self._fila_rec(r) for r in bloqueadas],
                              "no cuentan como atraso · clic derecho: desbloquear"))
        if self.n.cfg.puede("correo"):
            varias = self._varias_cuentas()          # una sola vez (antes: por cada correo)
            ordenados = self._ordenar(correos)
            self._hilos_hoy = {}
            if self.n.cfg.agrupar_hilos:                       # una fila por conversacion
                from ..hilos import agrupar
                grupos = agrupar(ordenados)
                for g in grupos:
                    self._hilos_hoy[g[0].id] = g
                ordenados = [g[0] for g in grupos]
            n_corr = len(ordenados)
            self._poner_correos(ordenados)
            filas = []
            for c in ordenados[:TOPE_CHECKLIST]:
                det = f"{c.remitente} · {c.motivo}" if c.remitente else c.motivo
                if c.plazo and not c.compromiso:
                    from ..plazos import texto_corto
                    det = texto_corto(c.plazo, c.plazo_frase) + " · " + det.replace(f"pide «{c.plazo_frase}», ", "")
                if c.expedientes:
                    det = f"📁 {c.expedientes[0]} · " + det
                pend_preg = self.n.preguntas_pendientes(c)
                if pend_preg:
                    det = f"❓ {len(pend_preg)} pregunta{'s' if len(pend_preg) != 1 else ''} · " + det
                ya = self.n.tarea_de_correo(c)
                if ya:
                    det = (f"→ delegado a {ya.delegado.get('nombre', '').split(' ')[0]} · " if ya.delegado
                           else "✔ ya es tarea · ") + det
                n_hilo = len(self._hilos_hoy.get(c.id, [c]))
                if n_hilo > 1:
                    det = f"💬 {n_hilo} en la conversación · " + det
                if c.cuenta and varias:
                    det += f" · {c.cuenta}"
                from ..compromiso import texto as comp_txt, vencido as comp_venc
                filas.append({"tipo": "correo", "id": c.id, "titulo": c.asunto, "detalle": det,
                              "prio": c.prioridad, "hecho": False,
                              "hora": comp_txt(c.compromiso) or _hace(c.recibido),
                              "vencido": comp_venc(c.compromiso)})
            if len(ordenados) > TOPE_CHECKLIST:
                filas.append({"tipo": "nota", "titulo": f"… y {len(ordenados) - TOPE_CHECKLIST} más en la sección Correos"})
            secciones.append(("Correos por atender", filas, "doble clic abre el correo"))
            opcionales = self._ordenar(self.n.correos_opcionales())
            if opcionales and self.n.cfg.agrupar_hilos:
                from ..hilos import agrupar
                grupos_op = agrupar(opcionales)
                for g in grupos_op:
                    self._hilos_hoy[g[0].id] = g
                opcionales = [g[0] for g in grupos_op]
            if opcionales:
                filas_op = []
                for c in opcionales[:30]:
                    det = (c.opcional_por.replace("asunto ", "").replace("remitente ", "")
                           if c.opcional_por else ("en copia" if c.rol == "copia" else "a un grupo")) \
                        + (f" · {c.remitente}" if c.remitente else "")
                    filas_op.append({"tipo": "correo", "id": c.id, "titulo": c.asunto, "detalle": det,
                                     "prio": "baja" if c.prioridad in ("baja", "media") else c.prioridad,
                                     "hecho": False, "hora": _hace(c.recibido)})
                if len(opcionales) > 30:
                    filas_op.append({"tipo": "nota", "titulo": f"… y {len(opcionales) - 30} más en Correos → «en copia»"})
                secciones.append(("En copia y comunicados (opcional)", filas_op, "no cuentan como pendientes"))
        seg = getattr(self.n, "seguimientos", [])
        if seg:
            filas = [{"tipo": "seguimiento", "id": x.id, "titulo": x.asunto, "prio": "espera", "hecho": False,
                      "detalle": f"a {x.destino} · enviado el {x.enviado:%d/%m}" + (f" · {x.cuenta}" if x.cuenta else ""),
                      "hora": f"{x.dias} d hábil{'es' if x.dias != 1 else ''}"} for x in seg[:30]]
            secciones.append(("Esperando respuesta", filas, "✔ ya respondieron · doble clic: insistir"))
        if futuros:
            secciones.append(("Próximos días", [self._fila_rec(r) for r in futuros[:20]], ""))
        if hechos or atendidos_hoy:
            filas = [self._fila_rec(r, True) for r in hechos]
            filas += [{"tipo": "correo", "id": c.id, "titulo": c.asunto, "detalle": c.remitente, "prio": c.prioridad,
                       "hecho": True, "completado": True} for c in atendidos_hoy[:15]]
            secciones.append(("Completado hoy", filas, ""))
        # pestañas: cada seccion pertenece a una vista
        grupo = {"Avisos del equipo": "tareas", "Tareas y reuniones": "tareas", "En curso": "tareas", "Casos": "tareas",
                 "Objetivos de la semana": "tareas",
                 "Esperando a otros (bloqueadas)": "tareas", "Esperando respuesta": "tareas",
                 "Próximos días": "tareas", "Correos por atender": "correos",
                 "En copia y comunicados (opcional)": "opcionales", "Completado hoy": "hecho"}
        cuenta = {}
        for titulo, filas, _ in secciones:
            g = grupo.get(titulo, "tareas")
            cuenta[g] = cuenta.get(g, 0) + sum(1 for f in filas if f.get("tipo") != "nota")
        vista = self.seg_hoy.actual
        visibles = [x for x in secciones if vista == grupo.get(x[0], "tareas")
                    or (vista == "todo" and grupo.get(x[0], "tareas") in ("tareas", "correos", "hecho"))]
        if not visibles:
            vacio = {"tareas": "No tienes tareas pendientes.", "correos": "No tienes correos por atender. ¡Bandeja al día!",
                     "opcionales": "No hay correos en copia ni comunicados sin leer.",
                     "hecho": "Todavía no completaste nada hoy."}.get(vista, "Nada por aquí.")
            visibles = [(self.seg_hoy.textos.get(vista, ""), [{"tipo": "nota", "titulo": vacio}], "")]
        self.lista_hoy.poner(visibles)
        self.seg_hoy.poner_cuentas({"todo": len(pend) + len(curso) + len(casos_hoy) + len(avisos) + len(seg) + n_corr,
                                    "tareas": len(pend) + len(curso) + len(casos_hoy) + len(avisos) + len(seg),
                                    "correos": n_corr,
                                    "opcionales": cuenta.get("opcionales", 0),
                                    "hecho": cuenta.get("hecho", 0)})
        self._actualizar_insignias()

    def _cambiar_vista_hoy(self, _clave: str):
        self.refrescar_hoy()
        from .modernos import entrar
        entrar(self.lista_hoy, 6, 160)

    def _marcado_hoy(self, d: dict, hecho: bool, punto):
        if d["tipo"] == "objetivo":
            self.n.objetivos().marcar(d["id"], hecho)
            self.refrescar_hoy()
            return
        if d["tipo"] == "aviso":
            if hecho:
                self.n.confirmar_aviso(d["id"])
                self.aviso.mostrar("Le avisé que lo leíste")
            return
        if d["tipo"] == "seguimiento":
            self.n.descartar_seguimiento(d["id"], hecho)
            if hecho:
                self.aviso.mostrar("Listo, ya no lo sigo", lambda: self.n.descartar_seguimiento(d["id"], False))
            return
        hilo = getattr(self, "_hilos_hoy", {}).get(d["id"], []) if d["tipo"] == "correo" else []
        if len(hilo) > 1:                                     # la conversacion entera
            n = self.n.atender_correos(hilo, hecho)
            if hecho:
                self.aviso.mostrar(f"Conversación atendida ({n} correos)", lambda: self.n.atender_correos(hilo, False))
            return
        objeto = self._rec(d["id"]) if d["tipo"] == "rec" else self._correo(d["id"])
        if objeto is None:
            return
        accion = self.n.completar if d["tipo"] == "rec" else self.n.atender_correo
        h = self.n.historial
        antes = h.logros() >= h.meta
        accion(objeto, hecho)
        if hecho:
            from .. import sonidos
            sonidos.tocar(self.n.cfg, "pop")
            pt = punto.toPoint() if hasattr(punto, "toPoint") else punto
            flotar_texto(self, "+1 a la meta", self.lista_hoy.viewport().mapTo(self, pt) + QPoint(-110, 0))
            meta = not antes and h.logros() >= h.meta
            self.aviso.mostrar("¡Meta de hoy cumplida! 🎉" if meta else f"«{d['titulo'][:48]}» listo",
                               lambda: accion(objeto, False))
        self.refrescar_hoy()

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
        if orden == "compromiso":
            from ..compromiso import a_dt
            return sorted(correos, key=lambda c: (a_dt(c.compromiso) or datetime.max, -c.puntaje))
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
        ver = self.n.cfg.ver_correos
        base = {"todos": lambda: self.n.correos, "copia": self.n.correos_opcionales}.get(ver, self.n.correos_pendientes)()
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
        partes = [{"pendientes": "pendientes", "copia": "opcionales (en copia y comunicados)"}.get(
            self.n.cfg.ver_correos, "todos los correos"),
                  dict(ORDENES_CORREO)[self.n.cfg.orden_correos].replace("Ordenar: ", "orden: ")]
        if self.e_filtro.text().strip():
            partes.insert(0, f"filtro «{self.e_filtro.text().strip()}»")
        try:
            conv = None
            if self.n.cfg.agrupar_hilos:
                from ..hilos import agrupar
                grupos = agrupar(cs)
                cs = [c for g in grupos for c in g]           # cada conversacion junta, la mas reciente arriba
                conv = {c.id: (f"{k} ({len(g)} correos)" if len(g) > 1 else str(k))
                        for k, g in enumerate(grupos, start=1) for c in g}
            final = exportar_correos(cs, ruta, self.n.atendidos.datos, " · ".join(partes), conv)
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

    def ver_correos_filtrados(self, texto: str):
        """Abre Correos con un filtro (p. ej. desde «Preparar reunión»), mostrando todos."""
        if not hasattr(self, "e_filtro"):
            return
        self.ir_a("correos")
        if self.seg_ver.actual != "todos":
            self.seg_ver.elegir("todos", False)
            self.n.cfg.ver_correos = "todos"
        self.e_filtro.setText(texto)
        self.refrescar_correos()

    def _cambiar_agrupar(self, si: bool):
        self.n.cfg.agrupar_hilos = si
        self.n.cfg.guardar()
        self.refrescar_correos()
        self.refrescar_hoy()

    def _cambiar_ver(self, clave: str):
        self.n.cfg.ver_correos = clave
        self.n.cfg.guardar()
        self._vista_correos(clave)
        self.refrescar_correos()
        from .modernos import entrar
        entrar(self.panel_enviados if clave == "enviados" else self.t_correos, 6, 160)

    def _rec(self, rid) -> Recordatorio | None:
        return next((r for r in self.n.agenda.mis_recordatorios() if r.id == rid), None)

    def _correo(self, cid) -> Correo | None:
        return next((c for c in self.n.correos if c.id == cid), None)

    @staticmethod
    def opciones_despues() -> list[tuple[str, datetime]]:
        """«Para después»: en 1 hora, esta tarde, mañana 9:00, el lunes 9:00."""
        ahora = datetime.now().replace(second=0, microsecond=0)
        from ..feriados import siguiente_habil
        manana = siguiente_habil(ahora.date())
        lunes = ahora.date() + timedelta(days=(7 - ahora.weekday()) % 7 or 7)
        out = [("En 1 hora", ahora + timedelta(hours=1))]
        if ahora.hour < 15:
            out.append(("Esta tarde (15:00)", ahora.replace(hour=15, minute=0)))
        out.append((f"Mañana 9:00 ({manana:%d/%m})", datetime.combine(manana, datetime.min.time()).replace(hour=9)))
        if ahora.weekday() in (3, 4):
            out.append(("El lunes 9:00", datetime.combine(lunes, datetime.min.time()).replace(hour=9)))
        return out

    def _menu_compromiso(self, menu: QMenu, actual: str | None, aplicar):
        from ..compromiso import opciones, texto
        sub = menu.addMenu(icono_svg("agenda"), "Comprometerme para…" + (f"  ({texto(actual)})" if actual else ""))
        for t, fecha in opciones():
            sub.addAction(t, lambda fecha=fecha: (aplicar(fecha), self.aviso.mostrar(f"Compromiso: {texto(fecha)}")))
        sub.addAction("Elegir fecha…", lambda: self._elegir_compromiso(actual, aplicar))
        if actual:
            sub.addSeparator()
            sub.addAction("Quitar compromiso", lambda: aplicar(None))

    def _elegir_compromiso(self, actual: str | None, aplicar):
        from PySide6.QtWidgets import QCalendarWidget, QDialog, QDialogButtonBox
        d = QDialog(self)
        d.setWindowTitle("Fecha de compromiso")
        d.setStyleSheet(QSS)
        v = QVBoxLayout(d)
        from .estilo import encabezado
        v.addWidget(QLabel(encabezado("Fecha de compromiso", "Elige el día en que te comprometes a cumplirlo")))
        cal = QCalendarWidget()
        cal.setMinimumDate(QDate.currentDate())
        if actual:
            cal.setSelectedDate(QDate.fromString(actual[:10], "yyyy-MM-dd"))
        v.addWidget(cal)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        v.addWidget(bb)
        if d.exec():
            aplicar(cal.selectedDate().toString("yyyy-MM-dd"))

    def _menu_despues(self, menu: QMenu, c: Correo):
        sub = menu.addMenu(icono_svg("recordatorio"), "Para después")
        for texto, cuando in self.opciones_despues():
            sub.addAction(texto, lambda c=c, cuando=cuando: (self.n.para_despues(c, cuando),
                                                             self.aviso.mostrar(f"Vuelve {cuando:%d/%m %H:%M}",
                                                                                lambda: self._volver_ya(c))))

    def _volver_ya(self, c: Correo):
        self.n.pospuestos.quitar(c.id)
        self.n._pendientes_cache = None
        self.n.correos_cambio.emit()
        self.n.datos_cambio.emit()

    def _menu_item_hoy(self, d: dict, pos):
        m = QMenu(self)
        if d["tipo"] == "correo":
            c = self._correo(d["id"])
            if not c:
                return
            m.addAction(icono_svg("abrir"), "Abrir", lambda: self.n.abrir_correo(c))
            if c.preguntas:
                m.addAction(icono_svg("check"), f"Preguntas que te hacen ({len(self.n.preguntas_pendientes(c))} "
                            f"de {len(c.preguntas)} sin responder)…", lambda: self._preguntas(c))
            self._menu_plazo(m, c)
            self._menu_compromiso(m, c.compromiso, lambda f, c=c: self.n.comprometer_correo(c, f))
            m.addAction(icono_svg("tablero"), "Crear caso desde este correo…", lambda: self.nuevo_caso(c))
            if self.n.cfg.carpeta_red:
                m.addAction(icono_svg("equipo"), "Delegar a…",
                            lambda: self._delegar(c, getattr(self, "_hilos_hoy", {}).get(c.id)))
            self._menu_despues(m, c)
            from ..plantillas_respuesta import sugerir
            items = self.n.plantillas_respuesta().items
            sug = sugerir(c, items)
            if sug:
                m.addAction(icono_svg("correo"), f"⭐ Responder con «{sug['nombre']}» (sugerida)",
                            lambda n=sug["nombre"]: self.n.responder_plantilla(c, n))
            sub = m.addMenu(icono_svg("correo"), "Responder con…")
            for p in items:
                sub.addAction(("⭐ " if p is sug else "") + p["nombre"], lambda n=p["nombre"]: self.n.responder_plantilla(c, n))
            for k in c.expedientes[:2]:
                m.addAction(icono_svg("resumen"), f"Ver todo de «{k}»", lambda k=k: self._expedientes(k))
            m.addAction(icono_svg("check"), "Marcar atendido", lambda: self.n.atender_correo(c, True))
            opcionales = self.n.correos_opcionales()
            seccion = opcionales if c in opcionales else self.n.correos_pendientes()
            nombre = "En copia y comunicados" if seccion is opcionales else "Correos por atender"
            if len(seccion) > 1:
                m.addAction(icono_svg("check"), f"Marcar los {len(seccion)} de «{nombre}» como atendidos",
                            lambda: self._atender_lote(seccion, nombre))
        elif d["tipo"] == "rec":
            r = self._rec(d["id"])
            if not r:
                return
            if r.caso:
                m.addAction(icono_svg("recordatorio"), "📞 Promesa al cliente…", lambda: self._promesa(r))
                if r.caso.get("promesa") and not r.caso.get("promesa_cumplida"):
                    m.addAction(icono_svg("check"), "✔ Ya le respondí al cliente", lambda: self.n.cumplir_promesa(r))
            if r.caso and not r.caso.get("seguimiento"):
                if not r.caso.get("tomado"):
                    m.addAction(icono_svg("check"), "✋ Lo tomo", lambda: self.n.tomar_caso(r))
                m.addAction(icono_svg("check"), "Cerrar caso…", lambda: self._cerrar_caso(r))
                m.addSeparator()
            m.addAction(icono_svg("hoy"), "Detalle y pasos", lambda: self.abrir_detalle(r))
            self._menu_compromiso(m, r.compromiso, lambda f, r=r: self.n.comprometer(r, f))
            m.addAction(icono_svg("recordatorio"), "Posponer 1 hora", lambda: self.n.posponer(r, 60))
            m.addAction(icono_svg("agenda"), "Pasar a mañana", lambda: self._rec_a_manana(r))
            if not r.es_reunion:
                if r.en_curso:
                    m.addAction(icono_svg("hoy"), "Quitar de «En curso»", lambda: self.n.poner_en_curso(r, False))
                else:
                    m.addAction(icono_svg("hoy"), "🔵 Marcar «En curso» (ya la estoy atendiendo)",
                                lambda: (self.n.poner_en_curso(r, True), self.aviso.mostrar(f"En curso: «{r.titulo[:40]}»")))
            if self.n.cfg.carpeta_red and not r.es_reunion and (r.aprobacion or {}).get("estado") != "pendiente":
                m.addAction(icono_svg("check"), "Pedir visto bueno a mi supervisor…", lambda: self._pedir_visto_bueno(r))
            from .delegar import menu_tarea
            m.addSeparator()
            menu_tarea(self, m, r)
            m.addSeparator()
            m.addAction(icono_svg("check"), "Marcar hecho", lambda: self.n.completar(r, True))
        elif d["tipo"] == "seguimiento":
            m.addAction(icono_svg("enviado"), "Insistir", lambda: self.n.insistir(d["id"]))
            m.addAction(icono_svg("recordatorio"), "Recordármelo en 2 días", lambda: self.n.posponer_seguimiento(d["id"], 2))
            m.addAction(icono_svg("check"), "Ya respondieron", lambda: self.n.descartar_seguimiento(d["id"]))
        elif d["tipo"] == "aviso":
            m.addAction(icono_svg("check"), "Entendido", lambda: self.n.confirmar_aviso(d["id"]))
        m.exec(pos)

    def _preguntas(self, c):
        from .preguntas import DialogoPreguntas
        DialogoPreguntas(self.n, c, self).exec()
        self.refrescar_hoy()

    def _menu_plazo(self, m, c):
        if c.plazo and not c.compromiso:
            from datetime import date as _d
            f = _d.fromisoformat(c.plazo)
            m.addAction(icono_svg("agenda"), f"Comprometerme para el {f:%d/%m} (lo pide: «{c.plazo_frase[:30]}»)",
                        lambda: (self.n.comprometer_correo(c, c.plazo),
                                 self.aviso.mostrar(f"Compromiso para el {f:%d/%m}")))

    def _delegar(self, c, grupo: list | None = None):
        from .delegar import delegar
        if delegar(self.n, c, self, self.aviso):
            resto = [x for x in (grupo or []) if x.id != c.id]
            if resto:                                   # delegar la conversacion: el resto tambien queda atendido
                self.n.atender_correos(resto, True)

    def _preguntas_sel(self):
        c = self._correo_sel()
        if not c.preguntas:
            QMessageBox.information(self, "Preguntas", "No encontré preguntas ni pedidos en el texto de este correo.")
            return
        self._preguntas(c)

    def _resumen_opcionales(self):
        from .opcionales import DialogoOpcionales
        DialogoOpcionales(self.n, self).exec()

    def _tiempos_respuesta(self):
        from .respuesta import DialogoRespuesta
        DialogoRespuesta(self.n, self).exec()

    def _delegar_sel(self):
        i = self.t_correos.currentIndex()
        f = self.m_correos.fila(i.row()) if i.isValid() else None
        if f:
            self._delegar(f.correo, f.grupo)

    def _atender_lote(self, correos: list, nombre: str):
        if QMessageBox.question(self, "Atender", f"¿Marcar los {len(correos)} correos de «{nombre}» como atendidos?") \
                != QMessageBox.Yes:
            return
        n = self.n.atender_correos(correos, True)
        self.aviso.mostrar(f"{n} correo(s) atendido(s)", lambda: self.n.atender_correos(correos, False))

    def _rec_a_manana(self, r: Recordatorio):
        cuando = self.opciones_despues()[-1][1] if datetime.now().weekday() in (3, 4) else \
            next(c for t, c in self.opciones_despues() if t.startswith("Mañana"))
        try:
            h, mi = (int(x) for x in self.n.cfg.jornada_inicio.split(":")[:2])
            cuando = cuando.replace(hour=h, minute=mi)
        except ValueError:
            pass
        r.fecha = cuando.isoformat()
        r.notificado = False
        r.pospuesto_hasta = None
        self.n.guardar(r)
        self.n._cambio()
        self.aviso.mostrar(f"«{r.titulo[:40]}» pasó al {cuando:%d/%m %H:%M}")

    def _abrir_item_hoy(self, d: dict):
        if d.get("tipo") == "objetivo":
            self._objetivos()
            return
        if d.get("tipo") == "aviso":
            a = next((x for x in self.n.avisos_pendientes if x["id"] == d["id"]), None)
            if a:
                from .avisos_acta import responder_aviso
                responder_aviso(self.n, a, self)
            return
        if d.get("tipo") == "seguimiento":
            self.n.insistir(d["id"])
            return
        if d.get("tipo") == "correo":
            c = self._correo(d["id"])
            if c:
                self.n.abrir_correo(c)
        elif d.get("tipo") == "rec":
            r = self._rec(d["id"])
            if r:
                self.abrir_detalle(r)

    def abrir_detalle(self, r: Recordatorio):
        from .detalle import DialogoDetalle
        DialogoDetalle(self.n, r, _fecha_txt(r), self).exec()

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
        from .modernos import Segmentos
        self.seg_ver = Segmentos([("pendientes", "Pendientes", "#188A5C"), ("copia", "Opcionales", "#3E7CB1"),
                                  ("todos", "Todos", "#3D5F4C"), ("enviados", "Esperando respuesta", "#C6821E")])
        self.seg_ver.botones["enviados"].setToolTip("Tus enviados: cuánto llevan esperando respuesta y cuánto suele "
                                                    "tardar cada persona en responderte")
        self.seg_ver.botones["pendientes"].setToolTip("Dirigidos a ti y por atender")
        self.seg_ver.botones["copia"].setToolTip("En copia, enviados a un grupo, comunicados, cumpleaños, noreply…: "
                                                 "secundarios")
        self.seg_ver.botones["todos"].setToolTip("Todos los correos leídos del periodo")
        ver = self.n.cfg.ver_correos if self.n.cfg.ver_correos in self.seg_ver.botones else "pendientes"
        self.seg_ver.elegir(ver, False)
        self.seg_ver.elegido.connect(self._cambiar_ver)
        self.c_orden_correos = self._combo_orden()
        self.e_filtro = QLineEdit(placeholderText="Filtrar por asunto o remitente…")
        self.e_filtro.addAction(icono_svg("buscar", "#6B8A78", 16), QLineEdit.LeadingPosition)
        self.e_filtro.setClearButtonEnabled(True)
        self.e_filtro.setMinimumWidth(220)
        from PySide6.QtCore import QTimer
        self._t_filtro = QTimer(self, singleShot=True, interval=220, timeout=self.refrescar_correos)
        self.e_filtro.textChanged.connect(lambda _: self._t_filtro.start())   # espera a que termines de escribir
        v.addWidget(_fila(self.seg_ver, "stretch"))
        self._fila_filtro_correos = _fila(self.e_filtro, self.c_orden_correos)
        v.addWidget(self._fila_filtro_correos)
        from PySide6.QtWidgets import QTableView
        from .modelo_correos import ModeloCorreos
        self.m_correos = ModeloCorreos(self)
        self.t_correos = QTableView()
        self.t_correos.setModel(self.m_correos)
        self.t_correos.setWordWrap(False)
        self.t_correos.verticalHeader().setDefaultSectionSize(26)
        self.t_correos.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.t_correos.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t_correos.setSelectionMode(QAbstractItemView.ExtendedSelection)     # Ctrl/Shift + clic, Ctrl+A
        self.t_correos.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t_correos.verticalHeader().hide()
        self.t_correos.setAlternatingRowColors(True)
        self.t_correos.setShowGrid(False)
        self.t_correos.verticalHeader().setDefaultSectionSize(34)
        self.t_correos.doubleClicked.connect(lambda *_: self._correo_sel() and
                                             self.n.abrir_correo(self._correo_sel()))
        self.t_correos.clicked.connect(self._clic_correo)
        v.addWidget(self.t_correos)
        b_act = _boton_ic("Revisar", "refrescar", tip="Volver a leer los buzones ahora")
        b_rec = _boton_ic("Recordármelo", "recordatorio", False)
        b_ok = _boton_ic("Atendido", "check")
        b_abrir = _boton_ic("Abrir", "abrir")
        b_despues = _boton_ic("Para después", "recordatorio")
        b_despues.setToolTip("Esconde el correo y lo vuelve a mostrar a la hora que elijas")
        self._menu_desp = QMenu(b_despues)
        self._menu_desp.aboutToShow.connect(self._llenar_menu_despues)
        b_despues.setMenu(self._menu_desp)
        b_plant = _boton_ic("Responder con…", "correo")
        b_plant.setToolTip("Abre una respuesta ya escrita con una plantilla y marca el correo como atendido")
        self._menu_plant = QMenu(b_plant)
        self._menu_plant.aboutToShow.connect(self._llenar_menu_plantillas)
        b_plant.setMenu(self._menu_plant)
        b_excel = _boton_ic("Excel", "avance")
        b_excel.setToolTip("Exporta exactamente lo que ves: con el filtro, el «Mostrar» y el orden actuales")
        b_excel.clicked.connect(self._exportar_excel)
        b_diag = _boton_ic("¿Falta uno?", "buscar")
        b_diag.setToolTip("Muestra qué carpetas leí y desde qué fecha")
        b_diag.clicked.connect(self._diagnostico_correo)
        b_act.clicked.connect(self.n.revisar_correo)
        b_rec.clicked.connect(self._recordar_correo)
        b_ok.clicked.connect(self._atender_seleccionados)
        b_ok.setToolTip("Marca como atendidos los correos seleccionados (Ctrl o Shift + clic para elegir varios)")
        b_todos = _boton_ic("Atender todos", "check")
        b_todos.setToolTip("Marca como atendidos todos los correos que ves con el filtro actual")
        b_todos.clicked.connect(self._atender_visibles)
        b_abrir.clicked.connect(lambda: self._correo_sel() and self.n.abrir_correo(self._correo_sel()))
        self.l_correo_est = QLabel(objectName="sub", wordWrap=True)
        b_mas = _boton_ic("Más", "mas")
        menu_mas = QMenu(b_mas)
        self._menu_comp = menu_mas.addMenu(icono_svg("agenda"), "Comprometerme para…")
        self._menu_comp.aboutToShow.connect(self._llenar_menu_comp)
        menu_mas.addAction(icono_svg("recordatorio"), "Recordármelo en…", self._recordar_correo)
        menu_mas.addAction(icono_svg("tablero"), "Crear caso desde este correo…",
                           lambda: self._correo_sel() and self.nuevo_caso(self._correo_sel()))
        menu_mas.addAction(icono_svg("equipo"), "Delegar a alguien del equipo…", self._delegar_sel)
        menu_mas.addAction(icono_svg("resumen"), "Expediente del correo…",
                           lambda: self._expedientes(self._correo_sel().expedientes[0]
                                                     if self._correo_sel() and self._correo_sel().expedientes else ""))
        menu_mas.addAction(icono_svg("check"), "Preguntas que me hacen…",
                           lambda: self._correo_sel() and self._preguntas_sel())
        menu_mas.addSeparator()
        menu_mas.addAction(icono_svg("resumen"), "Resumen de opcionales de la semana…", self._resumen_opcionales)
        menu_mas.addAction(icono_svg("avance"), "Tiempos de respuesta…", self._tiempos_respuesta)
        menu_mas.addSeparator()
        self._acc_agrupar = menu_mas.addAction("Agrupar por conversación")
        self._acc_agrupar.setCheckable(True)
        self._acc_agrupar.setChecked(self.n.cfg.agrupar_hilos)
        self._acc_agrupar.toggled.connect(self._cambiar_agrupar)
        menu_mas.addAction("Desplegar todas las conversaciones", lambda: self.m_correos.abrir_todas(True))
        menu_mas.addAction("Plegar todas las conversaciones", lambda: self.m_correos.abrir_todas(False))
        menu_mas.addSeparator()
        menu_mas.addAction(icono_svg("avance"), "Exportar a Excel", self._exportar_excel)
        menu_mas.addAction(icono_svg("buscar"), "¿Falta un correo?", self._diagnostico_correo)
        b_mas.setMenu(menu_mas)
        b_ok.setText(" Atendido")
        b_despues.setText(" Después")
        b_plant.setText(" Responder")
        self._fila_botones_correos = _fila(b_act, b_ok, b_todos, b_abrir, b_despues, b_plant, "stretch", b_mas)
        v.addWidget(self._fila_botones_correos)
        v.addWidget(self.l_correo_est)
        from .enviados import PanelEnviados
        self.panel_enviados = PanelEnviados(self.n, self.aviso)
        v.addWidget(self.panel_enviados, 1)
        self._vista_correos(ver)
        return w

    def _vista_correos(self, clave: str):
        """«Esperando respuesta» reemplaza la tabla de recibidos por la de enviados."""
        enviados = clave == "enviados"
        for w in (self._fila_filtro_correos, self.t_correos, self._fila_botones_correos, self.l_correo_est):
            w.setVisible(not enviados)
        self.panel_enviados.setVisible(enviados)
        if enviados:
            self.panel_enviados.refrescar()

    def _llenar_menu_comp(self):
        from ..compromiso import opciones
        m = self._menu_comp
        m.clear()
        cs = self._correos_sel()
        if not cs:
            m.addAction("Elige uno o varios correos").setEnabled(False)
            return
        if len(cs) == 1 and cs[0].plazo and not cs[0].compromiso:
            from datetime import date as _d
            f = _d.fromisoformat(cs[0].plazo)
            m.addAction(f"El {f:%d/%m} (lo pide el correo: «{cs[0].plazo_frase[:30]}»)",
                        lambda c=cs[0]: self.n.comprometer_correo(c, c.plazo))
            m.addSeparator()

        def aplicar(f, cs=cs):
            for c in cs:
                self.n.comprometer_correo(c, f)
        for t, fecha in opciones():
            m.addAction(t, lambda fecha=fecha: aplicar(fecha))
        m.addAction("Elegir fecha…", lambda: self._elegir_compromiso(cs[0].compromiso, aplicar))
        if any(c.compromiso for c in cs):
            m.addSeparator()
            m.addAction("Quitar compromiso", lambda: aplicar(None))

    def _llenar_menu_despues(self):
        self._menu_desp.clear()
        c = self._correo_sel()
        if c is None:
            self._menu_desp.addAction("Elige un correo de la lista").setEnabled(False)
            return
        for texto, cuando in self.opciones_despues():
            self._menu_desp.addAction(texto, lambda c=c, cuando=cuando: self.n.para_despues(c, cuando))

    def _llenar_menu_plantillas(self):
        self._menu_plant.clear()
        c = self._correo_sel()
        if c is None:
            self._menu_plant.addAction("Elige un correo de la lista").setEnabled(False)
            return
        from ..plantillas_respuesta import sugerir, tipo_de
        items = self.n.plantillas_respuesta().items
        sug = sugerir(c, items)
        if sug:
            self._menu_plant.addAction(f"⭐ {sug['nombre']}  (sugerida para una {tipo_de(c)})",
                                       lambda n=sug["nombre"], c=c: self.n.responder_plantilla(c, n))
            self._menu_plant.addSeparator()
        for p in items:
            if p is not sug:
                self._menu_plant.addAction(p["nombre"], lambda n=p["nombre"], c=c: self.n.responder_plantilla(c, n))
        self._menu_plant.addSeparator()
        self._menu_plant.addAction("Editar plantillas…", self.pedir_plantillas.emit)

    def _correos_sel(self) -> list[Correo]:
        """Correos elegidos; una fila de conversacion cuenta como todos sus correos."""
        filas = sorted({i.row() for i in self.t_correos.selectionModel().selectedRows()})
        vistos, out = set(), []
        for r in filas:
            for c in self.m_correos.grupo(r):
                if c.id not in vistos:
                    vistos.add(c.id)
                    out.append(c)
        return out

    def _clic_correo(self, indice):
        """Clic en ▸ / ▾ (a la izquierda del asunto): despliega o pliega la conversacion."""
        from PySide6.QtGui import QCursor
        from .modelo_correos import ANCHO_FLECHA
        if indice.column() != 1:
            return
        f = self.m_correos.fila(indice.row())
        if f is None or not f.es_conversacion:
            return
        x = self.t_correos.viewport().mapFromGlobal(QCursor.pos()).x()
        if x - self.t_correos.visualRect(indice).left() <= ANCHO_FLECHA:
            clave = f.clave
            self.m_correos.alternar(indice.row())
            fila = next((i for i, g in enumerate(self.m_correos.filas) if g.clave == clave and not g.hijo), -1)
            if fila >= 0:
                self.t_correos.selectRow(fila)

    def _atender_seleccionados(self):
        cs = self._correos_sel()
        if not cs:
            return
        n = self.n.atender_correos(cs, True)
        self.aviso.mostrar(f"{n} correo(s) atendido(s)", lambda cs=cs: self.n.atender_correos(cs, False))

    def _atender_visibles(self):
        cs = [c for c in self._correos_visibles() if c.id not in self.n.atendidos]
        if not cs:
            return
        if len(cs) > 1 and QMessageBox.question(
                self, "Atender todos", f"¿Marcar como atendidos los {len(cs)} correos que estás viendo?") != QMessageBox.Yes:
            return
        n = self.n.atender_correos(cs, True)
        self.aviso.mostrar(f"{n} correo(s) atendido(s)", lambda cs=cs: self.n.atender_correos(cs, False))

    def _correo_sel(self) -> Correo | None:
        i = self.t_correos.currentIndex()
        return self.m_correos.correo(i.row()) if i.isValid() else None

    def _recordar_correo(self):
        c = self._correo_sel()
        if not c:
            return
        ya = self.n.tarea_de_correo(c)
        if ya and QMessageBox.question(self, "Recordatorio", f"Este correo ya es la tarea «{ya.titulo}»"
                                       + (f" (delegada a {ya.delegado.get('nombre')})" if ya.delegado else "")
                                       + ".\n¿Crear otro recordatorio igual?") != QMessageBox.Yes:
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
        self.m_correos.poner(cs, set(self.n.atendidos.datos), self.n.cfg.agrupar_hilos)   # tabla virtual: instantaneo
        esperando = sum(1 for x in getattr(self.n, "bandeja_enviados", []) if x.estado in ("reciente", "esperando",
                                                                                              "atrasado"))
        self.seg_ver.poner_cuentas({"pendientes": len(self.n.correos_pendientes()),
                                    "copia": len(self.n.correos_opcionales()), "todos": len(self.n.correos),
                                    "enviados": esperando})
        if getattr(self, "panel_enviados", None) is not None and self.panel_enviados.isVisible():
            self.panel_enviados.refrescar()
        if sel is not None:
            fila = self.m_correos.fila_de(sel.id)
            if fila >= 0:
                self.t_correos.selectRow(fila)
        self._mostrar_estado_correo()
        dias = self.n.cfg.dias_correos
        periodo = f"últimos {dias} días" if dias else "últimos correos"
        estado = getattr(self.n, "estado_correo", "")
        self.l_correo_est.setStyleSheet("color:#C0433C" if estado.startswith("No pude") else "")
        filtro = f"{len(cs)} coinciden con «{self.e_filtro.text().strip()}» · " if self.e_filtro.text().strip() else ""
        if self.n.cfg.agrupar_hilos and self.m_correos.conversaciones < len(cs):
            filtro += f"{len(cs)} correos en {self.m_correos.conversaciones} conversaciones · "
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
        b = _boton_ic("Generar resumen ahora", "refrescar")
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
        from ..repetir import REGLAS
        self.c_repetir = QComboBox()
        for k, t in REGLAS:
            self.c_repetir.addItem(t, k)
        self.c_repetir.setToolTip("Al marcarlo como hecho, se programa solo el siguiente")
        f.addRow("Repetir:", self.c_repetir)
        from PySide6.QtWidgets import QDateEdit
        self.k_comp = QCheckBox("Comprometido para")
        self.e_comp = QDateEdit(QDate.currentDate().addDays(1), calendarPopup=True)
        self.e_comp.setDisplayFormat("dd/MM/yyyy")
        self.e_comp.setEnabled(False)
        self.k_comp.toggled.connect(self.e_comp.setEnabled)
        self.k_comp.setToolTip("Fecha en que te comprometiste a entregarlo (aparte de la hora del aviso)")
        f.addRow(self.k_comp, self.e_comp)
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
        self.t_recs.setShowGrid(False)
        self.t_recs.verticalHeader().setDefaultSectionSize(34)
        self.t_recs.doubleClicked.connect(lambda *_: self._rec_sel() and self.abrir_detalle(self._rec_sel()))
        v.addWidget(self.t_recs)
        b1, b2, b3 = _boton_ic("Hecho / reabrir", "check"), _boton_ic("Posponer 10 min", "recordatorio"), _boton_ic("Eliminar", "cerrar")
        b4 = _boton_ic("Agregar a Google", "agenda")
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
        from ..repetir import normalizar as regla_de
        repetir = self.c_repetir.currentData() or ""
        if repetir and not fecha:
            QMessageBox.information(self, "Repetir", "Un recordatorio que se repite necesita fecha y hora.")
            return
        repetir = regla_de(repetir, self.e_fecha.dateTime().toPython()) if repetir else ""
        compromiso = self.e_comp.date().toString("yyyy-MM-dd") if self.k_comp.isChecked() else None
        self.n.crear(t, destinos, detalle=self.e_detalle.toPlainText().strip(), fecha=fecha,
                     prioridad=self.c_prio.currentData(), repetir=repetir, compromiso=compromiso)
        self.c_repetir.setCurrentIndex(0)
        self.k_comp.setChecked(False)
        self.e_titulo.clear()
        self.e_detalle.clear()

    def _rec_sel(self) -> Recordatorio | None:
        r = self.t_recs.currentRow()
        it = self.t_recs.item(r, 0) if r >= 0 else None
        return self._rec(it.data(ROL_REC)) if it else None

    def _eliminar_rec(self):
        r = self._rec_sel()
        if not r:
            return
        if r.externo:                            # reunion sincronizada: el original es de su calendario
            from ..espejo import NOMBRE
            cal = NOMBRE.get(r.externo.get("fuente"), "su calendario")
            texto = (f"¿Quitar «{r.titulo}» de Enaap?\n\nNo volverá a aparecer en Enaap, pero la reunión "
                     f"sigue en {cal}. Si quieres cancelarla para todos, hazlo en {cal}.")
        else:
            texto = f"¿Eliminar «{r.titulo}» de todos los lugares enlazados?"
        if QMessageBox.question(self, "Eliminar", texto) == QMessageBox.Yes:
            self.n.eliminar(r)

    def refrescar_recs(self):
        recs = self.n.recordatorios()
        self.t_recs.setRowCount(len(recs))
        for i, r in enumerate(recs):
            if r.repetir:
                from ..repetir import describir
                cuando_txt = f"{_fecha_txt(r) or '—'} · ↻ {describir(r.repetir)}"
            else:
                cuando_txt = _fecha_txt(r) or "—"
            vals = [r.titulo, cuando_txt, NOMBRE_PRIORIDAD[r.prioridad],
                    ("vencido" if r.vencido else ("en curso" if r.pendiente and r.en_curso else r.estado)), _enlaces_txt(r), r.origen]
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
        from PySide6.QtWidgets import QStackedWidget
        from .linea_tiempo import VistaLinea
        from .modernos import Segmentos, entrar
        exterior = QWidget()
        ev = QVBoxLayout(exterior)
        ev.setContentsMargins(0, 0, 0, 0)
        ev.setSpacing(12)
        self.seg_equipo = Segmentos([("linea", "Línea de tiempo", ""), ("lista", "Lista por persona", "")])
        ev.addWidget(self.seg_equipo, 0, Qt.AlignLeft)
        self.pila_equipo = QStackedWidget()
        ev.addWidget(self.pila_equipo, 1)
        self.linea_equipo = VistaLinea(self.n, self.aviso, "personas")
        self.pila_equipo.addWidget(self.linea_equipo)
        self.seg_equipo.elegido.connect(lambda k: (self.pila_equipo.setCurrentIndex(0 if k == "linea" else 1),
                                                   entrar(self.pila_equipo.currentWidget(), 8, 200)))
        w = QWidget()
        self.pila_equipo.addWidget(w)
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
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
        self.t_equipo.setToolTip("Doble clic: ver detalle y comentar en su bitácora")
        self.t_equipo.cellDoubleClicked.connect(lambda f, _c: self._detalle_equipo(f))
        dv.addWidget(self.t_equipo)
        b_re = _boton_ic("Reasignar a…", "abrir", False)
        b_nuevo = _boton_ic("Nueva tarea", "mas")
        b_nuevo.setToolTip("Crear una tarea en la agenda de esta persona")
        b_mio = _boton_ic("Pasarle una mía", "equipo")
        b_mio.setToolTip("Reasignar una de tus tareas a esta persona")
        b_act = _boton_ic("", "refrescar", tip="Actualizar")
        b_re.clicked.connect(self._reasignar)
        self._b_reconocer = _boton_ic("Reconocer", "check")
        self._b_reconocer.setToolTip("Envía un «¡Bien hecho!» a esta persona (por la tarea elegida, si hay una)")
        self._b_reconocer.clicked.connect(self._reconocer_equipo)
        b_nuevo.clicked.connect(self._tarea_para)
        b_mio.clicked.connect(self._reasignar_mio)
        b_act.clicked.connect(self.n.refrescar_equipo)
        dv.addWidget(_fila(b_re, b_nuevo, b_mio, self._b_reconocer, "stretch", b_act))
        sp.addWidget(der)
        sp.setSizes([240, 640])
        v.addWidget(sp)
        self.l_equipo_est = QLabel(objectName="sub")
        v.addWidget(self.l_equipo_est)
        return exterior

    def refrescar_equipo(self):
        if hasattr(self, "tablero") and self.tabs.currentWidget() is self.tablero:
            self.tablero.refrescar()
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
        self._poner_sub(self._subtitulo(""))

    def _agenda_de(self, usuario: str):
        """Desde el tablero: abre «Agenda del equipo» con esa persona elegida."""
        self.ir_a("equipo")
        for i in range(self.l_usuarios.count()):
            it = self.l_usuarios.item(i)
            if (it.data(Qt.UserRole) or {}).get("usuario") == usuario:
                self.l_usuarios.setCurrentItem(it)
                break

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
            n_com = len(r.bitacora or [])
            for j, val in enumerate([r.titulo + (f"  💬{n_com}" if n_com else ""), _fecha_txt(r) or "—",
                                     NOMBRE_PRIORIDAD[r.prioridad], "vencido" if r.vencido else ("en curso" if r.pendiente and r.en_curso
                                                                                  else r.estado),
                                     r.creado_por_nombre]):
                it = QTableWidgetItem(val)
                if n_com and j == 0:
                    u_c = r.bitacora[-1]
                    it.setToolTip(f"Último comentario ({u_c.get('por_nombre', '')}): {u_c.get('texto', '')}")
                if j == 2:
                    it.setForeground(QColor(COLOR_PRIORIDAD[r.prioridad]))
                self.t_equipo.setItem(i, j, it)

    def _reconocer_equipo(self):
        u = self._usuario_sel()
        if not u:
            return
        fila = self.t_equipo.currentRow()
        recs = getattr(self, "_recs_equipo", [])
        tarea = recs[fila].titulo if 0 <= fila < len(recs) else ""
        from .reconocer import pedir_reconocimiento
        pedir_reconocimiento(self.n, u["usuario"], u.get("nombre") or u["usuario"], tarea, self)

    def _detalle_equipo(self, fila: int):
        recs = getattr(self, "_recs_equipo", [])
        if not (0 <= fila < len(recs)):
            return
        r = recs[fila]
        from .detalle import DialogoDetalle
        ajena = bool(r.asignado_a and r.asignado_a != self.n.cfg.usuario)
        DialogoDetalle(self.n, r, _fecha_txt(r), self, ajena=ajena).exec()
        self.refrescar_agenda_usuario()

    def _elegir_destino(self, excluir: str = "") -> dict | None:
        opciones = [u for u in self.n.usuarios_red if u["usuario"] != excluir and
                    (u.get("perfil") in self.n.cfg.permisos["ver_agenda_de"] or u["usuario"] == self.n.cfg.usuario)]
        if not opciones:
            QMessageBox.information(self, "Reasignar", "No hay otros usuarios disponibles.")
            return None
        etiquetas = [f"{u['nombre']} ({u['usuario']}) — {NOMBRE_PERFIL.get(u.get('perfil'), '')}" for u in opciones]
        elec, ok = QInputDialog.getItem(self, "Reasignar", "¿A quién se lo asigno?", etiquetas, 0, False)
        return opciones[etiquetas.index(elec)] if ok else None

    def reasignar_rec(self, rec):
        """Reasignar una tarea de otra persona (p. ej. desde un escalamiento)."""
        dest = self._elegir_destino(excluir=rec.asignado_a)
        if dest:
            self.n.reasignar(rec, dest["usuario"], dest["nombre"])
            self.aviso.mostrar(f"Reasignando «{rec.titulo[:40]}» a {dest['nombre']}…")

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
        self.form = FormAjustes(self.n.cfg)          # trae su propia navegacion y desplazamiento
        self.form.nucleo = self.n
        self.form.guardado.connect(self._ajustes_guardados)
        self.form.conectar_google.connect(self._conectar_google)
        return self.form

    def _ajustes_guardados(self, cfg):
        self.n.aplicar_config(cfg)
        self.n.reclasificar_correos()
        self.ajustes_cambiados(cfg)
        QMessageBox.information(self, "Agente Enaap", "Configuración guardada.")
        self._construir_tabs()
        self.ir_a("ajustes")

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
            self._ajustar_fila2_hoy()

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
        self._actualizar_insignias()                 # los contadores del menu, en cualquier pestaña

    def _refrescar_pestana(self, w):
        sucias = getattr(self, "_pestanas_sucias", set())
        if w is getattr(self, "w_hoy", None) and "hoy" in sucias:
            sucias.discard("hoy")
            self.refrescar_hoy()
        elif w is getattr(self, "w_recs", None) and "recs" in sucias:
            sucias.discard("recs")
            self.refrescar_recs()
        elif w is getattr(self, "tablero", None):
            self.tablero.refrescar()
        elif w is getattr(self, "w_correos", None) and "correos" in sucias:
            sucias.discard("correos")
            self.refrescar_correos()
