"""Formulario de configuracion (se usa en el asistente inicial y en el panel)."""

from __future__ import annotations

import html
import sys
import threading

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from .. import netshare
from ..config import NOMBRE_PERFIL, PERFILES, SHARE_HOST_DEFAULT, Config
from ..storage import CarpetaCompartida


def _fila(*ws) -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    for x in ws:
        if x == "stretch":
            h.addStretch(1)
        else:
            h.addWidget(x)
    return w


def _boton(texto: str, secundario: bool = True) -> QPushButton:
    b = QPushButton(texto)
    b.setProperty("secundario", secundario)
    b.setCursor(Qt.PointingHandCursor)
    return b


SECCIONES = [
    ("perfil", "Perfil", "Tu nombre y tu rol en el equipo", "equipo"),
    ("equipo", "Equipo y red", "Carpeta compartida del equipo", "tablero"),
    ("correo", "Correo", "Cuentas, prioridades y opcionales", "correo"),
    ("calendarios", "Calendarios", "Google Calendar y sincronizar agendas", "agenda"),
    ("jornada", "Jornada", "Horario, feriados, plan y cierre", "hoy"),
    ("productividad", "Productividad", "Reuniones, bloqueos y objetivos", "foco"),
    ("casos", "Casos", "Plazos, días de trabajo y cobertura", "recordatorio"),
    ("alertas", "Bienestar y avisos", "Pulso, pausas y correos automáticos", "resumen"),
    ("metas", "Racha y metas", "Meta diaria y concentración", "avance"),
    ("apariencia", "Apariencia", "Tema de la ventana y fondo", "resumen"),
    ("avatar", "Avatar y disfraces", "Tamaño, sonidos y módulos", "disfraz"),
    ("respaldo", "Copia de seguridad", "Respaldos y restauración", "refrescar"),
    ("actualizaciones", "Actualizaciones", "Versión y mejoras nuevas", "avance"),
    ("estado", "Estado de Enaap", "Qué funciona y qué no", "resumen"),
]

QSS_AJUSTES = """
QFrame#navcfg { background: #FFFFFF; border-right: 1px solid #E3ECE6; }
QFrame#itemcfg { background: transparent; border: 1px solid transparent; border-radius: 14px; }
QFrame#itemcfg:hover { background: #F4F8F5; }
QFrame#itemcfg[activo="true"] { background: #E3F1E8; border: 1px solid #CFE6D7; }
QLabel#itemtit { font-size: 14px; font-weight: 700; color: #16301F; background: transparent; }
QLabel#itemsub { font-size: 11px; color: #5C7A69; background: transparent; }
QLabel#cfgtitulo { font-size: 24px; font-weight: 800; color: #16301F; }
QLabel#cfgsub { font-size: 13px; color: #4A7560; }
QFrame#barracfg { background: #FFFFFF; border-top: 1px solid #E3ECE6; }
QGroupBox { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 18px; margin-top: 14px;
            padding: 46px 20px 16px 20px; font-size: 15px; font-weight: 800; }
QGroupBox QLabel, QGroupBox QCheckBox, QGroupBox QRadioButton, QGroupBox QLineEdit, QGroupBox QComboBox,
QGroupBox QSpinBox, QGroupBox QTimeEdit, QGroupBox QListWidget, QGroupBox QTableWidget, QGroupBox QPlainTextEdit {
            font-size: 13px; font-weight: 500; }
QGroupBox QPushButton { font-size: 13px; font-weight: 600; }
QGroupBox QLabel#sub { color: #5C7A69; font-size: 12px; }
QGroupBox::title { subcontrol-origin: padding; subcontrol-position: top left; left: 20px; top: 16px;
                   padding: 0; color: #0D5A3C; }
QFrame#resultado { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 12px; }
QFrame#resultado:hover { background: #F4F8F5; }
"""


class _ItemNav(QFrame):
    """Tarjeta de la navegacion de Configuracion: icono, titulo y descripcion."""
    clic = Signal(str)

    def __init__(self, clave: str, titulo: str, sub: str, icono: str):
        super().__init__()
        from .iconos import icono as svg
        self.clave = clave
        self.setObjectName("itemcfg")
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 9, 12, 9)
        h.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(svg(icono, "#188A5C", 20).pixmap(20, 20))
        ic.setFixedSize(34, 34)
        ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet("background: #E3F1E8; border-radius: 10px;")
        h.addWidget(ic)
        v = QVBoxLayout()
        v.setSpacing(1)
        t = QLabel(titulo, objectName="itemtit")
        d = QLabel(sub, objectName="itemsub")
        d.setWordWrap(True)
        v.addWidget(t)
        v.addWidget(d)
        h.addLayout(v, 1)

    def activar(self, si: bool):
        self.setProperty("activo", si)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, e):
        self.clic.emit(self.clave)
        super().mousePressEvent(e)


class FormAjustes(QWidget):
    guardado = Signal(object)
    conectar_google = Signal()
    cuentas_listas = Signal(list, list)        # (cuentas, avisos) desde el hilo de busqueda

    def __init__(self, cfg: Config, asistente: bool = False):
        super().__init__()
        self.cfg = cfg
        self.asistente = asistente
        self._secciones: dict[str, list] = {}

        def poner(seccion: str, tarjeta: QWidget) -> None:
            self._secciones.setdefault(seccion, []).append(tarjeta)

        # --- identidad ----------------------------------------------------------
        g = QGroupBox("Identidad")
        f = QFormLayout(g)
        self.e_nombre = QLineEdit(cfg.nombre or cfg.usuario.title())
        self.e_nombre.setPlaceholderText("¿Cómo te llamo?")
        f.addRow("Tu nombre:", self.e_nombre)
        f.addRow("Usuario de Windows:", QLabel(f"<b>{cfg.usuario}</b>"))
        self.c_perfil = QComboBox()
        for p in PERFILES:
            self.c_perfil.addItem(NOMBRE_PERFIL[p], p)
        self.c_perfil.setCurrentIndex(PERFILES.index(cfg.perfil))
        self.l_perfil_fijo = QLabel("", objectName="sub")
        f.addRow("Perfil:", _fila(self.c_perfil, self.l_perfil_fijo))
        poner("perfil", g)

        # --- carpeta de red ----------------------------------------------------
        g = QGroupBox("Carpeta compartida en red")
        f = QFormLayout(g)
        self.e_host = QLineEdit(SHARE_HOST_DEFAULT)
        self.b_buscar = _boton("Buscar carpetas")
        self.c_recursos = QComboBox()
        self.c_recursos.setMinimumWidth(160)
        self.c_recursos.setPlaceholderText("(recursos del servidor)")
        f.addRow("Servidor:", _fila(self.e_host, self.b_buscar, self.c_recursos))
        self.e_carpeta = QLineEdit(cfg.carpeta_red or netshare.ruta_unc(SHARE_HOST_DEFAULT))
        self.b_examinar = _boton("Examinar…")
        self.b_probar = _boton("Probar")
        f.addRow("Carpeta:", _fila(self.e_carpeta, self.b_examinar, self.b_probar))
        self.l_red = QLabel("", objectName="sub", wordWrap=True)
        f.addRow("", self.l_red)
        poner("equipo", g)

        # --- correo --------------------------------------------------------------
        self.g_correo = QGroupBox("Cuentas de correo")
        f = QFormLayout(self.g_correo)
        # Lista con casillas: se puede trabajar con varias cuentas a la vez,
        # de Outlook, de Thunderbird o de ambos.
        from PySide6.QtWidgets import QListWidget
        self.l_lista_cuentas = QListWidget()
        self.l_lista_cuentas.setMinimumHeight(70)
        self.l_lista_cuentas.setMaximumHeight(170)
        self.b_buscar_cuentas = _boton("Buscar cuentas")
        self.b_carpeta_tb = _boton("Elegir carpeta de Thunderbird…")
        self._rutas_tb = list(cfg.thunderbird_rutas)
        f.addRow("Trabajar con:", self.l_lista_cuentas)
        f.addRow("", _fila(self.b_buscar_cuentas, self.b_carpeta_tb, "stretch"))
        f.addRow("", QLabel("Marca una o varias cuentas. Sin ninguna marcada, no leo correo.",
                            objectName="sub"))
        self.l_cuentas = QLabel("", objectName="sub", wordWrap=True)
        f.addRow("", self.l_cuentas)
        self._cuentas: list[dict] = []
        self._llenar_cuentas()
        self.s_min = QSpinBox(minimum=1, maximum=120, value=cfg.minutos_revision_correo, suffix=" min")
        self.s_dias = QSpinBox(minimum=0, maximum=365, value=cfg.dias_correos, suffix=" días")
        self.s_dias.setSpecialValueText("solo los últimos 60 correos")
        self.s_dias.setToolTip("Reviso todos los correos recibidos en este periodo para no perder pendientes "
                               "antiguos. Más días = la revisión tarda un poco más.")
        f.addRow("Revisar cada:", self.s_min)
        f.addRow("Buscar pendientes de los últimos:", self.s_dias)
        self.k_subcarpetas = QCheckBox("Leer también las subcarpetas y carpetas propias "
                                       "(no enviados, borradores, papelera, spam ni archivados)")
        self.k_subcarpetas.setChecked(cfg.todas_carpetas_correo)
        f.addRow("", self.k_subcarpetas)
        poner("correo", self.g_correo)
        if not asistente:
            self._grupo_puente_tb(poner)
        # para mi / en copia / exonerados
        g_clas = QGroupBox("Qué es pendiente y qué es opcional")
        f = QFormLayout(g_clas)
        poner("correo", g_clas)
        self.e_mis = QLineEdit(", ".join(cfg.mis_correos), placeholderText="tu.correo@empresa.pe (además de tus cuentas)")
        self.e_mis.setToolTip("Para saber si un correo es «para ti» o estás en copia. Las direcciones de tus cuentas "
                              "se usan solas; agrega aquí alias u otras direcciones.")
        f.addRow("Mis direcciones:", self.e_mis)
        self.k_copia = QCheckBox("Los correos donde estoy en copia (o enviados a un grupo) no son pendientes: "
                                 "van a «opcional»")
        self.k_copia.setChecked(cfg.copia_opcional)
        f.addRow("", self.k_copia)
        palabras = list(dict.fromkeys(list(cfg.opcional_palabras) + list(cfg.exonerar_palabras)))
        remitentes = list(dict.fromkeys(list(cfg.opcional_remitentes) + list(cfg.exonerar_remitentes)))
        self.e_opc_pal = QLineEdit(", ".join(palabras), placeholderText="comunicado, boletín, cumpleaños…")
        self.e_opc_pal.setToolTip("Asuntos que no son pendientes pero no quieres perder: van a «Opcionales»")
        self.e_opc_rem = QLineEdit(", ".join(remitentes), placeholderText="noreply, comunicaciones@empresa.pe, @rrhh…")
        self.e_opc_rem.setToolTip("Remitentes que van a «Opcionales»: una dirección, un dominio (@empresa.pe) "
                                  "o una parte (noreply)")
        self.e_clave = QLineEdit(", ".join(cfg.remitentes_clave), placeholderText="jefe@empresa.pe, @gerencia.pe, Juan Pérez")
        self.e_clave.setToolTip("Sus correos suben de prioridad y siempre son pendientes, aunque estés en copia")
        f.addRow("Remitentes clave:", self.e_clave)
        self.k_hilos = QCheckBox("Agrupar los correos de una misma conversación (cuentan como un pendiente)")
        self.k_hilos.setChecked(cfg.agrupar_hilos)
        f.addRow("", self.k_hilos)
        f.addRow("Opcional (asuntos con):", self.e_opc_pal)
        f.addRow("Opcional (remitentes):", self.e_opc_rem)
        # seguimiento de enviados
        g_seg = QGroupBox("Seguimiento de enviados y reuniones")
        f = QFormLayout(g_seg)
        poner("correo", g_seg)
        self._g_correo_extra = [g_clas, g_seg]
        self.k_seg = QCheckBox("Avisarme si un correo que envié no tiene respuesta")
        self.k_seg.setChecked(cfg.seguimiento_activo)
        self.s_seg = QSpinBox(minimum=1, maximum=30, value=cfg.seguimiento_dias, suffix=" días hábiles")
        self.c_seg = QComboBox()
        self.c_seg.addItem("Solo los de asuntos vigilados", "vigilados")
        self.c_seg.addItem("Todos los que envío (menos mis respuestas)", "todos")
        self.c_seg.setCurrentIndex(max(0, self.c_seg.findData(cfg.seguimiento_modo)))
        self.k_seg.toggled.connect(self.s_seg.setEnabled)
        self.k_seg.toggled.connect(self.c_seg.setEnabled)
        self.s_seg.setEnabled(cfg.seguimiento_activo)
        self.c_seg.setEnabled(cfg.seguimiento_activo)
        f.addRow("Seguimiento:", self.k_seg)
        f.addRow("Avisar después de:", self.s_seg)
        f.addRow("Qué enviados seguir:", self.c_seg)
        self.k_prep = QCheckBox("Antes de cada reunión, mostrarme los correos relacionados")
        self.k_prep.setChecked(cfg.preparar_activo)
        self.s_prep = QSpinBox(minimum=5, maximum=120, singleStep=5, value=cfg.preparar_minutos, suffix=" min antes")
        self.k_prep.toggled.connect(self.s_prep.setEnabled)
        self.s_prep.setEnabled(cfg.preparar_activo)
        f.addRow("Preparar reunión:", self.k_prep)
        f.addRow("", self.s_prep)

        # --- asuntos -------------------------------------------------------------
        self.g_asuntos = QGroupBox("Asuntos vigilados (palabra → criticidad 1-5)")
        v = QVBoxLayout(self.g_asuntos)
        self.t_asuntos = QTableWidget(0, 2)
        self.t_asuntos.setHorizontalHeaderLabels(["Palabra en el asunto", "Criticidad"])
        self.t_asuntos.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t_asuntos.verticalHeader().hide()
        self.t_asuntos.setMaximumHeight(170)
        for palabra, peso in cfg.asuntos.items():
            self._fila_asunto(palabra, peso)
        b_mas, b_menos = _boton("+ Agregar"), _boton("− Quitar")
        b_mas.clicked.connect(lambda: self._fila_asunto("", 3))
        b_menos.clicked.connect(lambda: self.t_asuntos.removeRow(self.t_asuntos.currentRow()))
        v.addWidget(self.t_asuntos)
        v.addWidget(_fila(b_mas, b_menos))
        poner("correo", self.g_asuntos)

        # --- google --------------------------------------------------------------
        from ..gcal import credencial_incluida
        self.g_google = QGroupBox("Google Calendar (personal)")
        f = QFormLayout(self.g_google)
        incluida = bool(credencial_incluida())
        self.l_google = QLabel(wordWrap=True)
        self.l_google.setText(
            "✅ Credencial de la empresa incluida. Solo pulsa <b>Conectar con Google</b> y entra "
            "con tu Gmail." if incluida else
            "Sin configurar nada: al crear un recordatorio para Google, Enaap abre tu Google Calendar "
            "con el evento ya escrito y solo pulsas <b>Guardar</b>.<br>"
            "<span style='color:#5C8B71'>Para que se agende solo (y las convocatorias pasen "
            "automáticamente), pide al administrador el portable con credencial incluida.</span>")
        f.addRow(self.l_google)
        self.b_google = _boton("Conectar con Google", secundario=False)
        # En el asistente inicial no se conecta todavia: Enaap lo ofrece al terminar.
        self.b_google.setVisible((incluida or bool(cfg.google_credenciales)) and not asistente)
        if asistente and incluida:
            self.l_google.setText("✅ Credencial de la empresa incluida. Al terminar este asistente, "
                                  "Enaap te ofrecerá <b>conectar tu Google Calendar</b> con un clic.")
        f.addRow("", self.b_google)
        self.k_avanzado = QCheckBox("Avanzado: usar mi propio credentials.json")
        self.e_cred = QLineEdit(cfg.google_credenciales)
        self.e_cred.setPlaceholderText("credentials.json (App de escritorio, Google Cloud)")
        self.b_cred = _boton("Examinar…")
        self.w_cred = _fila(self.e_cred, self.b_cred)
        self.k_avanzado.setChecked(bool(cfg.google_credenciales))
        self.w_cred.setVisible(bool(cfg.google_credenciales))
        self.k_avanzado.toggled.connect(self.w_cred.setVisible)
        f.addRow(self.k_avanzado)
        f.addRow(self.w_cred)
        poner("calendarios", self.g_google)

        # --- sincronizar agendas ---------------------------------------------------------
        if not asistente:
            g = QGroupBox("Sincronizar mis agendas")
            f = QFormLayout(g)
            nota = QLabel("Los eventos de Outlook, Google y Thunderbird pasan a Enaap: puedes marcarlos como "
                          "atendidos (dejan de recordarse), aparecen en Hoy y en la línea de tiempo, y tu equipo los "
                          "ve en la carpeta compartida. Si cambian de hora en su calendario, se actualizan solos.",
                          wordWrap=True, objectName="sub")
            f.addRow(nota)
            self.k_sinc = QCheckBox("Sincronizar los eventos de mis calendarios con Enaap")
            self.k_sinc.setChecked(getattr(cfg, "sincronizar_agendas", True))
            f.addRow(self.k_sinc)
            self.k_copiar = QCheckBox("Copiarlos también a mis otros calendarios conectados "
                                      "(lo de Thunderbird a Outlook y Google, y viceversa)")
            self.k_copiar.setChecked(getattr(cfg, "copiar_a_calendarios", True))
            self.k_copiar.setToolTip("Las copias se crean solo en tu calendario: no se invita ni se avisa a nadie")
            f.addRow(self.k_copiar)
            self.s_dias_sinc = QSpinBox(minimum=7, maximum=90, singleStep=7, value=getattr(cfg, "dias_sincronizar", 30),
                                        suffix=" días hacia adelante")
            f.addRow("Sincronizar:", self.s_dias_sinc)
            self.k_sinc.toggled.connect(self.k_copiar.setEnabled)
            self.k_copiar.setEnabled(self.k_sinc.isChecked())
            poner("calendarios", g)

        # --- avatar ------------------------------------------------------------------
        if not asistente:
            # --- estado de Enaap: que funciona y que no -------------------------------------------------
            g = QGroupBox("Estado de Enaap")
            vg = QVBoxLayout(g)
            vg.addWidget(QLabel("Cómo salió la última vuelta de cada parte de Enaap. Si algo falla varias veces "
                                "seguidas, el avatar te avisa. «Exportar diagnóstico» arma un archivo para soporte "
                                "(sin tus correos, recordatorios ni contraseñas).", wordWrap=True, objectName="sub"))
            self.t_estado = QTableWidget(0, 4)
            self.t_estado.setHorizontalHeaderLabels(["Parte", "Estado", "Última vez bien", "Detalle"])
            he = self.t_estado.horizontalHeader()
            he.setSectionResizeMode(0, QHeaderView.ResizeToContents)
            he.setSectionResizeMode(1, QHeaderView.ResizeToContents)
            he.setSectionResizeMode(2, QHeaderView.ResizeToContents)
            he.setSectionResizeMode(3, QHeaderView.Stretch)
            self.t_estado.verticalHeader().hide()
            self.t_estado.setEditTriggers(QTableWidget.NoEditTriggers)
            self.t_estado.setProperty("solo_lectura", True)
            self.t_estado.setMinimumHeight(290)
            vg.addWidget(self.t_estado)
            self.l_errores = QLabel(wordWrap=True, objectName="sub")
            self.l_errores.setTextFormat(Qt.RichText)
            self.l_errores.setTextInteractionFlags(Qt.TextSelectableByMouse)
            vg.addWidget(self.l_errores)
            b_ref = _boton("Actualizar")
            b_ref.clicked.connect(self._pintar_estado)
            b_exp = _boton("Exportar diagnóstico…")
            b_exp.clicked.connect(self._exportar_diagnostico)
            vg.addWidget(_fila(b_ref, b_exp, "stretch"))
            poner("estado", g)
            self._t_estado = QTimer(self, interval=5000, timeout=self._pintar_estado)
            self._t_estado.start()
            QTimer.singleShot(0, self._pintar_estado)

            # --- actualizaciones ------------------------------------------------------------------------
            g = QGroupBox("Actualizaciones")
            f = QFormLayout(g)
            from .. import actualizar
            self.l_version = QLabel(actualizar.descripcion(), wordWrap=True)
            f.addRow("Tienes:", self.l_version)
            self.l_act = QLabel(objectName="sub", wordWrap=True)
            b_buscar = _boton("Buscar ahora")
            b_buscar.clicked.connect(self._buscar_actualizacion)
            self.b_volver = _boton("Volver a la versión del portable")
            self.b_volver.setToolTip("Deja de usar la actualización instalada (tus datos no se tocan)")
            self.b_volver.clicked.connect(self._volver_portable)
            self.b_volver.setVisible(bool(actualizar.estado().get("activo")))
            f.addRow("", _fila(b_buscar, self.b_volver, "stretch"))
            f.addRow("", self.l_act)
            self.c_canal = QComboBox()
            for k, t in actualizar.CANALES.items():
                self.c_canal.addItem(t, k)
            self.c_canal.setCurrentIndex(max(0, self.c_canal.findData(getattr(cfg, "canal_actualizaciones", "estable"))))
            self.c_canal.setToolTip("Estable: lo que ya se probó (para el equipo). Pruebas: recibes los cambios "
                                    "antes, para probarlos; cuando están bien, pasan a estable.")
            f.addRow("Canal:", _fila(self.c_canal, "stretch"))
            self.k_buscar_act = QCheckBox("Buscar actualizaciones solo (al abrir y cada 3 horas)")
            self.k_buscar_act.setChecked(getattr(cfg, "buscar_actualizaciones", True))
            f.addRow("", self.k_buscar_act)
            self.k_compartir_act = QCheckBox("Dejar las actualizaciones (estable y pruebas) en la carpeta de red "
                                             "para mi equipo")
            self.k_compartir_act.setChecked(getattr(cfg, "compartir_actualizaciones", True))
            self.k_compartir_act.setToolTip("Así el resto del equipo las recibe sin necesitar el permiso de GitHub")
            f.addRow("", self.k_compartir_act)
            self.e_token = QLineEdit()
            self.e_token.setEchoMode(QLineEdit.Password)
            self.e_token.setPlaceholderText("Permiso guardado ✓ (escribe uno nuevo para cambiarlo)"
                                            if getattr(cfg, "token_actualizaciones", "") else
                                            "github_pat_… (solo lectura)")
            f.addRow("Permiso de GitHub:", self.e_token)
            ayuda = QLabel(
                "Solo para quien baja las actualizaciones (el resto las recibe por la carpeta de red). En GitHub: "
                "<b>Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new "
                "token</b>. En <i>Repository access</i> elige solo <b>agente_Enaap</b>; en <i>Permissions → "
                "Contents</i> elige <b>Read-only</b>. Copia el permiso y pégalo aquí. Se guarda cifrado con la "
                "protección de Windows y solo sirve para leer.", wordWrap=True, objectName="sub")
            ayuda.setTextFormat(Qt.RichText)
            f.addRow("", ayuda)
            poner("actualizaciones", g)

            # --- apariencia de Enaap (temas de la ventana: NO son los disfraces del avatar) -------------
            g = QGroupBox("Tema de Enaap")
            f = QFormLayout(g)
            f.addRow(QLabel("Cómo se ve la ventana de Enaap. Al cambiarlo, Enaap se reinicia (unos segundos, no "
                            "pierdes nada).", wordWrap=True, objectName="sub"))
            from .tema import TEMAS
            self.c_tema_app = QComboBox()
            for k, t in TEMAS.items():
                self.c_tema_app.addItem(t, k)
            self.c_tema_app.setCurrentIndex(max(0, self.c_tema_app.findData(getattr(cfg, "tema", "claro"))))
            self.c_tema_app.setToolTip("Cristal oscuro y Medianoche azul: paneles translúcidos y menú lateral de íconos. "
                                       "Vidrio sobre paisaje: vidrio esmerilado sobre un paisaje o una foto tuya.")
            self._fondo = getattr(cfg, "fondo_imagen", "") or ""
            self.b_fondo = _boton("Elegir foto de fondo…")
            self.b_fondo.setToolTip("Para «Vidrio sobre paisaje»: una foto tuya detrás de los paneles de vidrio")
            self.b_fondo.clicked.connect(self._elegir_fondo)
            self.b_fondo_quitar = _boton("Usar el paisaje de Enaap")
            self.b_fondo_quitar.clicked.connect(lambda: self._poner_fondo(""))
            self.l_fondo = QLabel(objectName="sub")
            f.addRow("Tema:", _fila(self.c_tema_app, "stretch"))
            self.fila_fondo = _fila(self.b_fondo, self.b_fondo_quitar, self.l_fondo, "stretch")
            f.addRow("Fondo:", self.fila_fondo)
            self.k_integrada = QCheckBox("Ventana integrada: sin la barra blanca de Windows (minimizar, maximizar y "
                                         "cerrar van en la cabecera de Enaap)")
            self.k_integrada.setChecked(getattr(cfg, "ventana_integrada", True))
            self.k_integrada.setToolTip("Si en tu PC la ventana se comporta raro al moverla o cambiarle el tamaño, "
                                        "desmárcalo para volver a la barra clásica de Windows.")
            f.addRow("Ventana:", self.k_integrada)
            self._f_tema = f
            self.c_tema_app.currentIndexChanged.connect(self._mostrar_fondo)
            self._mostrar_fondo()
            poner("apariencia", g)

            g = QGroupBox("Avatar")
            f = QFormLayout(g)
            self.s_tam = QSpinBox(minimum=90, maximum=260, singleStep=10, value=cfg.tam_avatar,
                                  suffix=" px")
            f.addRow("Tamaño:", self.s_tam)
            self.c_tema = QComboBox()
            self._llenar_temas(cfg.tema_avatar)
            self.c_tema.setToolTip("Automático: Halloween, Navidad, Año Nuevo, Fiestas Patrias, Carnavales, "
                                   "tu cumpleaños, días de pago y pijamada de noche")
            f.addRow("Disfraz:", self.c_tema)
            self.e_cumple = QLineEdit(cfg.cumpleanos, placeholderText="DD/MM, p. ej. 14/03")
            self.e_cumple.setMaxLength(5)
            f.addRow("Tu cumpleaños:", self.e_cumple)
            self.e_pago = QLineEdit(", ".join(str(x) for x in cfg.dias_pago), placeholderText="15, 30")
            self.e_pago.setToolTip("Días del mes en que te pagan (30 = fin de mes). Enaap se pone «recién pagado».")
            f.addRow("Días de pago:", self.e_pago)
            self.k_sonidos = QCheckBox("Activar sonidos")
            self.k_sonidos.setToolTip("Pop al tachar, campanita, alerta y ¡yay!")
            self.k_sonidos.setChecked(cfg.sonidos)
            self.s_volumen = QSpinBox(minimum=5, maximum=100, singleStep=5, value=cfg.sonido_volumen, suffix=" %")
            b_probar = _boton("Probar")
            b_probar.clicked.connect(self._probar_sonido)
            f.addRow("Sonidos:", _fila(self.k_sonidos, self.s_volumen, b_probar, "stretch"))
            self.c_anim = QComboBox()
            for k, t in (("siempre", "Siempre"), ("windows", "Según Windows («Mostrar animaciones»)"), ("nunca", "Nunca")):
                self.c_anim.addItem(t, k)
            self.c_anim.setCurrentIndex(max(0, self.c_anim.findData(getattr(cfg, "animaciones", "siempre"))))
            self.c_anim.setToolTip("Transiciones entre pestañas, tarjetas que cuentan, gráficos que se dibujan…")
            f.addRow("Animaciones:", self.c_anim)
            self.k_sonidos_ui = QCheckBox("También sonidos de la interfaz (clic al cambiar de sección, avisos)")
            self.k_sonidos_ui.setChecked(getattr(cfg, "sonidos_interfaz", True))
            f.addRow("", self.k_sonidos_ui)
            self.k_reacciones = QCheckBox("Reaccionar a correos urgentes y celebrar la bandeja en cero")
            self.k_reacciones.setChecked(cfg.reacciones_correo)
            f.addRow("", self.k_reacciones)
            self.k_inicio = QCheckBox("Iniciar con Windows")
            self.k_inicio.setChecked(_autoinicio_activo())
            self.k_inicio.setEnabled(sys.platform == "win32")
            f.addRow("", self.k_inicio)
            poner("avatar", g)

            # --- modulos de disfraces: cada usuario elige cuales usar; se agregan sin recompilar
            g = QGroupBox("Módulos de disfraces")
            v = QVBoxLayout(g)
            v.addWidget(QLabel("Marca los módulos que quieres usar. Los nuevos se agregan como carpetas "
                               "(modulo.json + imágenes PNG) en tu carpeta de disfraces o en "
                               "<carpeta de red>\\disfraces para todo el equipo.", wordWrap=True, objectName="sub"))
            from PySide6.QtWidgets import QListWidget
            self.l_modulos = QListWidget()
            self.l_modulos.setMaximumHeight(150)
            v.addWidget(self.l_modulos)
            self._llenar_modulos(cfg.modulos_inactivos)
            b_inst, b_carp = _boton("Instalar módulo (.zip)…"), _boton("Abrir carpeta de disfraces")
            b_ej, b_rel = _boton("Crear plantilla y ejemplo"), _boton("Volver a leer módulos")
            b_inst.clicked.connect(self._instalar_modulo)
            b_carp.clicked.connect(self._abrir_carpeta_disfraces)
            b_ej.clicked.connect(self._crear_ejemplo)
            b_rel.clicked.connect(self._releer_modulos)
            from PySide6.QtWidgets import QGridLayout
            fila = QGridLayout()                      # 2 columnas: cabe en pantallas angostas
            fila.setHorizontalSpacing(8)
            for i, b in enumerate((b_inst, b_carp, b_ej, b_rel)):
                fila.addWidget(b, i // 2, i % 2)
            v.addLayout(fila)
            poner("avatar", g)

        if not asistente:
            from PySide6.QtCore import QTime
            from PySide6.QtWidgets import QTimeEdit
            g = QGroupBox("Horario y calendario")
            f = QFormLayout(g)

            def hora(txt, defecto):
                t = QTimeEdit(QTime.fromString(txt or defecto, "HH:mm"))
                t.setDisplayFormat("HH:mm")
                return t
            self.t_ini = hora(cfg.jornada_inicio, "08:30")
            self.t_fin = hora(cfg.jornada_fin, "17:30")
            self.t_alm = hora(cfg.almuerzo, "13:00")
            self.s_alm = QSpinBox(minimum=0, maximum=120, singleStep=15, value=cfg.almuerzo_min, suffix=" min")
            self.s_alm.setSpecialValueText("sin almuerzo")
            f.addRow("Entrada / salida:", _fila(self.t_ini, QLabel("a"), self.t_fin, "stretch"))
            f.addRow("Almuerzo:", _fila(self.t_alm, self.s_alm, "stretch"))
            self.e_no_lab = QLineEdit(", ".join(cfg.dias_no_laborables), placeholderText="24/12/2026, 31/12/2026")
            self.e_no_lab.setToolTip("Además de los feriados nacionales del Perú (ya incluidos), días que tu "
                                     "institución no trabaja. No cuentan como días hábiles.")
            f.addRow("Días no laborables:", self.e_no_lab)
            from ..feriados import proximos
            prox = proximos(dias=60)
            if prox:
                f.addRow("", QLabel("Próximos feriados: " + ", ".join(f"{d:%d/%m} {n}" for d, n in prox[:4]),
                                    objectName="sub", wordWrap=True))
            poner("jornada", g)
            fj = f
            g_prod = QGroupBox("Reuniones, tareas y objetivos")
            fp = QFormLayout(g_prod)
            poner("productividad", g_prod)
            g_bien = QGroupBox("Bienestar")
            fb = QFormLayout(g_bien)
            poner("alertas", g_bien)
            g_auto = QGroupBox("Correos automáticos")
            fa = QFormLayout(g_auto)
            poner("alertas", g_auto)
            g_casos = QGroupBox("Plazos y cobertura de los casos")
            fc = QFormLayout(g_casos)
            poner("casos", g_casos)
            self.k_silencio = QCheckBox("Durante mis reuniones, el avatar no habla (me resume al salir)")
            self.k_silencio.setChecked(cfg.silencio_reuniones)
            self.k_tiempos = QCheckBox("El plan del día usa lo que realmente me toman las tareas (cronómetro)")
            self.k_tiempos.setChecked(cfg.tiempos_reales)
            self.s_bloq = QSpinBox(minimum=1, maximum=15, value=cfg.bloqueo_dias, suffix=" días hábiles")
            self.s_bloq.setMaximumWidth(180)
            fp.addRow("", self.k_silencio)
            fp.addRow("", self.k_tiempos)
            fp.addRow("Tareas bloqueadas: recordar cada", self.s_bloq)
            self.k_escalar = QCheckBox("Si una tarea que asigné o delegué vence: avisar a la persona y, al día hábil "
                                       "siguiente, al supervisor")
            self.k_escalar.setChecked(cfg.escalar_activo)
            self.k_pulso = QCheckBox("Preguntarme una vez al día «¿cómo vas?» (lo ve tu supervisor)")
            self.k_pulso.setChecked(cfg.pulso_activo)
            self.k_pausas = QCheckBox("Pausas activas: sugerirme una pausa tras")
            self.k_pausas.setChecked(cfg.pausas_activas)
            self.s_pausa = QSpinBox(minimum=30, maximum=240, singleStep=15, value=cfg.pausa_minutos,
                                    suffix=" min seguidos")
            self.s_pausa.setMaximumWidth(180)
            self.k_opc = QCheckBox("Los viernes, ofrecerme el resumen de opcionales de la semana")
            self.k_opc.setChecked(cfg.opcionales_resumen)
            fp.addRow("", self.k_escalar)
            fb.addRow("", self.k_pulso)
            fb.addRow("", _fila(self.k_pausas, self.s_pausa, "stretch"))
            fp.addRow("", self.k_opc)
            self.k_obj = QCheckBox("Los lunes, pedirme los objetivos de la semana")
            self.k_obj.setChecked(cfg.objetivos_preguntar)
            self.k_jor = QCheckBox("Registrar mi jornada (primera y última actividad del día, solo para mí)")
            self.k_jor.setChecked(cfg.registro_jornada)
            self.k_resc = QCheckBox("Enviarme cada mañana el resumen del día a")
            self.k_resc.setChecked(cfg.resumen_correo_activo)
            self.e_resc = QLineEdit(cfg.resumen_correo_para or (cfg.mis_correos[0] if cfg.mis_correos else ""),
                                    placeholderText="tu.correo@empresa.pe")
            self.e_resc.setToolTip("Con Outlook se envía solo; con Thunderbird se abre listo para «Enviar»")
            fp.addRow("", self.k_obj)
            fb.addRow("", self.k_jor)
            fa.addRow("", _fila(self.k_resc, self.e_resc))
            self.s_cob = QSpinBox(minimum=0, maximum=240, singleStep=5, value=cfg.caso_cobertura_min,
                                  suffix=" min")
            self.s_cob.setSpecialValueText("sin cobertura")
            self.s_cob.setMaximumWidth(180)
            self.s_cob.setToolTip("Si el líder no toma el caso en este tiempo (o el 25 % del plazo, lo que sea "
                                  "menor), o está ausente/desconectado, el caso pasa al siguiente líder disponible")
            fc.addRow("Cobertura si el líder no lo toma en", self.s_cob)
            self.k_dias = []
            dias_w = []
            for i, letra in enumerate("LMXJVSD"):
                k = QCheckBox(letra)
                k.setChecked(i in (cfg.casos_dias or []))
                self.k_dias.append(k)
                dias_w.append(k)
            fc.addRow("Días de trabajo para los plazos", _fila(*dias_w, "stretch"))
            self.k_fer = QCheckBox("Los feriados también son días de trabajo")
            self.k_fer.setChecked(cfg.casos_feriados)
            fc.addRow("", self.k_fer)
            self.e_sab = QLineEdit(cfg.casos_sabado, placeholderText="igual que la jornada")
            self.e_dom = QLineEdit(cfg.casos_domingo, placeholderText="igual que la jornada")
            for e in (self.e_sab, self.e_dom):
                e.setMaximumWidth(170)
                e.setToolTip("Solo si ese día el horario es otro, p. ej. 09:00-13:00")
            fc.addRow("Horario sábado / domingo:", _fila(self.e_sab, QLabel("/"), self.e_dom, "stretch"))
            if cfg.perfil in ("supervisor", "ejecutivo"):
                self.c_repc = QComboBox()
                for k, t in (("", "No enviarme el reporte de casos"), ("diario", "Reporte de casos por correo: cada día"),
                             ("semanal", "Reporte de casos por correo: cada lunes")):
                    self.c_repc.addItem(t, k)
                self.c_repc.setCurrentIndex(max(0, self.c_repc.findData(cfg.reporte_casos)))
                self.e_repc = QLineEdit(cfg.reporte_casos_para, placeholderText="correo (si no, el del resumen)")
                fa.addRow("Reporte de casos:", _fila(self.c_repc, self.e_repc))
            self.k_plan = QCheckBox("Al empezar la jornada, proponerme el plan del día")
            self.k_plan.setChecked(cfg.plan_matutino)
            self.k_cierre = QCheckBox("Al terminar la jornada, mostrarme el cierre del día")
            self.k_cierre.setChecked(cfg.cierre_activo)
            fj.addRow("", self.k_plan)
            fj.addRow("", self.k_cierre)

        if not asistente:
            g = QGroupBox("Racha de pendientes 🔥")
            f = QFormLayout(g)
            self.s_meta = QSpinBox(minimum=1, maximum=50, value=cfg.meta_diaria, suffix=" por día")
            self.s_meta.setToolTip("Recordatorios tachados + correos atendidos que necesitas cada día "
                                   "para mantener tu racha")
            f.addRow("Meta diaria:", self.s_meta)
            self.k_fines = QCheckBox("Sábado y domingo no rompen la racha")
            self.k_fines.setChecked(cfg.racha_fines_libres)
            f.addRow("", self.k_fines)
            self.s_foco = QSpinBox(minimum=5, maximum=240, singleStep=5, value=cfg.foco_minutos, suffix=" min")
            self.s_foco.setToolTip("Duración por defecto de «Concentrarme» (Ctrl+K, barra rápida o bandeja)")
            f.addRow("Bloque de concentración:", self.s_foco)
            poner("metas", g)

            g = QGroupBox("Copia de seguridad")
            f = QFormLayout(g)
            self.k_resp = QCheckBox("Hacer una copia diaria de mis tareas, ajustes, historial y bitácoras")
            self.k_resp.setChecked(cfg.respaldo_activo)
            self.s_resp = QSpinBox(minimum=3, maximum=90, value=cfg.respaldo_copias, suffix=" copias")
            self.s_resp.setMaximumWidth(180)
            self.l_resp = QLabel(objectName="sub", wordWrap=True)
            b_crear = QPushButton("Crear copia ahora")
            b_rest = QPushButton("Restaurar…")
            b_carp = QPushButton("Abrir carpeta")
            for b in (b_crear, b_rest, b_carp):
                b.setProperty("secundario", True)
                b.setCursor(Qt.PointingHandCursor)
            b_crear.clicked.connect(self._respaldo_ahora)
            b_rest.clicked.connect(self._restaurar)
            b_carp.clicked.connect(self._abrir_respaldos)
            f.addRow("", self.k_resp)
            f.addRow("Conservar las últimas:", self.s_resp)
            f.addRow("", _fila(b_crear, b_rest, b_carp, "stretch"))
            f.addRow("", self.l_resp)
            self._pintar_respaldo()
            poner("respaldo", g)

        self.b_guardar = QPushButton("Comenzar" if asistente else "Guardar cambios")
        self.b_guardar.setCursor(Qt.PointingHandCursor)
        self._montar(asistente)

        # señales
        self.c_perfil.currentIndexChanged.connect(self._visibilidad)
        self.b_buscar_cuentas.clicked.connect(lambda: self.buscar_cuentas(True))
        self.b_carpeta_tb.clicked.connect(self._elegir_carpeta_tb)
        self.cuentas_listas.connect(self._cuentas_encontradas)
        self.b_buscar.clicked.connect(self._buscar_recursos)
        self.c_recursos.activated.connect(self._elegir_recurso)
        self.b_examinar.clicked.connect(self._examinar_red)
        self.b_probar.clicked.connect(self._probar_red)
        self.b_cred.clicked.connect(self._examinar_cred)
        self.b_google.clicked.connect(self.conectar_google.emit)
        self.b_guardar.clicked.connect(self._guardar)
        if cfg.carpeta_red:
            self._roles_fijados()
        self._visibilidad()

    # ------------------------------------------------------------------ diseño
    def _montar(self, asistente: bool):
        """Asistente: las tarjetas en una columna. Panel: navegacion por secciones con buscador."""
        from PySide6.QtWidgets import QScrollArea, QStackedWidget
        if asistente:
            self.setStyleSheet(QSS_AJUSTES)
            lay = QVBoxLayout(self)
            lay.setContentsMargins(4, 0, 12, 8)
            lay.setSpacing(4)
            for clave, titulo, sub, _ic in SECCIONES:
                for g in self._secciones.get(clave, []):
                    self._adaptar(g)
                    lay.addWidget(g)
            lay.addWidget(self.b_guardar, alignment=Qt.AlignRight)
            lay.addStretch(1)
            return
        self.setStyleSheet(QSS_AJUSTES)
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        # navegacion
        nav = QFrame(objectName="navcfg")
        nav.setFixedWidth(280)
        nv = QVBoxLayout(nav)
        nv.setContentsMargins(14, 16, 14, 14)
        nv.setSpacing(6)
        self.e_buscar_cfg = QLineEdit(placeholderText="Buscar un ajuste…")
        self.e_buscar_cfg.setClearButtonEnabled(True)
        self.e_buscar_cfg.textChanged.connect(self._buscar_ajuste)
        nv.addWidget(self.e_buscar_cfg)
        nv.addSpacing(6)
        self._navs: dict[str, _ItemNav] = {}
        self._paginas: dict[str, int] = {}
        self.pila = QStackedWidget()
        self._lista_nav = QWidget()
        ln = QVBoxLayout(self._lista_nav)
        ln.setContentsMargins(0, 0, 0, 0)
        ln.setSpacing(4)
        for clave, titulo, sub, ic in SECCIONES:
            tarjetas = self._secciones.get(clave, [])
            if not tarjetas:
                continue
            item = _ItemNav(clave, titulo, sub, ic)
            item.clic.connect(self.ir_a_seccion)
            ln.addWidget(item)
            self._navs[clave] = item
            pagina = QScrollArea()
            pagina.setWidgetResizable(True)
            pagina.setFrameShape(QFrame.NoFrame)
            pagina.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            for g in tarjetas:
                self._adaptar(g)
            cont = QWidget()
            pv = QVBoxLayout(cont)
            pv.setContentsMargins(28, 0, 28, 24)
            pv.setSpacing(4)
            for g in tarjetas:
                pv.addWidget(g)
            pv.addStretch(1)
            pagina.setWidget(cont)
            self._paginas[clave] = self.pila.addWidget(pagina)
        ln.addStretch(1)
        sc_nav = QScrollArea()
        sc_nav.setWidgetResizable(True)
        sc_nav.setFrameShape(QFrame.NoFrame)
        sc_nav.setWidget(self._lista_nav)
        nv.addWidget(sc_nav, 1)
        self._resultados = QWidget()
        self._res_lay = QVBoxLayout(self._resultados)
        self._res_lay.setContentsMargins(0, 0, 0, 0)
        self._res_lay.setSpacing(6)
        sc_res = QScrollArea()
        sc_res.setWidgetResizable(True)
        sc_res.setFrameShape(QFrame.NoFrame)
        sc_res.setWidget(self._resultados)
        sc_res.hide()
        self._sc_res, self._sc_nav = sc_res, sc_nav
        nv.addWidget(sc_res, 1)
        raiz.addWidget(nav)
        # contenido
        der = QWidget()
        dv = QVBoxLayout(der)
        dv.setContentsMargins(0, 0, 0, 0)
        dv.setSpacing(0)
        cab = QWidget()
        cv = QVBoxLayout(cab)
        cv.setContentsMargins(28, 20, 28, 4)
        cv.setSpacing(2)
        self.l_cfg_tit = QLabel(objectName="cfgtitulo")
        self.l_cfg_sub = QLabel(objectName="cfgsub")
        cv.addWidget(self.l_cfg_tit)
        cv.addWidget(self.l_cfg_sub)
        dv.addWidget(cab)
        dv.addWidget(self.pila, 1)
        barra = QFrame(objectName="barracfg")
        bh = QHBoxLayout(barra)
        bh.setContentsMargins(28, 12, 28, 12)
        self.l_cambios = QLabel("Todo guardado", objectName="sub")
        bh.addWidget(self.l_cambios)
        bh.addStretch(1)
        bh.addWidget(self.b_guardar)
        dv.addWidget(barra)
        raiz.addWidget(der, 1)
        self._indice = self._indexar()
        self._vigilar_cambios()
        self.ir_a_seccion(next(iter(self._navs)))

    @staticmethod
    def _adaptar(g: QWidget):
        """La tarjeta se acomoda al ancho: textos que bajan de linea y etiquetas encima en pantallas angostas."""
        from PySide6.QtWidgets import QFormLayout as _F, QSizePolicy
        lay = g.layout()
        if isinstance(lay, _F):
            lay.setRowWrapPolicy(_F.WrapAllRows)            # etiqueta arriba, campo abajo: se lee mejor
            lay.setFieldGrowthPolicy(_F.AllNonFixedFieldsGrow)
            lay.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            lay.setHorizontalSpacing(18)
            lay.setVerticalSpacing(10)
        for lbl in g.findChildren(QLabel):
            if len(lbl.text()) > 40:
                lbl.setWordWrap(True)
                lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        if isinstance(lay, _F):                            # casillas solas en su fila: bajan de linea
            for fila in range(lay.rowCount()):
                item = lay.itemAt(fila, _F.FieldRole) or lay.itemAt(fila, _F.SpanningRole)
                k = item.widget() if item else None
                if isinstance(k, QCheckBox) and len(k.text()) > 34:
                    k.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
                    k.setMinimumWidth(160)
                    k.setToolTip(k.toolTip() or k.text())
        for c in g.findChildren(QComboBox):
            c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            c.setMinimumContentsLength(14)
        # filas de 3+ botones: en dos columnas para que quepan en pantallas angostas
        from PySide6.QtWidgets import QGridLayout, QHBoxLayout as _H, QPushButton as _B
        for w in [g] + g.findChildren(QWidget):
            lay2 = w.layout()
            if not isinstance(lay2, _H) or w is g:
                continue
            items = [lay2.itemAt(i).widget() for i in range(lay2.count())]
            botones = [x for x in items if isinstance(x, _B)]
            if len(botones) < 3 or len(botones) != len([x for x in items if x is not None]):
                continue
            while lay2.count():
                lay2.takeAt(0)
            QWidget().setLayout(lay2)                       # suelta el layout viejo
            grid = QGridLayout(w)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(8)
            for i, b in enumerate(botones):
                b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                b.setMinimumWidth(0)
                grid.addWidget(b, i // 2, i % 2)

    def ir_a_seccion(self, clave: str, foco: QWidget | None = None):
        if clave not in self._paginas:
            return
        for k, n in self._navs.items():
            n.activar(k == clave)
        titulo, sub = next((t, d) for c, t, d, _i in SECCIONES if c == clave)
        self.l_cfg_tit.setText(titulo)
        self.l_cfg_sub.setText(sub)
        self.pila.setCurrentIndex(self._paginas[clave])
        if foco is not None:
            from PySide6.QtCore import QTimer
            pagina = self.pila.currentWidget()
            QTimer.singleShot(60, lambda: (pagina.ensureWidgetVisible(foco, 40, 80), self._resaltar(foco)))

    def _resaltar(self, w: QWidget):
        from PySide6.QtCore import QTimer
        previo = w.styleSheet()
        w.setStyleSheet(previo + "; background: #FBF0DA; border-radius: 8px;")
        w.setFocus()
        QTimer.singleShot(1400, lambda: w.setStyleSheet(previo))

    def _indexar(self) -> list[tuple[str, str, QWidget]]:
        """(seccion, texto visible, widget) de cada ajuste, para el buscador."""
        from PySide6.QtWidgets import QFormLayout as _F
        from ..priority import normalizar
        out = []
        for clave, titulo, sub, _ic in SECCIONES:
            for g in self._secciones.get(clave, []):
                titulo_g = g.title() if isinstance(g, QGroupBox) else ""
                lay = g.layout()
                if isinstance(lay, _F):
                    for fila in range(lay.rowCount()):
                        et = lay.itemAt(fila, _F.LabelRole)
                        ca = lay.itemAt(fila, _F.FieldRole) or lay.itemAt(fila, _F.SpanningRole)
                        w = ca.widget() if ca else None
                        if w is None:
                            continue
                        textos = [et.widget().text() if et and et.widget() else ""]
                        for x in [w] + w.findChildren(QWidget):
                            for attr in ("text", "placeholderText", "toolTip"):
                                f = getattr(x, attr, None)
                                if callable(f) and not isinstance(x, QComboBox):
                                    try:
                                        textos.append(f())
                                    except TypeError:
                                        pass
                        etiqueta = next((t for t in textos if t and len(t) > 2 and not t.startswith("<")), titulo_g)
                        out.append((clave, etiqueta.rstrip(":"), w,
                                    normalizar(" ".join([titulo_g] + [t for t in textos if t]))))
                else:
                    out.append((clave, titulo_g, g, normalizar(" ".join([titulo, titulo_g]))))
        return out

    def _buscar_ajuste(self, texto: str):
        from ..priority import normalizar
        q = normalizar(texto.strip())
        while self._res_lay.count():
            it = self._res_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        if not q:
            self._sc_res.hide()
            self._sc_nav.show()
            return
        self._sc_nav.hide()
        self._sc_res.show()
        hallados = [x for x in self._indice if all(p in x[3] for p in q.split())
                    and self._navs.get(x[0]) is not None and not self._navs[x[0]].isHidden()]
        titulos = {c: t for c, t, _d, _i in SECCIONES}
        self._res_lay.addWidget(QLabel(f"{len(hallados)} ajuste(s)" if hallados else "Nada coincide con tu búsqueda.",
                                       objectName="sub"))
        for clave, etiqueta, w, _t in hallados[:40]:
            caja = QFrame(objectName="resultado")
            caja.setCursor(Qt.PointingHandCursor)
            h = QVBoxLayout(caja)
            h.setContentsMargins(10, 7, 10, 7)
            h.setSpacing(0)
            t = QLabel(etiqueta[:80], objectName="itemtit", wordWrap=True)
            t.setStyleSheet("font-size: 13px;")
            h.addWidget(t)
            h.addWidget(QLabel(titulos.get(clave, ""), objectName="itemsub"))
            caja.mousePressEvent = lambda _e, c=clave, x=w: self.ir_a_seccion(c, x)
            self._res_lay.addWidget(caja)
        self._res_lay.addStretch(1)

    def _vigilar_cambios(self):
        from PySide6.QtWidgets import QAbstractSpinBox, QDateTimeEdit
        self._sucio = False

        def marcar(*_):
            if not self._sucio:
                self._sucio = True
                self.l_cambios.setText("● Tienes cambios sin guardar")
                self.l_cambios.setStyleSheet("color: #C6821E; font-weight: 700;")
        self._marcar_cambio = marcar
        for g in [g for gs in self._secciones.values() for g in gs]:
            for w in g.findChildren(QWidget):
                if isinstance(w, QLineEdit):
                    w.textEdited.connect(marcar)
                elif isinstance(w, QCheckBox):
                    w.clicked.connect(marcar)
                elif isinstance(w, QComboBox):
                    w.activated.connect(marcar)
                elif isinstance(w, QDateTimeEdit):
                    w.dateTimeChanged.connect(marcar)
                elif isinstance(w, QAbstractSpinBox) and hasattr(w, "valueChanged"):
                    w.valueChanged.connect(marcar)
                elif isinstance(w, QTableWidget) and not w.property("solo_lectura"):
                    w.itemChanged.connect(marcar)      # (la tabla de «Estado de Enaap» se refresca sola: no cuenta)

    # ------------------------------------------------------------------ cuentas
    def buscar_cuentas(self, todas_las_unidades: bool = True):
        """Escanea Outlook y Thunderbird en segundo plano (Outlook puede tardar en abrir).
        Si en las rutas habituales no aparece Thunderbird, recorre todas las unidades."""
        if getattr(self, "_buscando", False):
            return
        self._buscando = self._buscado = True
        self.b_buscar_cuentas.setEnabled(False)
        self.l_cuentas.setText("Buscando cuentas de Outlook y Thunderbird en este equipo…")

        def tarea():
            from ..mail.descubrir import descubrir
            try:
                cuentas, avisos = descubrir(self._rutas_tb)
                if todas_las_unidades and not any(c["cliente"] == "thunderbird" for c in cuentas):
                    self.cuentas_listas.emit([], ["__progreso__"])
                    cuentas, avisos = descubrir(self._rutas_tb, todas_las_unidades=True)
            except Exception as e:
                cuentas, avisos = [], [str(e)]
            self.cuentas_listas.emit(cuentas, avisos)
        threading.Thread(target=tarea, name="enaap-cuentas", daemon=True).start()

    def _cuentas_encontradas(self, cuentas, avisos):
        if avisos == ["__progreso__"]:
            self.l_cuentas.setText("No está en la ruta habitual: buscando Thunderbird en todas las unidades "
                                   "(C:, D:, USB…). Puede tardar unos segundos…")
            return
        for c in cuentas:           # recordar perfiles hallados fuera de lo habitual
            if c["cliente"] == "thunderbird" and c.get("perfil") and c["perfil"] not in self._rutas_tb:
                self._rutas_tb.append(c["perfil"])
        self._buscando = False
        self.b_buscar_cuentas.setEnabled(True)
        self._cuentas = cuentas
        self._llenar_cuentas()
        n_o = sum(1 for c in cuentas if c["cliente"] == "outlook")
        n_t = sum(1 for c in cuentas if c["cliente"] == "thunderbird")
        if cuentas:
            partes = [f"{n} {'cuenta' if n == 1 else 'cuentas'} de {k}"
                      for n, k in ((n_o, "Outlook"), (n_t, "Thunderbird")) if n]
            txt = f"Encontré {' y '.join(partes)}. Marca las que quieras que revise."
        else:
            txt = "No encontré cuentas de correo."
        if avisos and not cuentas:
            txt += " (" + "; ".join(a[:80] for a in avisos) + ")"
        if not n_t:
            from ..mail.descubrir import donde_busque
            lugares = donde_busque(self._rutas_tb)
            txt += ("<br><b>¿Usas Thunderbird?</b> En Thunderbird abre el menú ☰ → <b>Ayuda → Información "
                    "para solucionar problemas</b> → fila <b>Carpeta de perfil</b> → <b>Abrir carpeta</b>. "
                    "Copia esa ruta y elígela con «📂 Elegir carpeta de Thunderbird…».")
            if lugares:
                txt += "<br><span style='font-size:11px'>Revisé: " + " · ".join(lugares) + "</span>"
        self.l_cuentas.setText(txt)

    def _elegir_carpeta_tb(self):
        d = QFileDialog.getExistingDirectory(
            self, "Carpeta de perfil de Thunderbird (Ayuda → Información para solucionar problemas)", "")
        if not d:
            return
        from pathlib import Path
        from ..mail.thunderbird import perfiles_en
        if not perfiles_en(Path(d)):
            QMessageBox.warning(self, "Thunderbird",
                                "En esa carpeta no encuentro un perfil de Thunderbird.\n\n"
                                "Debe ser la «Carpeta de perfil» que muestra Thunderbird en Ayuda → "
                                "Información para solucionar problemas (contiene prefs.js y las "
                                "carpetas Mail o ImapMail).")
            return
        if d not in self._rutas_tb:
            self._rutas_tb.append(d)
        self._buscado = False
        self.buscar_cuentas()

    @staticmethod
    def _clave(d: dict) -> tuple:
        return (d.get("cliente"), d.get("id", ""))

    def _marcadas(self) -> list[dict]:
        out = []
        for i in range(self.l_lista_cuentas.count()):
            it = self.l_lista_cuentas.item(i)
            if it.checkState() == Qt.Checked:
                d = dict(it.data(Qt.UserRole))
                out.append({k: d.get(k, "") for k in ("cliente", "id", "nombre", "perfil")})
        return out

    def _llenar_cuentas(self):
        """Cada cuenta detectada con su casilla; se conservan las ya elegidas."""
        from PySide6.QtWidgets import QListWidgetItem
        from ..mail import cuentas_elegidas
        primera = not getattr(self, "_lista_lista", False)
        if not primera:
            elegidas = self._marcadas()
        else:
            # usuario nuevo: nada elegido aun (no asumir Outlook si no esta instalado)
            elegidas = cuentas_elegidas(self.cfg) if self.cfg.configurado else []
        if not elegidas and self._cuentas and not getattr(self, "_auto_marcado", False):
            elegidas = list(self._cuentas)          # primera deteccion: marcar todas las cuentas
            self._auto_marcado = True
        if self._cuentas:
            self._lista_lista = True
        marcadas = {self._clave(d) for d in elegidas}
        todas_de = {d["cliente"] for d in elegidas if not d.get("id")}    # "todas" (config antigua)
        opciones = list(self._cuentas)
        detectadas = {self._clave(d) for d in opciones}
        for d in elegidas:              # elegida antes pero no detectada ahora (Outlook cerrado, etc.)
            if d.get("id") and self._clave(d) not in detectadas:
                opciones.append(dict(d, detalle="guardada · no detectada ahora"))
            elif not d.get("id") and not any(o["cliente"] == d["cliente"] for o in opciones):
                titulo = "Outlook" if d["cliente"] == "outlook" else "Thunderbird"
                opciones.append(dict(d, nombre=f"Todas las cuentas de {titulo}", detalle=titulo))
        self.l_lista_cuentas.clear()
        for d in opciones:
            it = QListWidgetItem(f"✉  {d.get('nombre') or d.get('id')}    —    {d.get('detalle', '')}")
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            marcada = self._clave(d) in marcadas or d["cliente"] in todas_de
            it.setCheckState(Qt.Checked if marcada else Qt.Unchecked)
            it.setData(Qt.UserRole, d)
            self.l_lista_cuentas.addItem(it)
        if not opciones:
            it = QListWidgetItem("(Pulsa «Buscar cuentas» para detectar Outlook y Thunderbird)")
            it.setFlags(Qt.NoItemFlags)
            self.l_lista_cuentas.addItem(it)

    def _fila_asunto(self, palabra, peso):
        r = self.t_asuntos.rowCount()
        self.t_asuntos.insertRow(r)
        self.t_asuntos.setItem(r, 0, QTableWidgetItem(palabra))
        s = QSpinBox(minimum=1, maximum=5, value=int(peso))
        self.t_asuntos.setCellWidget(r, 1, s)

    def _perfil(self) -> str:
        return self.c_perfil.currentData()

    def _visibilidad(self):
        from ..config import PERMISOS
        perm = PERMISOS[self._perfil()]
        self.g_correo.setVisible(perm["correo"])
        for g in getattr(self, "_g_correo_extra", []):
            g.setVisible(perm["correo"])
        for clave, ok in (("correo", perm["correo"]), ("calendarios", perm["google"])):
            nav = getattr(self, "_navs", {}).get(clave)
            if nav is not None:
                nav.setVisible(ok)
        if perm["correo"] and not getattr(self, "_buscado", False):
            self.buscar_cuentas()           # escaneo automatico (al abrir o al elegir un perfil con correo)
        self.g_asuntos.setVisible(perm["correo"])
        self.g_google.setVisible(perm["google"])

    def _roles_fijados(self):
        try:
            roles = CarpetaCompartida(self.e_carpeta.text()).roles_fijados()
        except OSError:
            roles = {}
        fijo = roles.get(self.cfg.usuario)
        try:
            from .. import autorizados as AU
            red = CarpetaCompartida(self.e_carpeta.text())
            lista = AU.leer(red.raiz) if red.raiz and red.disponible else None
        except OSError:
            lista = None
        if lista is not None:
            modelo = self.c_perfil.model()
            for i, p in enumerate(PERFILES):
                ok = AU.autorizado(lista, self.cfg.usuario, p)
                it = modelo.item(i) if hasattr(modelo, "item") else None
                if it is not None:
                    it.setEnabled(ok)
                    it.setToolTip("" if ok else "Solo los líderes autorizados por el ejecutivo")
            if not AU.autorizado(lista, self.cfg.usuario, PERFILES[self.c_perfil.currentIndex()]):
                self.l_perfil_fijo.setText("(no estás en la lista de líderes autorizados)")
        if fijo in PERFILES:
            self.c_perfil.setCurrentIndex(PERFILES.index(fijo))
            self.c_perfil.setEnabled(False)
            self.l_perfil_fijo.setText("(definido por el administrador en roles.json)")

    def _buscar_recursos(self):
        host = self.e_host.text().strip() or SHARE_HOST_DEFAULT
        self.l_red.setText(f"Consultando \\\\{host}…")
        self.repaint()
        recursos = netshare.listar_recursos(host)
        self.c_recursos.clear()
        for r in recursos:
            self.c_recursos.addItem(r)
        self.l_red.setText(f"{len(recursos)} carpeta(s) compartida(s) encontradas en {host}."
                           if recursos else "No pude listar carpetas; usa «Examinar…».")
        if recursos:
            self.c_recursos.showPopup()

    def _elegir_recurso(self, _):
        self.e_carpeta.setText(netshare.ruta_unc(self.e_host.text() or SHARE_HOST_DEFAULT,
                                                 self.c_recursos.currentText()))
        self._probar_red()

    def _examinar_red(self):
        inicio = self.e_carpeta.text() or netshare.ruta_unc(self.e_host.text() or SHARE_HOST_DEFAULT)
        d = QFileDialog.getExistingDirectory(self, "Selecciona la carpeta compartida", inicio)
        if d:
            self.e_carpeta.setText(d.replace("/", "\\") if sys.platform == "win32" else d)
            self._probar_red()

    def _probar_red(self):
        ok, msg = netshare.accesible(self.e_carpeta.text())
        self.l_red.setText(("✅ " if ok else "⚠️ ") + msg)
        if ok:
            self._roles_fijados()

    def _dir_a(self, campo: QLineEdit):
        d = QFileDialog.getExistingDirectory(self, "Selecciona carpeta", campo.text())
        if d:
            campo.setText(d)

    def _examinar_cred(self):
        f, _ = QFileDialog.getOpenFileName(self, "credentials.json de Google", "", "JSON (*.json)")
        if f:
            self.e_cred.setText(f)
            self.b_google.setVisible(not self.asistente)

    # ------------------------------------------------------------------ Thunderbird: marcar como leido
    def _grupo_puente_tb(self, poner):
        from PySide6.QtCore import QTimer
        g = QGroupBox("Thunderbird: marcar como leído")
        f = QFormLayout(g)
        f.addRow(QLabel("Con el complemento de Enaap, lo que marcas como atendido queda leído en Thunderbird "
                        "(en Gmail, Outlook.com u otra cuenta IMAP, también en el servidor: se ve leído en el "
                        "webmail y en el celular). Además, «Abrir» muestra el correo en Thunderbird mismo. "
                        "Outlook de escritorio no lo necesita: ya se marca leído solo.",
                        wordWrap=True, objectName="sub"))
        self.l_puente = QLabel()
        self.l_puente.setWordWrap(True)
        f.addRow("Estado:", self.l_puente)
        b_inst = _boton("Instalar en Thunderbird")
        b_inst.setProperty("secundario", False)
        b_inst.clicked.connect(self._instalar_puente_tb)
        b_carp = _boton("Abrir carpeta del complemento")
        b_carp.clicked.connect(self._carpeta_puente_tb)
        f.addRow("", _fila(b_inst, b_carp, "stretch"))
        b_rep = _boton("Revisar correos repetidos…")
        b_rep.setToolTip("Si Thunderbird se cerró a la fuerza y reaparecieron en la Bandeja de entrada correos que "
                         "tus reglas ya habían movido a carpetas: los encuentra y, si confirmas, los pasa a una carpeta de revisión (nunca borra)")
        b_rep.clicked.connect(self._repetidos_tb)
        f.addRow("", _fila(b_rep, "stretch"))
        poner("correo", g)
        self._t_puente = QTimer(self, interval=3000, timeout=self._estado_puente_tb)
        self._t_puente.start()
        self._estado_puente_tb()

    def _pintar_estado(self):
        """Tabla de «Estado de Enaap» (solo si la seccion esta a la vista: no gasta en segundo plano)."""
        if not self.t_estado.isVisible() and self.t_estado.rowCount():
            return
        from .. import diagnostico
        from datetime import datetime
        est = diagnostico.estado()
        filas = []
        for comp in diagnostico.COMPONENTES:
            e = est.get(comp)
            if comp == "Complemento de Thunderbird":
                from .. import puente_tb
                p = puente_tb.puente()
                if p is None:
                    continue
                e = {"ok": p.conectado, "detalle": (f"Conectado · versión {p.version_complemento}" if p.conectado else
                                                    "Thunderbird cerrado o sin el complemento de Enaap"),
                     "ultima_ok": datetime.fromtimestamp(p.ultimo_contacto).isoformat(timespec="seconds")
                     if p.ultimo_contacto else ""}
            if e is None:
                filas.append((comp, "—", "", "Todavía no se usó (o no está configurado)"))
                continue
            marca = "✅ Bien" if e.get("ok") else f"⚠️ Falla ({e.get('fallos', 1)} seguidas)" if e.get("fallos") else "⚠️"
            cuando = e.get("ultima_ok", "")
            try:
                cuando = datetime.fromisoformat(cuando).strftime("%d/%m %H:%M") if cuando else "nunca"
            except ValueError:
                pass
            filas.append((comp, marca, cuando, e.get("detalle", "")))
        self.t_estado.setRowCount(len(filas))
        from PySide6.QtWidgets import QTableWidgetItem
        for i, fila in enumerate(filas):
            for j, val in enumerate(fila):
                it = QTableWidgetItem(str(val))
                if j == 3:
                    it.setToolTip(str(val))
                self.t_estado.setItem(i, j, it)
        errs = diagnostico.errores_recientes()[:8]
        if errs:
            self.l_errores.setText("<b>Errores recientes</b><br>" + "<br>".join(
                f"{html.escape(x['cuando'][11:16])} · {html.escape(x['componente'])}: {html.escape(x['detalle'][:160])}"
                for x in errs))
        else:
            self.l_errores.setText("Sin errores recientes.")

    def _exportar_diagnostico(self):
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog
        from .. import diagnostico
        escritorio = next((d for d in (Path.home() / "Desktop", Path.home() / "Escritorio") if d.is_dir()), Path.home())
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar diagnóstico",
                                              str(escritorio / diagnostico.nombre_exportacion()), "ZIP (*.zip)")
        if not ruta:
            return
        try:
            diagnostico.exportar(Path(ruta), self.cfg)
        except Exception as e:
            QMessageBox.warning(self, "Exportar diagnóstico", f"No pude armar el archivo: {e}")
            return
        QMessageBox.information(self, "Exportar diagnóstico", f"Listo: {ruta}\n\nNo incluye tus correos, "
                                "recordatorios ni contraseñas. Mándalo a soporte.")

    def _buscar_actualizacion(self):
        """Busca (y si hay, instala para el proximo arranque) sin congelar la ventana."""
        import threading
        from PySide6.QtWidgets import QApplication
        if self.e_token.text().strip():                    # permiso recien pegado: se usa ya
            from .. import actualizar
            try:
                actualizar.guardar_permiso(self.cfg, self.e_token.text())
            except Exception as e:
                self.l_act.setText(f"⚠️ No pude guardar el permiso: {html.escape(str(e))}")
                return
        self.l_act.setText("⏳ Buscando…")
        self._res_act = None
        cfg = self.cfg

        cfg.canal_actualizaciones = self.c_canal.currentData()

        def tarea():
            from .. import actualizar
            try:
                n, que = actualizar.buscar(cfg)
                if n is not None and que == "nueva":
                    actualizar.descargar(cfg, n)
                actualizar.compartir_canales(cfg)
                self._res_act = (n, que)
            except Exception as e:
                self._res_act = (None, f"⚠️ {e}")
        threading.Thread(target=tarea, daemon=True).start()
        app = getattr(QApplication.instance(), "_enaap", None)

        def mirar():
            if self._res_act is None:
                QTimer.singleShot(300, mirar)
                return
            n, que = self._res_act
            from .. import actualizar
            self.b_volver.setVisible(bool(actualizar.estado().get("activo")))
            if n is not None and que == "nueva":
                notas = "".join(f"<br>• {html.escape(x)}" for x in (n.notas or [])[:5])
                self.l_act.setText(f"✅ <b>Actualización del {actualizar.fecha(n.numero)} instalada</b>{notas}"
                                   "<br>Se aplica al reiniciar Enaap.")
                if app is not None and QMessageBox.question(
                        self, "Actualización lista", "La actualización está lista. ¿Reiniciar Enaap ahora? "
                        "(unos segundos, no pierdes nada)") == QMessageBox.Yes:
                    app.reiniciar()
            elif n is not None and que == "requiere_portable":
                self.l_act.setText("Hay una versión nueva que necesita el <b>portable completo</b> (cambió una "
                                   "pieza de base). Descárgalo de la página de Releases.")
            else:
                self.l_act.setText(html.escape(que))
        QTimer.singleShot(300, mirar)

    def _volver_portable(self):
        from .. import actualizar
        if QMessageBox.question(self, "Actualizaciones", "¿Dejar de usar la actualización instalada y volver a la "
                                "versión del portable? Se aplica al reiniciar Enaap (tus datos no se tocan).") \
                != QMessageBox.Yes:
            return
        actualizar.volver_al_portable()
        self.b_volver.hide()
        self.l_act.setText("Listo: al reiniciar, Enaap usa la versión del portable.")

    def _repetidos_tb(self):
        """Ventana aparte y NO modal: mientras Thunderbird revisa, Enaap se sigue usando normalmente."""
        from .repetidos_tb import DialogoRepetidos
        d = getattr(self, "_dlg_repetidos", None)
        if d is None or not d.isVisible():
            d = DialogoRepetidos(None)
            self._dlg_repetidos = d
        d.show()
        d.raise_()
        d.activateWindow()

    def _estado_puente_tb(self):
        from .. import puente_tb
        p = puente_tb.puente()
        if p is None:
            self.l_puente.setText("Inactivo: se activa al usar una cuenta de Thunderbird en «Trabajar con».")
        elif p.conectado:
            self.l_puente.setText(f"<span style='color:#188A5C'><b>✔ Conectado</b></span> · Thunderbird está "
                                  f"marcando como leído lo que atiendes ({len(p.leer)} en cola).")
        else:
            self.l_puente.setText("<span style='color:#C6821E'><b>Sin conectar</b></span> · instala el complemento "
                                  "y abre Thunderbird" + (f" ({len(p.leer)} correo(s) esperando)" if p.leer else "") + ".")

    def _instalar_puente_tb(self):
        n = getattr(self, "nucleo", None)
        if n is None:
            return
        try:
            xpi, perfiles = n.instalar_complemento_tb()
        except Exception as e:
            QMessageBox.warning(self, "Complemento de Thunderbird",
                                f"No pude armar el complemento: {e}\n\nCierra Thunderbird, espera unos segundos y "
                                "vuelve a pulsar «Instalar en Thunderbird». Si sigue, mueve la carpeta de Enaap fuera "
                                "de Descargas (por ejemplo a Documentos) y ábrelo desde ahí.")
            return
        from .. import puente_tb
        fallidos = getattr(puente_tb.puente(), "fallidos", []) if puente_tb.puente() else []
        if fallidos and not perfiles:
            QMessageBox.warning(
                self, "Complemento de Thunderbird",
                "Thunderbird está abierto y tiene cargado el complemento anterior, así que no lo pude reemplazar."
                "<br><br><b>Cierra Thunderbird</b> y vuelve a pulsar «Instalar en Thunderbird».<br><br>"
                "O instálalo a mano: en Thunderbird, <b>Herramientas → Complementos y temas → ⚙ → Instalar "
                f"complemento desde archivo…</b> y elige:<br><code>{xpi}</code>")
            return
        if perfiles:
            QMessageBox.information(
                self, "Complemento de Thunderbird",
                "Listo. La próxima vez que abras Thunderbird te preguntará si activas «Agente Enaap»: "
                "pulsa <b>Activar</b>.<br><br>Si no aparece la pregunta, instálalo a mano: en Thunderbird, "
                "<b>Herramientas → Complementos y temas → ⚙ → Instalar complemento desde archivo…</b> y elige:<br>"
                f"<code>{xpi}</code>")
        else:
            QMessageBox.information(
                self, "Complemento de Thunderbird",
                "No encontré el perfil de Thunderbird para dejarlo listo. Instálalo a mano: en Thunderbird, "
                "<b>Herramientas → Complementos y temas → ⚙ → Instalar complemento desde archivo…</b> y elige:<br>"
                f"<code>{xpi}</code>")
        self._estado_puente_tb()

    def _carpeta_puente_tb(self):
        n = getattr(self, "nucleo", None)
        if n is None:
            return
        try:
            xpi, _ = n.instalar_complemento_tb()
        except Exception as e:
            QMessageBox.warning(self, "Complemento de Thunderbird", str(e))
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(xpi.parent)))

    def _mostrar_fondo(self, *_):
        es = self.c_tema_app.currentData() == "paisaje"
        for w in (self.b_fondo, self.b_fondo_quitar, self.l_fondo):
            w.setVisible(es)
        if hasattr(self._f_tema, "setRowVisible"):
            self._f_tema.setRowVisible(self.fila_fondo, es)      # la fila «Fondo:» solo con el paisaje
        from pathlib import Path
        self.l_fondo.setText(Path(self._fondo).name if self._fondo else "Paisaje al atardecer de Enaap")
        self.b_fondo_quitar.setVisible(es and bool(self._fondo))

    def _poner_fondo(self, ruta: str):
        self._fondo = ruta
        self._mostrar_fondo()
        if hasattr(self, "_marcar_cambio"):
            self._marcar_cambio()

    def _elegir_fondo(self):
        from PySide6.QtWidgets import QFileDialog
        ruta, _ = QFileDialog.getOpenFileName(self, "Foto de fondo", "", "Imágenes (*.jpg *.jpeg *.png *.bmp *.webp)")
        if ruta:
            self._poner_fondo(ruta)

    def _probar_sonido(self):
        from types import SimpleNamespace
        from .. import sonidos
        if not sonidos.tocar(SimpleNamespace(sonidos=True, sonido_volumen=self.s_volumen.value()), "yay"):
            QMessageBox.information(self, "Sonidos", "Los sonidos solo suenan en Windows.")

    # ------------------------------------------------------------------ disfraces
    def _llenar_temas(self, actual: str):
        from .temas import ganado, modulos_disponibles, todos
        nombres = modulos_disponibles()
        self.c_tema.clear()
        self.c_tema.addItem("Automático según la fecha", "auto")
        self.c_tema.addItem("Sin disfraz", "ninguno")
        for t in todos():
            if not ganado(t, self.cfg):
                continue
            extra = "" if t.modulo in ("fechas", "divertidos", "anime") else f"  [{nombres.get(t.modulo, '')}]"
            self.c_tema.addItem(f"{t.grupo} · {t.nombre}{extra}", t.clave)
        self.c_tema.setCurrentIndex(max(0, self.c_tema.findData(actual)))

    def _llenar_modulos(self, inactivos):
        from PySide6.QtWidgets import QListWidgetItem
        from .temas import MODULOS_EXTRA, modulos_disponibles
        self.l_modulos.clear()
        for mid, nombre in modulos_disponibles().items():
            info = MODULOS_EXTRA.get(mid, {})
            origen = {"local": " · en este equipo", "red": " · carpeta de red",
                      "incluido": " · incluido"}.get(info.get("origen"), "")
            txt = nombre + origen + (f"  ⚠ {info['error']}" if info.get("error") else "")
            it = QListWidgetItem(txt)
            it.setData(Qt.UserRole, mid)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if mid in (inactivos or []) else Qt.Checked)
            if info.get("disfraces"):
                it.setToolTip("Disfraces: " + ", ".join(info["disfraces"]))
            self.l_modulos.addItem(it)

    def _inactivos_marcados(self):
        return [self.l_modulos.item(i).data(Qt.UserRole) for i in range(self.l_modulos.count())
                if self.l_modulos.item(i).checkState() != Qt.Checked]

    def _releer_modulos(self):
        from .. import modulos_disfraz
        inactivos = self._inactivos_marcados()
        modulos_disfraz.recargar(self.cfg)
        self._llenar_modulos(inactivos)
        self._llenar_temas(self.c_tema.currentData())

    def _instalar_modulo(self):
        from .. import modulos_disfraz
        ruta, _ = QFileDialog.getOpenFileName(self, "Instalar módulo de disfraces", "", "Módulo de Enaap (*.zip)")
        if not ruta:
            return
        try:
            carpeta = modulos_disfraz.instalar_zip(ruta)
        except Exception as e:
            QMessageBox.warning(self, "Disfraces", f"No pude instalar el módulo:\n{e}")
            return
        self._releer_modulos()
        QMessageBox.information(self, "Disfraces", f"Módulo instalado en:\n{carpeta}")

    def _abrir_carpeta_disfraces(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from .. import modulos_disfraz
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(modulos_disfraz.carpeta_local())))

    def _crear_ejemplo(self):
        from .. import modulos_disfraz
        carpeta = modulos_disfraz.crear_ejemplo()
        self._releer_modulos()
        QMessageBox.information(self, "Disfraces",
                                f"Creé un módulo de ejemplo con su plantilla y un LEEME en:\n{carpeta}\n\n"
                                "Cópialo con otro nombre, dibuja tu disfraz sobre plantilla_disfraz.png "
                                "y edita modulo.json.")
        self._abrir_carpeta_disfraces()

    # ------------------------------------------------------------------ copia de seguridad
    def _pintar_respaldo(self):
        from .. import respaldo
        from ..config import dir_datos
        try:
            lista = respaldo.listar(dir_datos())
        except OSError:
            lista = []
        if lista:
            u = lista[0]
            self.l_resp.setText(f"Última copia: {u['fecha']:%d/%m/%Y %H:%M} · {len(lista)} guardada(s) en "
                                f"{respaldo.carpeta(dir_datos())}")
        else:
            self.l_resp.setText("Todavía no hay copias.")

    def _respaldo_ahora(self):
        from .. import respaldo
        from ..config import dir_datos
        try:
            respaldo.crear(dir_datos(), copias=self.s_resp.value())
        except OSError as e:
            QMessageBox.warning(self, "Copia de seguridad", f"No pude crear la copia: {e}")
        self._pintar_respaldo()

    def _abrir_respaldos(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from .. import respaldo
        from ..config import dir_datos
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(respaldo.carpeta(dir_datos()))))

    def _restaurar(self):
        from PySide6.QtWidgets import QInputDialog
        from .. import respaldo
        from ..config import dir_datos
        lista = respaldo.listar(dir_datos())
        if not lista:
            QMessageBox.information(self, "Restaurar", "Todavía no hay copias de seguridad.")
            return
        etiquetas = [f"{x['fecha']:%d/%m/%Y %H:%M} · {x['nombre'].replace('_', ' ')} · {x['kb']} KB" for x in lista]
        elec, ok = QInputDialog.getItem(self, "Restaurar copia", "¿Qué copia restauro?", etiquetas, 0, False)
        if not ok:
            return
        x = lista[etiquetas.index(elec)]
        if QMessageBox.question(self, "Restaurar copia",
                                f"Se reemplazarán tus datos actuales por los del {x['fecha']:%d/%m/%Y %H:%M}.\n"
                                "Antes guardo una copia de cómo están ahora, por si te arrepientes.\n\n"
                                "Enaap se reiniciará. ¿Continuar?") != QMessageBox.Yes:
            return
        respaldo.programar_restauracion(dir_datos(), x["ruta"])
        from PySide6.QtWidgets import QApplication
        app = getattr(QApplication.instance(), "_enaap", None)
        if app is not None and hasattr(app, "reiniciar"):
            app.reiniciar()
        else:
            QMessageBox.information(self, "Restaurar copia", "Listo: la copia se aplicará al volver a abrir Enaap.")

    def leer(self) -> Config:
        c = self.cfg
        c.nombre = self.e_nombre.text().strip()
        c.perfil = self._perfil()
        c.carpeta_red = self.e_carpeta.text().strip()
        elegidas = self._marcadas()
        c.cuentas_correo = elegidas
        c.thunderbird_rutas = list(self._rutas_tb)
        clientes = {d["cliente"] for d in elegidas}
        c.cliente_correo = (clientes.pop() if len(clientes) == 1 else "varios") if clientes else "ninguno"
        c.cuenta_correo, c.cuenta_correo_nombre = "", ""      # reemplazado por cuentas_correo
        c.minutos_revision_correo = self.s_min.value()
        c.dias_correos = self.s_dias.value()
        c.todas_carpetas_correo = self.k_subcarpetas.isChecked()
        lista = lambda txt: [x.strip() for x in txt.replace(";", ",").split(",") if x.strip()]   # noqa: E731
        c.mis_correos = [x.lower() for x in lista(self.e_mis.text()) if "@" in x]
        c.copia_opcional = self.k_copia.isChecked()
        c.exonerar_palabras, c.exonerar_remitentes = [], []
        c.opcional_palabras = lista(self.e_opc_pal.text())
        c.remitentes_clave = lista(self.e_clave.text())
        c.agrupar_hilos = self.k_hilos.isChecked()
        c.opcional_remitentes = [x.lower() for x in lista(self.e_opc_rem.text())]
        c.seguimiento_activo = self.k_seg.isChecked()
        c.seguimiento_dias = self.s_seg.value()
        c.seguimiento_modo = self.c_seg.currentData()
        c.preparar_activo = self.k_prep.isChecked()
        c.preparar_minutos = self.s_prep.value()
        c.google_credenciales = self.e_cred.text().strip() if self.k_avanzado.isChecked() else ""
        asuntos = {}
        for r in range(self.t_asuntos.rowCount()):
            it = self.t_asuntos.item(r, 0)
            if it and it.text().strip():
                asuntos[it.text().strip().lower()] = self.t_asuntos.cellWidget(r, 1).value()
        c.asuntos = asuntos
        if not self.asistente:
            c.meta_diaria = self.s_meta.value()
            c.racha_fines_libres = self.k_fines.isChecked()
            c.foco_minutos = self.s_foco.value()
            c.respaldo_activo = self.k_resp.isChecked()
            c.respaldo_copias = self.s_resp.value()
            c.jornada_inicio = self.t_ini.time().toString("HH:mm")
            c.jornada_fin = self.t_fin.time().toString("HH:mm")
            if c.jornada_fin <= c.jornada_inicio:                  # salida antes que entrada: se ignora
                c.jornada_fin = "17:30" if c.jornada_inicio < "17:30" else "23:59"
            c.almuerzo = self.t_alm.time().toString("HH:mm")
            c.almuerzo_min = self.s_alm.value()
            c.dias_no_laborables = [x.strip() for x in self.e_no_lab.text().replace(";", ",").split(",") if x.strip()]
            c.silencio_reuniones = self.k_silencio.isChecked()
            c.tiempos_reales = self.k_tiempos.isChecked()
            c.bloqueo_dias = self.s_bloq.value()
            c.escalar_activo = self.k_escalar.isChecked()
            c.pulso_activo = self.k_pulso.isChecked()
            c.pausas_activas = self.k_pausas.isChecked()
            c.pausa_minutos = self.s_pausa.value()
            c.opcionales_resumen = self.k_opc.isChecked()
            c.objetivos_preguntar = self.k_obj.isChecked()
            c.registro_jornada = self.k_jor.isChecked()
            c.resumen_correo_activo = self.k_resc.isChecked()
            c.resumen_correo_para = self.e_resc.text().strip()
            c.caso_cobertura_min = self.s_cob.value()
            c.casos_dias = [i for i, k in enumerate(self.k_dias) if k.isChecked()] or list(range(7))
            c.casos_feriados = self.k_fer.isChecked()
            c.casos_sabado = self.e_sab.text().strip()
            c.casos_domingo = self.e_dom.text().strip()
            if hasattr(self, "c_repc"):
                c.reporte_casos = self.c_repc.currentData()
                c.reporte_casos_para = self.e_repc.text().strip()
            c.plan_matutino = self.k_plan.isChecked()
            c.cierre_activo = self.k_cierre.isChecked()
            c.tam_avatar = self.s_tam.value()
            c.sonidos = self.k_sonidos.isChecked()
            c.sonido_volumen = self.s_volumen.value()
            c.sonidos_interfaz = self.k_sonidos_ui.isChecked()
            c.animaciones = self.c_anim.currentData()
            c.tema = self.c_tema_app.currentData()
            c.ventana_integrada = self.k_integrada.isChecked()
            c.buscar_actualizaciones = self.k_buscar_act.isChecked()
            c.canal_actualizaciones = self.c_canal.currentData()
            c.compartir_actualizaciones = self.k_compartir_act.isChecked()
            if self.e_token.text().strip():
                from .. import actualizar
                try:
                    actualizar.guardar_permiso(c, self.e_token.text())
                    self.e_token.clear()
                    self.e_token.setPlaceholderText("Permiso guardado ✓ (escribe uno nuevo para cambiarlo)")
                except Exception as e:                       # nunca impide guardar lo demas
                    QMessageBox.warning(self, "Permiso de GitHub", f"No pude guardar el permiso: {e}\n\nEl resto de "
                                        "la configuración sí se guardó.")
            c.fondo_imagen = self._fondo
            from .modernos import poner_animaciones
            poner_animaciones(c.animaciones)
            c.sincronizar_agendas = self.k_sinc.isChecked()
            c.copiar_a_calendarios = self.k_copiar.isChecked()
            c.dias_sincronizar = self.s_dias_sinc.value()
            c.reacciones_correo = self.k_reacciones.isChecked()
            c.tema_avatar = self.c_tema.currentData()
            c.modulos_inactivos = [self.l_modulos.item(i).data(Qt.UserRole) for i in range(self.l_modulos.count())
                                   if self.l_modulos.item(i).checkState() != Qt.Checked]
            c.cumpleanos = self.e_cumple.text().strip()
            c.dias_pago = [int(x) for x in self.e_pago.text().replace(";", ",").split(",")
                           if x.strip().isdigit() and 1 <= int(x) <= 31]
            if sys.platform == "win32":
                _autoinicio(self.k_inicio.isChecked())
        return c

    def _guardar(self):
        if not self.e_nombre.text().strip():
            QMessageBox.warning(self, "Agente Enaap", "Escribe tu nombre para continuar.")
            return
        cfg = self.leer()
        cfg.configurado = True
        cfg.guardar()
        self.guardado.emit(cfg)


# --- inicio con Windows -------------------------------------------------------
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _comando() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    import os
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pyw}" "{os.path.join(raiz, "run.py")}"'


def _autoinicio_activo() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN) as k:
            winreg.QueryValueEx(k, "AgenteEnaap")
            return True
    except OSError:
        return False


def _autoinicio(activar: bool) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN, 0, winreg.KEY_SET_VALUE) as k:
        if activar:
            winreg.SetValueEx(k, "AgenteEnaap", 0, winreg.REG_SZ, _comando())
        else:
            try:
                winreg.DeleteValue(k, "AgenteEnaap")
            except OSError:
                pass
