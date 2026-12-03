"""
Configuracion, identidad del usuario y permisos por perfil.

La configuracion personal vive en %APPDATA%\\AgenteEnaap\\config.json (en Linux/Mac,
~/.agente_enaap). El usuario se identifica por su nombre de usuario de Windows
(USERNAME) + el nombre visible que escribe en el asistente de inicio.
"""

from __future__ import annotations

import getpass
import json
import os
import platform
import socket
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "AgenteEnaap"
SHARE_HOST_DEFAULT = "10.10.100.12"

PERFIL_EJECUTIVO = "ejecutivo"
PERFIL_SUPERVISOR = "supervisor"
PERFIL_AGENTE = "agente"
PERFILES = (PERFIL_EJECUTIVO, PERFIL_SUPERVISOR, PERFIL_AGENTE)
NOMBRE_PERFIL = {
    PERFIL_EJECUTIVO: "Ejecutivo",
    PERFIL_SUPERVISOR: "Supervisor",
    PERFIL_AGENTE: "Agente",
}

# Que puede hacer cada perfil.
PERMISOS = {
    PERFIL_EJECUTIVO: {
        "correo": True,
        "google": True,
        "destinos": ("local", "red", "google", "outlook", "thunderbird"),
        "convocatorias_a": "google",
        "ver_agenda_de": (PERFIL_SUPERVISOR, PERFIL_AGENTE),
        "reasignar": True,
    },
    PERFIL_SUPERVISOR: {
        "correo": True,
        "google": False,
        "destinos": ("local", "red", "outlook", "thunderbird"),
        "convocatorias_a": "local",
        "ver_agenda_de": (PERFIL_AGENTE,),
        "reasignar": True,
    },
    PERFIL_AGENTE: {
        "correo": False,
        "google": False,
        "destinos": ("local", "red"),
        "convocatorias_a": None,
        "ver_agenda_de": (),
        "reasignar": False,
    },
}

# Asuntos vigilados por defecto: palabra clave -> peso de criticidad (1..5)
ASUNTOS_DEFECTO = {
    "urgente": 5,
    "critico": 5,
    "crítico": 5,
    "incidencia": 4,
    "escalamiento": 4,
    "reclamo": 4,
    "aprobacion": 3,
    "aprobación": 3,
    "informe": 2,
    "reporte": 2,
    "reunion": 2,
    "reunión": 2,
}


def dir_datos() -> Path:
    # Modo portable: si junto al .exe existe la carpeta "datos", todo se guarda ahi.
    import sys
    if os.environ.get("ENAAP_DATOS"):                  # prueba de arranque / pruebas: carpeta aparte
        p = Path(os.environ["ENAAP_DATOS"])
        p.mkdir(parents=True, exist_ok=True)
        return p
    if getattr(sys, "frozen", False):
        portable = Path(sys.executable).resolve().parent / "datos"
        if portable.is_dir():
            return portable
    base = os.environ.get("APPDATA")
    p = Path(base) / APP_NAME if base else Path.home() / ".agente_enaap"
    p.mkdir(parents=True, exist_ok=True)
    return p


def usuario_windows() -> str:
    for var in ("USERNAME", "USER", "LOGNAME"):
        v = os.environ.get(var)
        if v:
            return v.strip().lower()
    try:
        return getpass.getuser().strip().lower()
    except Exception:
        return "desconocido"


def equipo() -> str:
    try:
        return socket.gethostname()
    except Exception:
        return platform.node() or "equipo"


@dataclass
class Config:
    usuario: str = field(default_factory=usuario_windows)
    nombre: str = ""
    perfil: str = PERFIL_AGENTE
    carpeta_red: str = ""                 # p.ej. \\10.10.100.12\Agenda
    cliente_correo: str = "outlook"       # outlook | thunderbird | ninguno
    thunderbird_perfil: str = ""          # ruta a perfil; vacio = autodetectar
    cuenta_correo: str = ""               # (version anterior) una sola cuenta elegida
    cuenta_correo_nombre: str = ""
    # cuentas elegidas, de uno o ambos clientes: [{"cliente","id","nombre","perfil"}]
    cuentas_correo: list = field(default_factory=list)
    thunderbird_rutas: list = field(default_factory=list)   # carpetas de Thunderbird elegidas a mano
    google_credenciales: str = ""         # ruta a credentials.json (OAuth escritorio)
    google_calendario: str = "primary"
    asuntos: dict = field(default_factory=lambda: dict(ASUNTOS_DEFECTO))
    minutos_revision_correo: int = 5
    dias_correos: int = 30                # revisar todos los correos de los ultimos N dias
    meta_diaria: int = 3                  # logros por dia para mantener la racha
    racha_fines_libres: bool = True       # sabado y domingo no rompen la racha
    todas_carpetas_correo: bool = True    # tambien subcarpetas (no enviados/papelera/spam)
    agenda_thunderbird: bool = True       # leer los calendarios de Thunderbird en "Mi agenda"
    avisar_externos: bool = True          # avisar tambien los eventos de Google / Thunderbird
    sincronizar_agendas: bool = True      # los eventos de Outlook/Google/Thunderbird pasan a Enaap (enlazados)
    copiar_a_calendarios: bool = True     # ...y se copian a los demas calendarios conectados y a la red
    dias_sincronizar: int = 30            # cuantos dias hacia adelante se sincronizan
    aviso_externos_min: int = 10
    orden_correos: str = "prioridad"      # prioridad | antiguos | nuevos
    ver_correos: str = "pendientes"       # pendientes | todos (pestaña Correos)
    resumen_ultimo_dia: str = ""          # fecha ISO del ultimo resumen mostrado
    posicion: list = field(default_factory=list)   # [x, y] del avatar
    tam_avatar: int = 150
    tema_avatar: str = "auto"          # auto (segun la fecha) | ninguno | clave de ui/temas.py
    cumpleanos: str = ""               # DD/MM, para el disfraz de cumpleaños
    dias_pago: list = field(default_factory=lambda: [15, 30])   # 30 = fin de mes
    modulos_inactivos: list = field(default_factory=list)      # modulos de disfraces que el usuario apago
    mis_correos: list = field(default_factory=list)   # mis direcciones (ademas de las de las cuentas)
    remitentes_clave: list = field(default_factory=list)   # jefe, gerencia…: suben de prioridad siempre
    agrupar_hilos: bool = True         # varios correos de la misma conversacion = un pendiente
    copia_opcional: bool = True        # los correos en copia no son pendientes: van a «En copia (opcional)»
    exonerar_palabras: list = field(default_factory=list)      # (obsoleto: se fusiona con opcional_*)
    exonerar_remitentes: list = field(default_factory=list)
    opcional_palabras: list = field(default_factory=lambda: ["comunicado", "boletín", "newsletter", "circular",
                                                             "cumpleaños", "felicitaciones", "aniversario"])
    opcional_remitentes: list = field(default_factory=lambda: ["noreply", "no-reply", "no_responder"])
    seguimiento_activo: bool = True    # avisar si un correo enviado no tiene respuesta
    seguimiento_dias: int = 3          # dias habiles de espera antes de avisar
    seguimiento_modo: str = "vigilados"   # vigilados (asuntos vigilados) | todos
    seguimiento_ventana: int = 14      # enviados de los ultimos N dias
    foco_minutos: int = 25             # bloque de concentracion por defecto
    preparar_activo: bool = True       # juntar correos relacionados antes de cada reunion
    preparar_minutos: int = 15         # cuanto antes de la reunion
    acta_ofrecer: bool = True          # al terminar una reunion, ofrecer anotar el acta
    jornada_inicio: str = "08:30"      # plan del dia
    jornada_fin: str = "17:30"
    almuerzo: str = "13:00"
    almuerzo_min: int = 60
    dias_no_laborables: list = field(default_factory=list)   # ["24/12/2026", ...] ademas de los feriados
    silencio_reuniones: bool = True    # el avatar no habla durante las reuniones
    bloqueo_dias: int = 3              # cada cuantos dias habiles recordar una tarea bloqueada
    tiempos_reales: bool = True        # el plan del dia usa lo que realmente te toman las tareas
    respaldo_activo: bool = True       # copia de seguridad diaria de los datos locales
    respaldo_copias: int = 14
    respaldo_ultimo: str = ""
    escalar_activo: bool = True        # tareas asignadas/delegadas que vencen: avisar a la persona y luego al supervisor
    pulso_activo: bool = True          # preguntar una vez al dia «¿como vas?»
    pulso_fecha: str = ""
    pulso_valor: str = ""              # tranquilo | a_tope | ayuda
    pausas_activas: bool = True
    pausa_minutos: int = 90
    opcionales_resumen: bool = True    # los viernes, resumen de los opcionales de la semana
    opcionales_ultimo: str = ""        # semana (lunes ISO) del ultimo resumen ofrecido
    reconocimientos_vistos: list = field(default_factory=list)
    tipos_caso: list = field(default_factory=list)   # [] = los de casos.TIPOS_DEFECTO (o los del equipo en red)
    caso_lider: str = ""
    perfil_establecido: str = ""
    caso_cobertura_min: int = 15
    casos_dias: list = field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])   # plazos de casos: lunes a domingo
    casos_feriados: bool = True        # los feriados tambien son dias de trabajo para los plazos
    casos_sabado: str = ""             # «HH:MM-HH:MM» si el sabado tiene otro horario ("" = el de la jornada)
    casos_domingo: str = ""       # si el lider no toma el caso en este tiempo (o no esta), pasa a otro
    reporte_casos: str = ""            # "" | diario | semanal: el PDF de casos llega por correo (lideres)
    reporte_casos_para: str = ""
    reporte_casos_ultimo: str = ""       # ultimo perfil validado (al que se vuelve si se intenta uno no autorizado)               # ultimo lider (supervisor) al que derive un caso
    resumen_correo_activo: bool = False   # enviarme cada mañana el resumen del dia por correo
    resumen_correo_para: str = ""
    resumen_correo_ultimo: str = ""
    registro_jornada: bool = True      # anotar primera y ultima actividad del dia (privado)
    objetivos_preguntar: bool = True   # el lunes, pedir los objetivos de la semana
    objetivos_ultimo: str = ""
    plan_matutino: bool = True         # ofrecer el plan del dia al empezar la jornada
    plan_ultimo: str = ""              # dia en que se ofrecio por ultima vez
    cierre_activo: bool = True         # resumen al terminar la jornada
    cierre_ultimo: str = ""
    compromisos_ultimo: str = ""       # dia del ultimo aviso «hoy vencen tus compromisos»
    # ausencia (vacaciones, licencia...): traspaso de pendientes
    ausencia_desde: str = ""           # AAAA-MM-DD
    ausencia_hasta: str = ""
    ausencia_motivo: str = ""
    ausencia_a: str = "auto"           # auto (repartir) | usuario que recibe todo
    ausencia_devolver: bool = True     # al volver, recuperar lo que siga pendiente
    ausencia_estado: str = ""          # "" | programada | activa
    sonidos: bool = False              # sonidos opcionales (pop, campanita, alerta, yay)
    sonido_volumen: int = 40           # 0-100
    sonidos_interfaz: bool = True      # clic al cambiar de sección y sonido suave en los avisos
    tema: str = "claro"                # claro | cristal | medianoche | paisaje; se aplica al iniciar
    canal_actualizaciones: str = "estable"  # estable (equipo) | pruebas (recibe los cambios antes)
    buscar_actualizaciones: bool = True   # al abrir y cada 3 h: carpeta de red y GitHub
    compartir_actualizaciones: bool = True  # lo que se baja de GitHub queda en la carpeta de red para el equipo
    token_actualizaciones: str = ""       # permiso de SOLO LECTURA de GitHub, cifrado con Windows (DPAPI)
    ventana_integrada: bool = True     # sin la barra de Windows: botones de ventana en la cabecera de Enaap
    fondo_imagen: str = ""             # «Vidrio sobre paisaje»: foto propia de fondo (vacio: el paisaje de Enaap)
    hoy_secciones_plegadas: list = field(default_factory=list)   # Hoy: secciones contraidas
    hoy_resumen_oculto: bool = False   # Hoy: saludo y tarjetas plegados para dar espacio a la lista
    zoom_linea: int = 132              # ancho de una hora en la linea de tiempo (px); 132 = 100 %
    animaciones: str = "siempre"       # siempre | windows (según «Mostrar animaciones» de Windows) | nunca
    disfraces_ganados: list = field(default_factory=list)   # premios desbloqueados (retos)
    retos_ganados: list = field(default_factory=list)       # semanas ganadas (AAAA-Snn)
    reacciones_correo: bool = True     # Enaap reacciona a correos urgentes y a la bandeja en cero
    reporte_viernes: bool = True       # el viernes por la tarde, ofrecer el reporte semanal
    reporte_ultima: str = ""           # semana ISO del ultimo ofrecimiento (AAAA-Snn)
    sonido: bool = True
    configurado: bool = False

    # --- persistencia ----------------------------------------------------
    @classmethod
    def ruta(cls) -> Path:
        return dir_datos() / "config.json"

    @classmethod
    def cargar(cls) -> "Config":
        p = cls.ruta()
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                cfg = cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
                cfg.usuario = usuario_windows()      # siempre el de la sesion actual
                if cfg.perfil not in PERFILES:
                    cfg.perfil = PERFIL_AGENTE
                if cfg.tema not in ("claro", "cristal", "medianoche", "paisaje"):
                    cfg.tema = "claro"           # una version anterior guardaba aqui el disfraz del avatar
                return cfg
            except Exception:
                pass
        return cls()

    def guardar(self) -> None:
        from .archivos import escribir_texto
        escribir_texto(self.ruta(), json.dumps(asdict(self), ensure_ascii=False, indent=2))

    # --- permisos ----------------------------------------------------------
    @property
    def permisos(self) -> dict:
        return PERMISOS[self.perfil]

    def puede(self, clave: str) -> bool:
        return bool(self.permisos.get(clave))

    @property
    def nombre_visible(self) -> str:
        return self.nombre or self.usuario
