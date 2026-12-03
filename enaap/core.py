"""
Nucleo del agente: une configuracion, agenda, correo, Google y temporizadores.
Emite señales Qt que consumen el avatar (overlay) y el panel.

El trabajo lento (Outlook COM, red SMB, Google) corre en UN hilo de fondo
(ThreadPoolExecutor de 1 worker), para que los objetos COM queden siempre en el
mismo hilo y la interfaz nunca se congele.
"""

from __future__ import annotations

import json
import re
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from . import mood, priority
from .config import Config, PERFIL_AGENTE, dir_datos
from .mail import crear_lector
from .models import NOMBRE_PRIORIDAD, Correo, Recordatorio, ahora_iso, parse_iso
from .storage import Agenda
from .summary import resumir


class _Persistente:
    """Conjunto de ids persistido en disco (correos atendidos, convocatorias importadas)."""

    def __init__(self, nombre: str):
        self.ruta = dir_datos() / nombre
        try:
            self.orden = list(dict.fromkeys(json.loads(self.ruta.read_text(encoding="utf-8"))))
        except Exception:
            self.orden = []
        self.datos = set(self.orden)

    def __contains__(self, k):
        return k in self.datos

    def _escribir(self):
        self.orden = self.orden[-5000:]                  # se conservan los mas recientes
        self.datos = set(self.orden)
        self.ruta.write_text(json.dumps(self.orden), encoding="utf-8")

    def add(self, k):
        if k in self.datos:
            return
        self.orden.append(k)
        self._escribir()

    def discard(self, k):
        if k not in self.datos:
            return
        self.orden = [x for x in self.orden if x != k]
        self._escribir()


class _Pospuestos:
    """Correos dejados «para después»: {id: "AAAA-MM-DDTHH:MM"} (vuelven a esa hora)."""

    def __init__(self, nombre: str):
        self.ruta = dir_datos() / nombre
        try:
            self.datos: dict[str, str] = dict(json.loads(self.ruta.read_text(encoding="utf-8")))
        except Exception:
            self.datos = {}
        self.version = 0

    def _guardar(self):
        self.version += 1
        limite = (datetime.now() - timedelta(days=30)).isoformat()
        self.datos = {k: v for k, v in self.datos.items() if v > limite}
        try:
            self.ruta.write_text(json.dumps(self.datos), encoding="utf-8")
        except OSError:
            pass

    def poner(self, k: str, hasta: datetime):
        self.datos[k] = hasta.isoformat(timespec="minutes")
        self._guardar()

    def quitar(self, k: str):
        if self.datos.pop(k, None) is not None:
            self._guardar()

    def ocultos(self, ahora: datetime) -> set:
        ya = ahora.isoformat(timespec="minutes")
        return {k for k, v in self.datos.items() if v > ya}

    def vencidos(self, ahora: datetime) -> list[str]:
        ya = ahora.isoformat(timespec="minutes")
        return [k for k, v in self.datos.items() if v <= ya]


class _Registro:
    """Detalle de lo atendido (asunto, remitente, hora) para el historial: {id: {...}}."""

    def __init__(self, nombre: str):
        self.ruta = dir_datos() / nombre
        try:
            self.datos: dict[str, dict] = dict(json.loads(self.ruta.read_text(encoding="utf-8")))
        except Exception:
            self.datos = {}

    def _guardar(self):
        if len(self.datos) > 20000:
            orden = sorted(self.datos.items(), key=lambda kv: kv[1].get("fecha", ""))
            self.datos = dict(orden[-20000:])
        try:
            self.ruta.write_text(json.dumps(self.datos, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def anotar(self, correos, atendido: bool = True):
        ahora = datetime.now().isoformat(timespec="minutes")
        for c in correos:
            if atendido:
                self.datos[c.id] = {"fecha": ahora, "asunto": c.asunto, "remitente": c.remitente,
                                    "cuenta": c.cuenta, "recibido": c.recibido.isoformat(timespec="minutes")}
            else:
                self.datos.pop(c.id, None)
        self._guardar()


class _Compromisos:
    """Fecha de compromiso de correos: {id: "AAAA-MM-DD"}."""

    def __init__(self, nombre: str):
        self.ruta = dir_datos() / nombre
        try:
            self.datos: dict[str, str] = dict(json.loads(self.ruta.read_text(encoding="utf-8")))
        except Exception:
            self.datos = {}

    def poner(self, k: str, fecha: str | None):
        if fecha:
            self.datos[k] = fecha
        else:
            self.datos.pop(k, None)
        try:
            self.ruta.write_text(json.dumps(self.datos), encoding="utf-8")
        except OSError:
            pass


class _Atendidos:
    """Correos atendidos con la FECHA en que se atendieron: {id: "AAAA-MM-DD"}.
    (Antes solo se guardaba el id, y «Completado hoy» mostraba los de dias anteriores.)
    Admite el formato antiguo (lista de ids): esos quedan sin fecha, como atendidos antes."""

    def __init__(self, nombre: str):
        self.ruta = dir_datos() / nombre
        try:
            crudo = json.loads(self.ruta.read_text(encoding="utf-8"))
        except Exception:
            crudo = {}
        self.datos: dict[str, str | None] = (dict(crudo) if isinstance(crudo, dict)
                                             else {k: None for k in crudo})
        self.version = 0

    def __contains__(self, k):
        return k in self.datos

    def __len__(self):
        return len(self.datos)

    def _guardar(self):
        self.version += 1
        if len(self.datos) > 8000:          # conservar los mas recientes
            orden = sorted(self.datos.items(), key=lambda kv: kv[1] or "")
            self.datos = dict(orden[-8000:])
        try:
            self.ruta.write_text(json.dumps(self.datos), encoding="utf-8")
        except OSError:
            pass

    def add(self, k):
        self.datos[k] = date.today().isoformat()
        self._guardar()

    def discard(self, k):
        if self.datos.pop(k, "∅") != "∅":
            self._guardar()

    def varios(self, ids, atendido: bool = True):
        hoy = date.today().isoformat()
        for k in ids:
            if atendido:
                self.datos[k] = hoy
            else:
                self.datos.pop(k, None)
        self._guardar()

    def de_hoy(self) -> set:
        hoy = date.today().isoformat()
        return {k for k, v in self.datos.items() if v == hoy}


class Nucleo(QObject):
    recordar = Signal(object)              # Recordatorio que vence ahora
    decir = Signal(str, int)               # texto para el globo, segundos
    animo_cambio = Signal(object)          # mood.Animo
    datos_cambio = Signal()                # refrescar panel
    correos_cambio = Signal()
    resumen_listo = Signal(object)         # dict de summary.resumir
    asignados = Signal(list)               # recordatorios que me reasignaron
    perfil_revocado = Signal(str)          # mi perfil de lider ya no esta autorizado (lista en red)
    caso_alerta = Signal(object, str)      # (recordatorio con caso, "nuevo" | "por_vencer" | "vencido")
    aprobacion_resuelta = Signal(list)     # mis tareas a las que el supervisor dio (o no) el visto bueno
    escalados = Signal(list)               # tareas que asigne/delegue, vencidas y sin cerrar tras avisar
    reconocido = Signal(list)              # «¡Bien hecho!» que me enviaron
    espera_clave = Signal(object)          # correo de remitente clave que espera mas de lo habitual
    delegados_listos = Signal(list)        # seguimientos cerrados porque la otra persona termino
    comentados = Signal(list)              # [(rec, comentario)] que otros dejaron en mis tareas
    sugerir_google = Signal(list)          # convocatorias para agregar a Google con un clic
    google_conectado = Signal(bool, str)   # resultado de "Conectar con Google"
    google_url = Signal(str)               # pagina de permisos de Google para abrir
    agenda_google_cambio = Signal()        # llegaron los eventos de Google para "Mi agenda"
    equipo_cambio = Signal()               # llego una copia nueva de la agenda del equipo
    racha_evento = Signal(str, str)        # (tipo, mensaje): meta cumplida, medalla, aviso
    seguimiento_aviso = Signal(list)       # enviados sin respuesta que aun no se avisaron hoy
    foco_cambio = Signal(object)           # dict del bloque de concentracion, o None al terminar
    preparar_reunion = Signal(object)      # preparar.Preparacion: correos relacionados con la reunion
    aviso_recibido = Signal(dict)          # aviso del supervisor para mostrar en el globo
    reto_cambio = Signal(object)           # reto de la semana (dict) o None
    reto_ganado = Signal(dict)             # ganaste el reto: premio desbloqueado
    correo_volvio = Signal(list)           # correos dejados «para despues» que volvieron
    cierre_dia = Signal(dict)              # resumen al terminar la jornada
    compromisos_hoy = Signal(list)         # [(tipo, objeto, fecha)] que vencen hoy o ya vencieron
    avisos_cambio = Signal()               # avisos enviados / confirmaciones de lectura actualizadas
    ofrecer_acta = Signal(dict)            # reunion que termino: ¿anotamos el acta?
    error = Signal(str)

    def __init__(self, cfg: Config):
        super().__init__()
        self.cfg = cfg
        self.google = None
        self.agenda = Agenda(cfg)
        self.lector = None
        self.correos: list[Correo] = []
        self.atendidos = _Atendidos("correos_atendidos.json")
        self.pospuestos = _Pospuestos("correos_pospuestos.json")
        self.registro = _Registro("historial_atendidos.json")
        self.compromisos = _Compromisos("compromisos_correo.json")
        from .racha import Historial
        self.historial = Historial(meta=cfg.meta_diaria, fines_libres=cfg.racha_fines_libres)
        self._aviso_racha = ""
        self.externos_avisados = _Persistente("eventos_externos_avisados.json")
        self._fuentes_ok: set = set()             # calendarios externos leidos bien (para sincronizar)
        self.iniciar_puente_tb()
        self.agenda_google_cambio.connect(self._espejar_externos)
        self.eventos_thunderbird: list[dict] = []
        self.eventos_outlook: list[dict] = []
        self.estadisticas_correo: list[dict] = []
        self._leyendo_correo = False
        self._pendientes_cache = None
        self.estado_correo = ""
        self.ultima_lectura_s = 0.0
        self.eventos_thunderbird_error = ""
        self.convocatorias = _Persistente("convocatorias_importadas.json")
        # Dos hilos de fondo: uno para el correo (los objetos COM de Outlook deben
        # quedarse siempre en el mismo hilo) y otro para la carpeta de red y Google.
        # Asi una red lenta no frena el correo ni, sobre todo, la interfaz.
        self.pool_correo = ThreadPoolExecutor(max_workers=1, thread_name_prefix="enaap-correo")
        self.pool_red = ThreadPoolExecutor(max_workers=1, thread_name_prefix="enaap-red")
        # copia en memoria de la carpeta compartida (el panel nunca lee la red directo)
        self.equipo: list[dict] = []                  # usuarios visibles para mi perfil
        self.usuarios_red: list[dict] = []            # todos los usuarios registrados
        self.agendas_equipo: dict[str, list[Recordatorio]] = {}
        self.equipo_actualizado: Optional[datetime] = None
        self.red_ok: Optional[bool] = None
        self.eventos_google: list[dict] = []          # eventos de Google Calendar (Mi agenda)
        self.eventos_google_error = ""
        self._equipo_en_curso = False
        self.ultimo_resumen: Optional[dict] = None
        self._ultimo_aviso_correo = datetime.min
        from .config import dir_datos
        from .seguimiento import EstadoSeguimiento
        self.enviados: list[Correo] = []
        self.seguimientos: list = []
        self.bandeja_enviados: list = []           # «Esperando respuesta» (Correos → Enviados)
        self.estado_seguimiento = EstadoSeguimiento(dir_datos() / "seguimiento.json")
        self.foco: Optional[dict] = None
        self.preparadas = _Persistente("reuniones_preparadas.json")
        self.avisos_vistos = _Persistente("avisos_vistos.json")
        self.avisos_pendientes: list[dict] = []   # recibidos y aun sin «Entendido»
        self.avisos_enviados: list[dict] = []     # los mios, con quien los leyo
        self.actas_ofrecidas = _Persistente("actas_ofrecidas.json")
        self.reto_actual: dict | None = None
        self._devueltos: set = set()          # ids que vuelven tras una ausencia (sin aviso de «te asignaron»)
        self._ausencia_en_curso = False
        self.t_foco = QTimer(self, singleShot=True, timeout=lambda: self.terminar_foco(True))
        self.aplicar_config(cfg)

        self.t_recordatorios = QTimer(self, interval=20_000, timeout=self.revisar_recordatorios)
        self.t_red = QTimer(self, interval=60_000, timeout=self._tick_red)
        self.t_correo = QTimer(self, timeout=self.revisar_correo)

    # ------------------------------------------------------------------ config
    def aplicar_config(self, cfg: Config) -> None:
        self.cfg = cfg
        if cfg.exonerar_palabras or cfg.exonerar_remitentes:      # «Ocultar» ahora es parte de «Opcional»
            cfg.opcional_palabras = list(dict.fromkeys(list(cfg.opcional_palabras) + list(cfg.exonerar_palabras)))
            cfg.opcional_remitentes = list(dict.fromkeys(list(cfg.opcional_remitentes) + list(cfg.exonerar_remitentes)))
            cfg.exonerar_palabras, cfg.exonerar_remitentes = [], []
            try:
                cfg.guardar()
            except Exception:
                pass
        from . import feriados
        feriados.poner_extra(cfg.dias_no_laborables, getattr(self, "_feriados_red", []))
        from . import casos as _casos
        _casos.configurar(cfg.casos_dias, cfg.casos_feriados, cfg.casos_sabado, cfg.casos_domingo)
        self.agenda.reconfigurar(cfg)
        self.google = None
        if cfg.puede("google"):
            from .gcal import GoogleCalendar, GoogleEnlace, resolver_credenciales
            cred = resolver_credenciales(cfg.google_credenciales)
            self.google = (GoogleCalendar(cred, cfg.google_calendario) if cred else GoogleEnlace())
        self.agenda.google = self.google
        from . import calendario_outlook
        usa_outlook = cfg.cliente_correo in ("outlook", "varios") or any(
            c.get("cliente") == "outlook" for c in cfg.cuentas_correo)
        self.outlook_cal = calendario_outlook.CalendarioOutlook() \
            if calendario_outlook.disponible() and (usa_outlook or not cfg.puede("correo")) else None
        self.agenda.outlook = self.outlook_cal
        self.agenda.thunderbird = self._importar_en_thunderbird
        self.agenda.avance = self._resumen_publico
        if hasattr(self, "historial"):
            self.historial.meta = max(1, cfg.meta_diaria)
            self.historial.fines_libres = cfg.racha_fines_libres
        self.lector = None
        self.correos = [] if not cfg.puede("correo") else self.correos

    def iniciar(self) -> None:
        self.t_recordatorios.start()
        self.t_red.start()
        if self.cfg.puede("correo"):
            self.t_correo.start(max(1, self.cfg.minutos_revision_correo) * 60_000)
            QTimer.singleShot(1500, self.revisar_correo)
        QTimer.singleShot(800, self.sincronizar)
        if self.cfg.carpeta_red:              # el agente tambien: lista de compañeros para «Me ausento»
            QTimer.singleShot(1500, self.refrescar_equipo)
        QTimer.singleShot(4000, self.refrescar_agenda_google)
        QTimer.singleShot(5000, self.refrescar_agenda_thunderbird)
        QTimer.singleShot(9000, lambda: self._en_fondo(self._preparar_calendario_tb))
        QTimer.singleShot(6000, self.refrescar_agenda_outlook)
        self.t_agenda = QTimer(self, interval=10 * 60_000, timeout=self.refrescar_agendas_externas)
        self.t_agenda.start()
        QTimer.singleShot(400, self.recalcular_animo)
        QTimer.singleShot(3000, self.revisar_recordatorios)

    def detener(self) -> None:
        self.historial.guardar(forzar=True)
        for t in (self.t_recordatorios, self.t_red, self.t_correo):
            t.stop()
        self.pool_correo.shutdown(wait=False, cancel_futures=True)
        try:
            from .mail.trabajador import cerrar
            cerrar()
        except Exception:
            pass
        self.pool_red.shutdown(wait=False, cancel_futures=True)

    def _en_fondo(self, fn, *a, pool=None):
        def envoltura():
            try:
                fn(*a)
            except Exception as e:      # nunca tumbar el hilo
                traceback.print_exc()
                self.error.emit(str(e))
        (pool or self.pool_red).submit(envoltura)

    def _publicar(self, rec: Recordatorio) -> None:
        """Sube a red/Google en segundo plano; la interfaz ya guardo en local."""
        if any(d in rec.destinos for d in ("red", "google", "outlook", "thunderbird")):
            self._en_fondo(self._publicar_ya, rec)

    def _publicar_ya(self, rec: Recordatorio) -> None:
        errores = self.agenda.publicar(rec)
        if errores:
            self._avisar_error_publicar(errores)
        self.datos_cambio.emit()

    def _avisar_error_publicar(self, errores: list[str]) -> None:
        """El mismo problema (p. ej. «Google: sin red») se avisa como mucho una vez cada 10 minutos:
        al sincronizar muchas copias no debe llenarse la pantalla de notificaciones. Se reintenta solo."""
        ahora = datetime.now()
        vistos = getattr(self, "_errores_avisados", {})
        self._errores_avisados = vistos
        nuevos = []
        for e in errores:
            clave = e.split(":")[0] + ":" + re.sub(r"[\d\W]+", " ", e)[:60]
            if ahora - vistos.get(clave, datetime.min) > timedelta(minutes=10):
                vistos[clave] = ahora
                nuevos.append(e)
        if nuevos:
            self.error.emit("; ".join(nuevos) + " · lo reintento solo")

    # ------------------------------------------------------------------ recordatorios
    # Todo lo de esta seccion corre en el hilo de la interfaz y SOLO toca el archivo
    # local; lo que va a red/Google se publica despues en segundo plano.
    def recordatorios(self) -> list[Recordatorio]:
        return priority.ordenar_recordatorios(
            [r for r in self.agenda.mis_recordatorios() if r.estado != "reasignado"])

    def crear(self, titulo: str, destinos, **kw) -> Recordatorio:
        rec = self.agenda.nuevo(titulo, destinos, publicar=False, **kw)
        self.historial.evento("creados")
        self._publicar(rec)
        self._cambio()
        return rec

    def guardar(self, rec: Recordatorio) -> None:
        rec.tocar("editado", self.cfg.usuario)
        self.agenda.guardar_local(rec)
        self._publicar(rec)
        self._cambio()

    def completar(self, rec: Recordatorio, hecho: bool = True) -> None:
        era_pendiente = rec.pendiente
        if hecho and rec.cron_inicio:                     # el cronometro se detiene al terminar
            self._parar_cron(rec)
        if hecho and rec.bloqueado_por:
            rec.bloqueado_por = ""
        if hecho:
            rec.en_curso = False
            rec.en_curso_desde = None
        self.agenda.completar(rec, hecho, publicar=False)     # primero en local: la sincronizacion
        self._publicar(rec)                                  # que dispara el logro ya ve el cambio
        if era_pendiente == hecho:            # solo cuenta el cambio real de estado
            self._logro(+1 if hecho else -1, "completados")
        if hecho and era_pendiente and rec.repetir:
            self._repetir(rec)
        self._cambio()

    # ------------------------------------------------------------------ preguntas del correo
    def preguntas_hechas(self, c: Correo) -> set:
        return set(self._estado_preguntas().get(c.id, []))

    def _estado_preguntas(self) -> dict:
        if not hasattr(self, "_preg_estado"):
            try:
                self._preg_estado = json.loads((dir_datos() / "preguntas.json").read_text(encoding="utf-8"))
            except Exception:
                self._preg_estado = {}
        return self._preg_estado

    def marcar_pregunta(self, c: Correo, i: int, hecha: bool) -> None:
        est = self._estado_preguntas()
        s = set(est.get(c.id, []))
        (s.add if hecha else s.discard)(i)
        est[c.id] = sorted(s)
        if not est[c.id]:
            est.pop(c.id)
        try:
            (dir_datos() / "preguntas.json").write_text(json.dumps(dict(list(est.items())[-3000:])), encoding="utf-8")
        except OSError:
            pass

    def preguntas_pendientes(self, c: Correo) -> list[str]:
        hechas = self.preguntas_hechas(c)
        return [p for i, p in enumerate(c.preguntas or []) if i not in hechas]

    # ------------------------------------------------------------------ duplicados
    def similares(self, titulo: str) -> list[Recordatorio]:
        from .duplicados import similares
        return similares(titulo, self.agenda.pendientes())

    def tarea_de_correo(self, c: Correo) -> Optional[Recordatorio]:
        """La tarea (o seguimiento de delegacion) que ya salio de ese correo, si sigue pendiente."""
        return next((r for r in self.agenda.pendientes() if r.correo_id and r.correo_id == c.id), None)

    # ------------------------------------------------------------------ tiempos de respuesta
    def tiempos_respuesta(self, por: str = "remitente", dias: int = 60) -> list[dict]:
        from .respuesta import estadisticas
        return estadisticas(self.registro.datos, dias, por)

    def _avisar_espera_clave(self, ahora: datetime) -> bool:
        """Un remitente clave espera mas de lo que sueles tardar con el (1,5 veces, minimo 2 h)."""
        from .respuesta import habitual, texto_horas
        avisados = self.__dict__.setdefault("_espera_avisados", set())
        for c in self.correos_pendientes():
            if not c.clave or c.id in avisados:
                continue
            hab = habitual(self.registro.datos, c.remitente)
            if hab is None or c.horas_espera < max(2.0, 1.5 * hab):
                continue
            avisados.add(c.id)
            self.espera_clave.emit((c, texto_horas(hab), texto_horas(c.horas_espera)))
            return True
        return False

    # ------------------------------------------------------------------ escalamiento
    def _estado_escalamiento(self) -> dict:
        if not hasattr(self, "_escal"):
            try:
                self._escal = json.loads((dir_datos() / "escalamiento.json").read_text(encoding="utf-8"))
            except Exception:
                self._escal = {}
        return self._escal

    def _guardar_escalamiento(self) -> None:
        limite = (date.today() - timedelta(days=60)).isoformat()
        self._escal = {k: v for k, v in self._escal.items() if v.get("persona", "9") >= limite}
        try:
            (dir_datos() / "escalamiento.json").write_text(json.dumps(self._escal), encoding="utf-8")
        except OSError:
            pass

    def asignadas_por_mi(self) -> list[Recordatorio]:
        """Tareas que cree en la agenda de otra persona (asignadas o delegadas) y que siguen abiertas."""
        vistos, out = set(), []
        fuentes = list((self.agendas_equipo or {}).values()) + list(getattr(self, "_agendas_delegados", {}).values())
        for recs in fuentes:
            for r in recs:
                if r.id in vistos:
                    continue
                vistos.add(r.id)
                if (r.creado_por == self.cfg.usuario and r.asignado_a and r.asignado_a != self.cfg.usuario
                        and r.pendiente and r.estado != "reasignado"):
                    out.append(r)
        return out

    def _revisar_escalamiento(self, ahora: datetime | None = None) -> list:
        """(hilo de red) Vencida → aviso a la persona; un dia habil despues sigue abierta → al supervisor."""
        from .feriados import es_habil, habiles_entre
        ahora = ahora or datetime.now()
        if not self.cfg.escalar_activo or not es_habil(ahora) or not self.cfg.carpeta_red:
            return []
        try:
            h, m = (int(x) for x in self.cfg.jornada_inicio.split(":")[:2])
        except ValueError:
            h, m = 8, 30
        if (ahora.hour, ahora.minute) < (h, m):
            return []
        est = self._estado_escalamiento()
        hoy = ahora.date().isoformat()
        escalar, cambio = [], False
        supervisores = [u["usuario"] for u in (self.usuarios_red or getattr(self, "directorio", []))
                        if u.get("perfil") == "supervisor" and u.get("usuario") != self.cfg.usuario]
        for r in self.asignadas_por_mi():
            if not r.vencido:
                continue
            st = est.setdefault(r.id, {})
            quien = r.asignado_a_nombre or r.asignado_a
            if not st.get("persona"):
                st["persona"] = hoy
                cambio = True
                self.enviar_aviso(f"⏰ Venció «{r.titulo[:80]}» (te la asignó {self.cfg.nombre_visible}). "
                                  "¿Puedes cerrarla o contarle cómo va?", [r.asignado_a], urgente=False, dias=2)
            elif not st.get("supervisor") and habiles_entre(date.fromisoformat(st["persona"]), ahora.date()) >= 1:
                st["supervisor"] = hoy
                cambio = True
                escalar.append(r)
                if self.cfg.perfil != "supervisor" and supervisores:
                    self.enviar_aviso(f"⚠ Escalamiento: «{r.titulo[:80]}», asignada a {quien} por "
                                      f"{self.cfg.nombre_visible}, venció y sigue abierta.", supervisores, dias=2)
        if cambio:
            self._guardar_escalamiento()
        if escalar:
            self.escalados.emit(escalar)
        return escalar

    # ------------------------------------------------------------------ pulso del equipo
    def poner_pulso(self, valor: str) -> None:
        self.cfg.pulso_fecha, self.cfg.pulso_valor = date.today().isoformat(), valor
        self.cfg.guardar()
        if valor == "ayuda" and self.cfg.carpeta_red:
            sup = [u["usuario"] for u in (self.usuarios_red or getattr(self, "directorio", []))
                   if u.get("perfil") == "supervisor" and u.get("usuario") != self.cfg.usuario]
            if sup:
                pend = len(self.agenda.pendientes())
                self.enviar_aviso(f"🙋 {self.cfg.nombre_visible} pidió ayuda hoy: está con mucha carga "
                                  f"({pend} pendientes).", sup, urgente=True, dias=1)
        self.sincronizar()

    # ------------------------------------------------------------------ reconocimientos
    def reconocer(self, usuario: str, nombre: str, texto: str = "", tarea: str = "") -> dict:
        from . import reconocimientos as RC
        r = RC.nuevo(self.cfg.usuario, self.cfg.nombre_visible, usuario, nombre, texto, tarea)

        def t():
            if not self.agenda.red.disponible:
                raise OSError("Carpeta de red no disponible: el reconocimiento no se envió")
            RC.publicar(self.agenda.red.raiz, r)
            self.reconocimientos_semana = dict(getattr(self, "reconocimientos_semana", {}))
            self.reconocimientos_semana[usuario] = self.reconocimientos_semana.get(usuario, 0) + 1
            self.equipo_cambio.emit()
        self._en_fondo(t)
        return r

    def _revisar_reconocimientos(self) -> None:
        from . import reconocimientos as RC
        items = RC.leer(self.agenda.red.raiz, 14)
        vistos = set(self.cfg.reconocimientos_vistos or [])
        nuevos = [r for r in items if r.get("para") == self.cfg.usuario and r["id"] not in vistos]
        self.reconocimientos_semana = RC.de_la_semana(items)
        if nuevos:
            self.cfg.reconocimientos_vistos = (list(vistos) + [r["id"] for r in nuevos])[-300:]
            self.cfg.guardar()
            self.reconocido.emit(nuevos)

    # ------------------------------------------------------------------ casos con plazo
    def tipos_caso(self) -> list[dict]:
        from .casos import TIPOS_DEFECTO
        red = getattr(self, "_tipos_caso_red", None)
        return red or self.cfg.tipos_caso or [dict(t) for t in TIPOS_DEFECTO]

    def guardar_tipos_caso(self, tipos: list[dict], para_equipo: bool = False) -> None:
        self.cfg.tipos_caso = tipos
        self.cfg.guardar()
        if para_equipo and self.cfg.carpeta_red:
            def t():
                from .storage import _escribir_json
                _escribir_json(self.agenda.red.raiz / "tipos_caso.json", tipos)
                self._tipos_caso_red = tipos
            self._en_fondo(t)

    def _es_lider_valido(self, u: dict, perfil: str) -> bool:
        from . import autorizados as AU
        return u.get("perfil") == perfil and AU.autorizado(getattr(self, "_autorizados", None), u.get("usuario", ""), perfil)

    def lideres(self) -> list[dict]:
        lista = self.usuarios_red or getattr(self, "directorio", [])
        return [u for u in lista if self._es_lider_valido(u, "supervisor") and u.get("usuario") != self.cfg.usuario]

    def ejecutivos(self) -> list[str]:
        lista = self.usuarios_red or getattr(self, "directorio", [])
        return [u["usuario"] for u in lista if self._es_lider_valido(u, "ejecutivo") and u.get("usuario") != self.cfg.usuario]

    def soy_lider(self) -> bool:
        """Supervisor o ejecutivo autorizado (los unicos que ven todos los casos y exportan la bitacora)."""
        from . import autorizados as AU
        return self.cfg.perfil in ("supervisor", "ejecutivo") and \
            AU.autorizado(getattr(self, "_autorizados", None), self.cfg.usuario, self.cfg.perfil)

    def crear_caso(self, tipo: dict, titulo: str, texto: str, numero: str = "", cliente: str = "",
                   lider: dict | None = None, correo: Optional[Correo] = None,
                   promesa: Optional[datetime] = None) -> Recordatorio:
        """Registra el caso. Con `lider`, va a la agenda del supervisor y a mi me queda el seguimiento."""
        from .casos import vencimiento
        ahora = datetime.now().replace(microsecond=0)
        vence = vencimiento(tipo, ahora, self.cfg.jornada_fin, self.cfg.jornada_inicio)
        caso = {"tipo": tipo["nombre"], "numero": numero.strip(), "cliente": cliente.strip(),
                "creado": ahora.isoformat(), "vence": vence.isoformat(timespec="minutes"),
                "creado_por": self.cfg.usuario, "creado_por_nombre": self.cfg.nombre_visible,
                "lider": (lider or {}).get("usuario", self.cfg.usuario),
                "lider_nombre": (lider or {}).get("nombre", self.cfg.nombre_visible),
                "tomado": None, "cerrado": None, "informado": False, "nota_cierre": "", "escalado_ejecutivo": None,
                "promesa": promesa.isoformat(timespec="minutes") if promesa else None,
                "habiles": bool(tipo.get("habiles")), "coberturas": []}
        from .casos import rellamadas
        previos = rellamadas(caso, self.casos(incluir_cerrados=True) + list(getattr(self, "casos_equipo", [])))
        if previos:
            caso["rellamada_de"] = sorted({p.id for p in previos})[:5]
        try:
            nominal = float(tipo.get("plazo"))
        except (TypeError, ValueError):
            nominal = 24.0
        prio = "critica" if nominal <= 2 or (vence - ahora) <= timedelta(hours=2) or previos else "alta"
        etiqueta = ("🔁 " if previos else "") + f"[{tipo['nombre']}] {titulo.strip()}"
        detalle = texto.strip()
        kw = {"correo_id": correo.id} if correo else {}
        if lider and lider.get("usuario") != self.cfg.usuario:
            suyo = self.asignar_nuevo(lider["usuario"], lider.get("nombre", lider["usuario"]), etiqueta,
                                      detalle=detalle, prioridad=prio, caso=dict(caso), compromiso=caso["vence"], **kw)
            mio = self.crear(etiqueta, ["local"] + (["red"] if self.cfg.carpeta_red else []), prioridad=prio,
                             detalle=detalle, caso=dict(caso, seguimiento=True), compromiso=caso["vence"],
                             bloqueado_por=lider.get("nombre", lider["usuario"]),
                             bloqueado_desde=ahora.isoformat(),
                             delegado={"usuario": lider["usuario"], "nombre": lider.get("nombre", ""), "rec_id": suyo.id},
                             **kw)
            self.cfg.caso_lider = lider["usuario"]
            self.cfg.guardar()
        else:
            mio = self.crear(etiqueta, ["local"] + (["red"] if self.cfg.carpeta_red else []), prioridad=prio,
                             detalle=detalle, caso=dict(caso, tomado=ahora.isoformat()), compromiso=caso["vence"],
                             en_curso=True, en_curso_desde=ahora.isoformat(timespec="minutes"), **kw)
        if correo:
            self.atender_correo(correo, True)
        if previos:                                       # rellamada: avisar al lider y al ejecutivo
            para = [u for u in {caso["lider"]} | set(self.ejecutivos()) if u and u != self.cfg.usuario]
            if para and self.cfg.carpeta_red:
                self.enviar_aviso(f"🔁 Rellamada: {caso['cliente'] or 'el cliente'}"
                                  + (f" (N° {caso['numero']})" if caso["numero"] else "")
                                  + f" vuelve con «{titulo.strip()[:70]}». Ya tuvo {len(previos)} caso(s) en los "
                                    "últimos 3 días.", para, urgente=True, dias=2,
                                  extra={"tipo": "caso_reincidente", "titulo": etiqueta, "caso_tipo": tipo["nombre"],
                                         "lider": caso["lider_nombre"], "motivo": "rellamada"})
        return mio

    def casos(self, incluir_cerrados: bool = False) -> list[Recordatorio]:
        return [r for r in self.agenda.mis_recordatorios() if r.caso and r.estado != "reasignado"
                and (incluir_cerrados or r.pendiente)]

    def tomar_caso(self, rec: Recordatorio) -> None:
        if rec.caso.get("tomado"):
            return
        ahora = datetime.now().isoformat(timespec="seconds")
        rec.caso = dict(rec.caso, tomado=ahora)
        rec.en_curso, rec.en_curso_desde = True, ahora[:16]
        rec.bitacora = list(rec.bitacora or []) + [{"fecha": ahora, "por": self.cfg.usuario,
                                                    "por_nombre": self.cfg.nombre_visible, "texto": "Tomó el caso"}]
        self.guardar(rec)
        quien = rec.caso.get("creado_por")
        if quien and quien != self.cfg.usuario and self.cfg.carpeta_red:
            from .casos import estado, texto_restante
            self.enviar_aviso(f"✋ {self.cfg.nombre_visible} tomó tu caso «{rec.titulo[:80]}» "
                              f"({texto_restante(estado(rec.caso)[1])}).", [quien], dias=1)

    def cerrar_caso(self, rec: Recordatorio, informado: bool, nota: str = "", resultado: str = "",
                    motivo: str = "", respuesta: str = "") -> None:
        ahora = datetime.now().isoformat(timespec="seconds")
        from .casos import estado
        e, _ = estado(rec.caso)
        rec.caso = dict(rec.caso, cerrado=ahora, informado=bool(informado), nota_cierre=nota.strip()[:1000],
                        a_tiempo=e != "vencido", resultado=resultado.strip(), motivo=motivo.strip(),
                        respuesta_cliente=respuesta.strip()[:3000],
                        cerrado_por=self.cfg.usuario, cerrado_por_nombre=self.cfg.nombre_visible)
        rec.bitacora = list(rec.bitacora or []) + [{"fecha": ahora, "por": self.cfg.usuario,
                                                    "por_nombre": self.cfg.nombre_visible,
                                                    "texto": "Cerró el caso" + (f" como «{resultado.strip()}»" if resultado.strip() else "")
                                                    + (f" (motivo: {motivo.strip()})" if motivo.strip() else "")
                                                    + (" · se informó al cliente" if informado else "")
                                                    + (f": {nota.strip()}" if nota.strip() else "")}]
        self.completar(rec, True)
        quien = rec.caso.get("creado_por")
        if quien and quien != self.cfg.usuario and self.cfg.carpeta_red:
            self.enviar_aviso(f"✔ {self.cfg.nombre_visible} cerró tu caso «{rec.titulo[:80]}»"
                              + (f" como {resultado.strip().upper()}" if resultado.strip() else "")
                              + (f" (motivo: {motivo.strip()})" if motivo.strip() else "")
                              + (f": {nota.strip()[:140]}" if nota.strip() else "") + ".", [quien], dias=2)

    def _revisar_casos(self, ahora: datetime) -> None:
        """Casos que me tocan atender: pop-up al llegar, cerca del vencimiento y al vencer."""
        from .casos import estado
        ultimos = self.__dict__.setdefault("_alertas_caso", {})
        for r in self.casos():
            c = r.caso
            if c.get("seguimiento") or c.get("cerrado"):
                continue
            e, _ = estado(c, ahora)
            previo = ultimos.get(r.id)
            if e == "vencido":
                if not previo or previo[0] != "vencido" or ahora - previo[1] >= timedelta(minutes=20):
                    ultimos[r.id] = ("vencido", ahora)
                    self._anotar_alerta(r, "vencido", ahora)
                    self.caso_alerta.emit(r, "vencido")
                if not c.get("escalado_ejecutivo"):
                    self._escalar_caso(r)
            elif e == "rojo":
                if not previo or previo[0] != "rojo" or ahora - previo[1] >= timedelta(minutes=10):
                    ultimos[r.id] = ("rojo", ahora)
                    self._anotar_alerta(r, "por_vencer", ahora)
                    self.caso_alerta.emit(r, "por_vencer")
            elif not c.get("tomado") and r.creado_por != self.cfg.usuario and not previo:
                ultimos[r.id] = ("nuevo", ahora)
                self.caso_alerta.emit(r, "nuevo")

    def poner_promesa(self, rec: Recordatorio, cuando: Optional[datetime]) -> None:
        """Lo que se le prometio al cliente («le llamamos el jueves 10:00»): se avisa antes y si no se cumple."""
        iso = cuando.isoformat(timespec="minutes") if cuando else None
        rec.caso = dict(rec.caso, promesa=iso, promesa_avisada=None, promesa_incumplida=None, promesa_cumplida=None)
        rec.bitacora = list(rec.bitacora or []) + [{"fecha": datetime.now().isoformat(timespec="seconds"),
                                                    "por": self.cfg.usuario, "por_nombre": self.cfg.nombre_visible,
                                                    "texto": f"Promesa al cliente: {cuando:%d/%m %H:%M}" if cuando
                                                    else "Quitó la promesa al cliente"}]
        self.guardar(rec)
        if rec.caso.get("seguimiento") and rec.delegado.get("rec_id"):       # tambien en el caso del lider
            def t():
                def cambiar(items):
                    for x in items:
                        if x.id == rec.delegado["rec_id"]:
                            x.caso = dict(x.caso, promesa=iso, promesa_avisada=None, promesa_incumplida=None)
                            x.tocar("promesa al cliente", self.cfg.usuario)
                    return items
                self.agenda.red.modificar_agenda(rec.delegado["usuario"], cambiar)
            if self.cfg.carpeta_red:
                self._en_fondo(t)

    def cumplir_promesa(self, rec: Recordatorio) -> None:
        rec.caso = dict(rec.caso, promesa_cumplida=datetime.now().isoformat(timespec="minutes"))
        self.guardar(rec)

    def turnos(self) -> list[dict]:
        return list(getattr(self, "_turnos_red", None) or [])

    def guardar_turnos(self, turnos: list[dict]) -> None:
        from .storage import _escribir_json
        _escribir_json(self.agenda.red.raiz / "turnos_casos.json", turnos)
        self._turnos_red = turnos

    def lider_sugerido(self, ahora: datetime | None = None) -> tuple[Optional[dict], str]:
        """(lider, motivo): mi lider habitual si esta disponible; si no, el de turno; si no, otro disponible."""
        from .casos import de_turno, disponible
        ahora = ahora or datetime.now()
        lideres = self.lideres()
        if not lideres:
            return None, ""
        por_u = {u["usuario"]: u for u in lideres}
        habitual = por_u.get(self.cfg.caso_lider) or lideres[0]
        if disponible(habitual, ahora):
            return habitual, ""
        turno = de_turno(self.turnos(), ahora)
        if turno and turno["usuario"] in por_u and turno["usuario"] != habitual["usuario"]:
            return por_u[turno["usuario"]], f"{habitual.get('nombre', '')} no está disponible: va al líder de turno"
        otro = next((u for u in lideres if u is not habitual and disponible(u, ahora)), None)
        if otro:
            return otro, f"{habitual.get('nombre', '')} no está disponible: va a {otro.get('nombre', '')}"
        return habitual, ""

    def _cubrir_caso(self, mio: Recordatorio, suyo: Recordatorio, motivo: str) -> bool:
        """(hilo de red) Pasa el caso a otro lider disponible y deja todo en la bitacora."""
        from .casos import de_turno, disponible
        ahora = datetime.now()
        ya = set(mio.caso.get("coberturas_de") or []) | {suyo.asignado_a}
        lideres = [u for u in self.lideres() if u["usuario"] not in ya]
        turno = de_turno(self.turnos(), ahora)
        candidatos = sorted(lideres, key=lambda u: (not (turno and u["usuario"] == turno.get("usuario")),
                                                    not disponible(u, ahora)))
        nuevo = next((u for u in candidatos if disponible(u, ahora)), None)
        if not nuevo:
            return False
        nombre = nuevo.get("nombre") or nuevo["usuario"]
        nota = {"fecha": ahora.isoformat(timespec="seconds"), "por": self.cfg.usuario, "por_nombre": "Enaap",
                "texto": f"Cobertura: pasó de {suyo.asignado_a_nombre or suyo.asignado_a} a {nombre} ({motivo})"}
        suyo.bitacora = list(suyo.bitacora or []) + [nota]
        reg = {"fecha": nota["fecha"], "de": suyo.asignado_a_nombre or suyo.asignado_a, "a": nombre,
               "por": "Enaap (cobertura)", "motivo": motivo}
        suyo.caso = dict(suyo.caso, lider=nuevo["usuario"], lider_nombre=nombre,
                         coberturas=list(suyo.caso.get("coberturas") or []) + [nota["texto"]],
                         reasignaciones=list(suyo.caso.get("reasignaciones") or []) + [reg])
        movido = self.agenda.red.reasignar(suyo, nuevo["usuario"], nombre, self.cfg.usuario)
        mio.delegado = {"usuario": nuevo["usuario"], "nombre": nombre, "rec_id": movido.id}
        mio.bloqueado_por = nombre
        mio.caso = dict(mio.caso, lider=nuevo["usuario"], lider_nombre=nombre,
                        coberturas_de=sorted(ya), coberturas=suyo.caso["coberturas"],
                        reasignaciones=suyo.caso["reasignaciones"])
        mio.bitacora = list(mio.bitacora or []) + [nota]
        self.agenda.guardar_local(mio)
        self.enviar_aviso(f"📋 Te pasé por cobertura el caso «{suyo.titulo[:70]}» ({motivo}). Tómalo desde Hoy.",
                          [nuevo["usuario"]], urgente=True, dias=1)
        self.enviar_aviso(f"↪ El caso «{suyo.titulo[:70]}» pasó a {nombre} por cobertura ({motivo}).",
                          [suyo.asignado_a], dias=1)
        return True

    def _avisar_sin_lider(self, mio: Recordatorio, suyo: Recordatorio, motivo: str) -> None:
        """(hilo de red) Ningun otro lider disponible: se avisa al ejecutivo para que lo reasigne."""
        ahora = datetime.now().isoformat(timespec="seconds")
        ejecutivos = self.ejecutivos()
        texto = (f"Sin líder disponible ({motivo}): se avisó al ejecutivo para reasignar" if ejecutivos else
                 f"Sin líder disponible ({motivo}) y no hay ejecutivo registrado")
        evento = {"fecha": ahora, "por": self.cfg.usuario, "por_nombre": "Enaap", "texto": texto}

        def marcar(items):
            for x in items:
                if x.id == suyo.id:
                    x.caso = dict(x.caso, sin_lider_avisado=ahora)
                    x.bitacora = list(x.bitacora or []) + [evento]
                    x.tocar("sin líder disponible", self.cfg.usuario)
            return items
        try:
            self.agenda.red.modificar_agenda(suyo.asignado_a, marcar)
        except (OSError, TimeoutError):
            pass
        mio.caso = dict(mio.caso, sin_lider_avisado=ahora)
        mio.bitacora = list(mio.bitacora or []) + [evento]
        self.agenda.guardar_local(mio)
        if ejecutivos:
            from .casos import estado, texto_restante
            self.enviar_aviso(f"⚠ Caso sin líder disponible: «{suyo.titulo[:80]}» ({motivo}; "
                              f"{texto_restante(estado(suyo.caso)[1])}). Reasígnalo a un líder.", ejecutivos,
                              urgente=True, dias=2,
                              extra={"tipo": "caso_sin_lider", "caso_id": suyo.id, "duenio": suyo.asignado_a,
                                     "titulo": suyo.titulo, "caso_tipo": suyo.caso.get("tipo", ""),
                                     "lider": suyo.asignado_a_nombre or suyo.asignado_a, "motivo": motivo})

    def reasignar_caso(self, caso_id: str, duenio: str, nuevo: dict, motivo: str = "") -> None:
        """Ejecutivo o lider: pasa un caso (que esta en la agenda de `duenio`) a otro lider. Queda en el reporte."""
        nombre = nuevo.get("nombre") or nuevo["usuario"]

        def tarea():
            if not self.agenda.red.disponible:
                raise OSError("Carpeta de red no disponible")
            rec = next((x for x in self.agenda.red.agenda(duenio) if x.id == caso_id and x.pendiente), None)
            if rec is None:
                raise OSError("Ese caso ya no está pendiente (quizás ya lo tomaron o cerraron)")
            ahora = datetime.now().isoformat(timespec="seconds")
            reg = {"fecha": ahora, "de": rec.asignado_a_nombre or rec.asignado_a, "a": nombre,
                   "por": self.cfg.nombre_visible, "motivo": motivo or "reasignado por el líder/ejecutivo"}
            rec.caso = dict(rec.caso, lider=nuevo["usuario"], lider_nombre=nombre, tomado=None,
                            reasignaciones=list(rec.caso.get("reasignaciones") or []) + [reg])
            rec.bitacora = list(rec.bitacora or []) + [{"fecha": ahora, "por": self.cfg.usuario,
                                                        "por_nombre": self.cfg.nombre_visible,
                                                        "texto": f"Reasignó el caso de {reg['de']} a {nombre}"
                                                        + (f" ({motivo})" if motivo else "")}]
            self.agenda.red.reasignar(rec, nuevo["usuario"], nombre, self.cfg.usuario)
            para = [u for u in {nuevo["usuario"], rec.caso.get("creado_por"), duenio} if u and u != self.cfg.usuario]
            if para:
                self.enviar_aviso(f"↪ {self.cfg.nombre_visible} reasignó el caso «{rec.titulo[:70]}» a {nombre}.",
                                  para, urgente=nuevo["usuario"] in para, dias=1)
            self._refrescar_equipo()
        self._en_fondo(tarea)

    def _seguir_caso_reasignado(self, r: Recordatorio, agendas: dict) -> Optional[Recordatorio]:
        """(hilo de red) El caso que derive se movio a otro lider: lo encuentro y actualizo mi seguimiento."""
        for u in [x["usuario"] for x in self.lideres() + [{"usuario": e} for e in self.ejecutivos()]]:
            if u == r.delegado.get("usuario"):
                continue
            if u not in agendas:
                try:
                    agendas[u] = {x.id: x for x in self.agenda.red.agenda(u)}
                except OSError:
                    agendas[u] = {}
            x = agendas[u].get(r.delegado["rec_id"])
            if x is not None and x.estado != "reasignado":
                nombre = x.asignado_a_nombre or u
                r.delegado = dict(r.delegado, usuario=u, nombre=nombre)
                r.bloqueado_por = nombre
                r.caso = dict(r.caso, lider=u, lider_nombre=nombre, reasignaciones=x.caso.get("reasignaciones", []),
                              tomado=x.caso.get("tomado"))
                self.agenda.guardar_local(r)
                return x
        return None

    def metricas_casos(self, recs: list | None = None) -> dict:
        from .casos import metricas
        return metricas(recs if recs is not None else list(getattr(self, "casos_equipo", [])) + self.casos(True))

    def resumen_casos(self, desde: datetime | None = None) -> dict:
        from .casos import resumen
        por = dict(self.agendas_equipo or {})
        por[self.cfg.usuario] = self.agenda.mis_recordatorios()
        return resumen(por, desde=desde)

    def _anotar_alerta(self, rec: Recordatorio, nivel: str, ahora: datetime) -> None:
        """Guarda la alerta en el caso; si lleva 2+ dias habiles seguidos con alertas, avisa (una vez al dia)
        al lider y al ejecutivo: el caso es reincidente."""
        from .casos import dias_seguidos, registrar_alerta
        rec.caso = registrar_alerta(rec.caso, nivel, ahora)
        seguidos = dias_seguidos(rec.caso, ahora.date())
        hoy = ahora.date().isoformat()
        aviso = seguidos >= 2 and rec.caso.get("reincidente_avisado") != hoy
        if aviso:
            rec.caso = dict(rec.caso, reincidente_avisado=hoy, dias_seguidos=seguidos)
        rec.tocar("", self.cfg.usuario)
        self.agenda.guardar_local(rec)
        self._publicar(rec)
        if aviso:
            self.caso_alerta.emit(rec, "reincidente")
            para = [u for u in set(self.ejecutivos()) | {rec.caso.get("lider", "")} if u and u != self.cfg.usuario]
            if para and self.cfg.carpeta_red:
                c = rec.caso
                self.enviar_aviso(f"🔁 Caso reincidente: «{rec.titulo[:80]}» lleva {seguidos} días seguidos con "
                                  f"alertas de plazo · líder: {c.get('lider_nombre', '')}", para, urgente=True, dias=2,
                                  extra={"tipo": "caso_reincidente", "titulo": rec.titulo, "caso_tipo": c.get("tipo", ""),
                                         "lider": c.get("lider_nombre", ""), "motivo": f"{seguidos} días seguidos"})

    def posponer_alerta_caso(self, rec: Recordatorio, minutos: int = 10) -> None:
        d = self.__dict__.setdefault("_alertas_caso", {})
        nivel = d.get(rec.id, ("rojo",))[0]
        d[rec.id] = (nivel, datetime.now() + timedelta(minutes=max(0, minutos - 10)))

    def _revisar_promesas(self, ahora: datetime) -> None:
        """Promesa al cliente: aviso 30 min antes y a la hora (a quien tiene el caso y al agente que la hizo);
        si pasan 15 min sin cumplirla, alerta al lider (y la marca como incumplida)."""
        from .casos import estado_promesa
        for r in self.casos():
            c = r.caso
            e = estado_promesa(c, ahora)
            if not e or e == "cumplida":
                continue
            marca = {"pronto": "promesa_avisada", "ahora": "promesa_hora", "incumplida": "promesa_incumplida"}[e]
            if c.get(marca):
                continue
            r.caso = dict(c, **{marca: ahora.isoformat(timespec="minutes")})
            self.agenda.guardar_local(r)
            if e == "incumplida":
                r.bitacora = list(r.bitacora or []) + [{"fecha": ahora.isoformat(timespec="seconds"), "por": "",
                                                        "por_nombre": "Enaap", "texto": "Promesa al cliente incumplida"}]
                self.agenda.guardar_local(r)
                self._publicar(r)
                lider = c.get("lider")
                para = [u for u in {lider, c.get("creado_por")} if u and u != self.cfg.usuario]
                if para and self.cfg.carpeta_red and not c.get("seguimiento"):
                    self.enviar_aviso(f"📞 Promesa incumplida: a {c.get('cliente') or 'el cliente'} se le prometió "
                                      f"respuesta a las {c['promesa'][11:16]} por «{r.titulo[:70]}».", para,
                                      urgente=True, dias=1)
            self.caso_alerta.emit(r, {"pronto": "promesa", "ahora": "promesa", "incumplida": "promesa_incumplida"}[e])

    def _escalar_caso(self, rec: Recordatorio) -> None:
        """Vencido: alerta al ejecutivo una sola vez (la marca queda en el caso, en la agenda del lider)."""
        ejecutivos = self.ejecutivos()
        rec.caso = dict(rec.caso, escalado_ejecutivo=datetime.now().isoformat(timespec="seconds"))
        self.agenda.guardar_local(rec)
        self._publicar(rec)
        if ejecutivos:
            self._aviso_vencido(rec, ejecutivos)

    def _aviso_vencido(self, rec: Recordatorio, ejecutivos: list[str]) -> None:
        from .casos import texto_restante, estado
        c = rec.caso
        _, resta = estado(c)
        self.enviar_aviso(f"⛔ Caso vencido [{c.get('tipo')}] «{rec.titulo[:80]}»"
                          + (f" · N° {c['numero']}" if c.get("numero") else "")
                          + f" · líder: {c.get('lider_nombre', '')} · {texto_restante(resta)}"
                          + ("" if c.get("tomado") else " · nunca lo tomaron"),
                          ejecutivos, urgente=True, dias=2,
                          extra={"tipo": "caso_vencido", "caso_id": rec.id, "lider": c.get("lider_nombre", ""),
                                 "caso_tipo": c.get("tipo", ""), "titulo": rec.titulo,
                                 "agente": c.get("creado_por_nombre", "")})

    def _revisar_casos_derivados(self, agendas: dict) -> None:
        """(hilo de red) Mis casos derivados: copio si ya lo tomaron y, si vencio y el lider no lo escalo
        (p. ej. su PC esta apagada), alerto yo al ejecutivo."""
        from .casos import estado
        ejecutivos = self.ejecutivos()
        for r in [x for x in self.agenda.pendientes() if x.caso.get("seguimiento") and x.delegado.get("rec_id")]:
            suyo = agendas.get(r.delegado.get("usuario"), {}).get(r.delegado["rec_id"])
            if suyo is not None and suyo.estado == "reasignado":
                suyo = self._seguir_caso_reasignado(r, agendas)
            if suyo is None:
                continue
            cambio = False
            if suyo.caso.get("tomado") and not r.caso.get("tomado"):
                r.caso = dict(r.caso, tomado=suyo.caso["tomado"])
                cambio = True
            if suyo.caso.get("promesa") != r.caso.get("promesa") and suyo.caso.get("promesa"):
                r.caso = dict(r.caso, promesa=suyo.caso["promesa"])
                cambio = True
            if not suyo.caso.get("tomado") and suyo.pendiente and self.cfg.caso_cobertura_min > 0 \
                    and len(r.caso.get("coberturas_de") or []) < 2:
                from .casos import disponible, minutos_para_tomar
                lider_u = next((u for u in (self.usuarios_red or getattr(self, "directorio", []))
                                if u.get("usuario") == suyo.asignado_a), None)
                try:
                    espera = (datetime.now() - datetime.fromisoformat(suyo.caso.get("creado"))).total_seconds() / 60
                except (TypeError, ValueError):
                    espera = 0
                motivo = ""
                if espera >= minutos_para_tomar(suyo.caso, self.cfg.caso_cobertura_min):
                    motivo = f"no lo tomó en {int(espera)} min"
                elif lider_u is not None and not disponible(lider_u, datetime.now()):
                    motivo = "ausente o desconectado"
                if motivo and self._cubrir_caso(r, suyo, motivo):
                    continue
                if motivo and not r.caso.get("sin_lider_avisado"):
                    self._avisar_sin_lider(r, suyo, motivo)
                    cambio = True
            e, _ = estado(suyo.caso)
            if e == "vencido" and not suyo.caso.get("escalado_ejecutivo") and not r.caso.get("escalado_ejecutivo"):
                marcado = []

                def marcar(items):
                    for x in items:
                        if x.id == suyo.id and not x.caso.get("escalado_ejecutivo"):
                            x.caso = dict(x.caso, escalado_ejecutivo=datetime.now().isoformat(timespec="seconds"))
                            x.tocar("caso escalado al ejecutivo", self.cfg.usuario)
                            marcado.append(x)
                    return items
                try:
                    self.agenda.red.modificar_agenda(suyo.asignado_a, marcar)
                except (OSError, TimeoutError):
                    marcado = []
                if marcado and ejecutivos:
                    self._aviso_vencido(marcado[0], ejecutivos)
                r.caso = dict(r.caso, escalado_ejecutivo=datetime.now().isoformat(timespec="seconds"))
                cambio = True
            if cambio:
                self.agenda.guardar_local(r)

    # ------------------------------------------------------------------ aprobaciones (visto bueno)
    def supervisores(self) -> list[dict]:
        lista = self.usuarios_red or getattr(self, "directorio", [])
        return [u for u in lista if u.get("usuario") != self.cfg.usuario
                and (self._es_lider_valido(u, "supervisor") or self._es_lider_valido(u, "ejecutivo"))]

    def pedir_aprobacion(self, rec: Recordatorio, usuario: str, nombre: str, nota: str = "") -> None:
        """La tarea queda bloqueada «esperando visto bueno» hasta que el supervisor la apruebe u observe."""
        rec.aprobacion = {"estado": "pendiente", "supervisor": usuario, "supervisor_nombre": nombre,
                          "solicitada": datetime.now().isoformat(timespec="seconds"), "nota": nota.strip()[:500]}
        if "red" not in rec.destinos:
            rec.destinos.append("red")
        self.bloquear(rec, f"visto bueno de {nombre}")
        rec.bitacora = list(rec.bitacora or []) + [{"fecha": datetime.now().isoformat(timespec="seconds"),
                                                    "por": self.cfg.usuario, "por_nombre": self.cfg.nombre_visible,
                                                    "texto": f"Pidió visto bueno a {nombre}" + (f": {nota.strip()}" if nota.strip() else "")}]
        self.guardar(rec)
        self.enviar_aviso(f"✅ {self.cfg.nombre_visible} te pide visto bueno: «{rec.titulo[:80]}»"
                          + (f" — {nota.strip()[:120]}" if nota.strip() else "") + ". Lo ves en Tablero → Por aprobar.",
                          [usuario], dias=3)

    def por_aprobar(self) -> list[Recordatorio]:
        return [r for recs in (self.agendas_equipo or {}).values() for r in recs
                if (r.aprobacion or {}).get("estado") == "pendiente" and r.aprobacion.get("supervisor") == self.cfg.usuario
                and r.pendiente]

    def resolver_aprobacion(self, rec: Recordatorio, aprobada: bool, comentario: str = "") -> None:
        texto = ("✅ Aprobada" if aprobada else "✏ Observada") + (f": {comentario.strip()}" if comentario.strip() else "")
        c = {"fecha": datetime.now().isoformat(timespec="seconds"), "por": self.cfg.usuario,
             "por_nombre": self.cfg.nombre_visible, "texto": texto, "motivo": comentario.strip()}
        rec.aprobacion = dict(rec.aprobacion, estado="aprobada" if aprobada else "observada")   # copia en memoria

        def tarea():
            if not self.agenda.red.disponible:
                raise OSError("Carpeta de red no disponible")
            self.agenda.red.resolver_aprobacion(rec.asignado_a, rec.id, aprobada, c, self.cfg.usuario,
                                                self.cfg.nombre_visible)
            self._refrescar_equipo()
        self._en_fondo(tarea)
        self.enviar_aviso(f"{texto[:2]} {self.cfg.nombre_visible} {'aprobó' if aprobada else 'observó'} "
                          f"«{rec.titulo[:80]}»" + (f": {comentario.strip()[:160]}" if comentario.strip() else ""),
                          [rec.asignado_a], dias=2)

    # ------------------------------------------------------------------ matriz urgente / importante
    def delegar_tarea(self, rec: Recordatorio, usuario: str, nombre: str, nota: str = "") -> Recordatorio:
        """Pasa una tarea mia a otra persona; me queda bloqueada como seguimiento hasta que la cierre."""
        detalle = (f"Delegada por {self.cfg.nombre_visible}." + (f"\n{nota.strip()}" if nota.strip() else "")
                   + (f"\n\n{rec.detalle}" if rec.detalle else ""))
        suyo = self.asignar_nuevo(usuario, nombre, rec.titulo, detalle=detalle, prioridad=rec.prioridad,
                                  compromiso=rec.compromiso, proyecto=rec.proyecto, fecha=rec.fecha)
        rec.delegado = {"usuario": usuario, "nombre": nombre, "rec_id": suyo.id}
        rec.cuadrante = ""
        self.bloquear(rec, nombre)
        return suyo

    def descartar(self, rec: Recordatorio, motivo: str = "") -> None:
        rec.bitacora = list(rec.bitacora or []) + [{"fecha": datetime.now().isoformat(timespec="seconds"),
                                                    "por": self.cfg.usuario, "por_nombre": self.cfg.nombre_visible,
                                                    "texto": "Descartada" + (f": {motivo}" if motivo else "")}]
        rec.tocar("descartada", self.cfg.usuario)
        self.completar(rec, True)

    def poner_cuadrante(self, rec: Recordatorio, cuadrante: str) -> None:
        rec.cuadrante = cuadrante
        if cuadrante == "hacer" and rec.prioridad in ("media", "baja"):
            rec.prioridad = "alta"
        self.guardar(rec)

    # ------------------------------------------------------------------ expedientes, objetivos y jornada
    def expedientes(self) -> dict:
        from .expedientes import agrupar
        actas = self.indice_actas().actas if hasattr(self, "indice_actas") else []
        return agrupar(self.correos, self.agenda.mis_recordatorios(), actas, self.registro.datos)

    def objetivos(self):
        from .objetivos import Objetivos
        if not hasattr(self, "_objetivos"):
            self._objetivos = Objetivos(dir_datos() / "objetivos.json")
        return self._objetivos

    def jornada(self):
        from .jornada import Jornada
        if not hasattr(self, "_jornada"):
            self._jornada = Jornada(dir_datos() / "jornada.json")
        return self._jornada

    # ------------------------------------------------------------------ kanban
    def columna_kanban(self, r: Recordatorio) -> str:
        if not r.pendiente:
            return "hecho"
        if r.bloqueado_por:
            return "bloqueada"
        if r.en_curso or r.cron_inicio:
            return "en_curso"
        return "por_hacer"

    def poner_en_curso(self, r: Recordatorio, si: bool = True, cronometro: bool = False) -> None:
        """«Ya la estoy atendiendo»: se ve en Hoy, en el Kanban y en la agenda del equipo."""
        if si and r.bloqueado_por:
            self.desbloquear(r)
        if si == bool(r.en_curso) and not (si and cronometro and not r.cron_inicio):
            return
        r.en_curso = si
        r.en_curso_desde = (r.en_curso_desde or datetime.now().isoformat(timespec="minutes")) if si else None
        if not si and r.cron_inicio:
            self._parar_cron(r)
        r.tocar("en curso" if si else "ya no está en curso", self.cfg.usuario)
        self.guardar(r)
        if si and cronometro:
            self.iniciar_cron(r)

    def en_curso(self) -> list[Recordatorio]:
        return [r for r in self.agenda.pendientes() if r.en_curso or r.cron_inicio]

    def mover_kanban(self, r: Recordatorio, columna: str, bloqueado_por: str = "") -> None:
        actual = self.columna_kanban(r)
        if columna == actual:
            return
        if columna == "hecho":
            r.en_curso = False
            self.completar(r, True)
            return
        if actual == "hecho":
            self.completar(r, False)
        if columna == "bloqueada":
            if r.cron_inicio:
                self._parar_cron(r)
            r.en_curso, r.en_curso_desde = False, None
            self.bloquear(r, bloqueado_por or "otra persona")
            return
        if r.bloqueado_por:
            self.desbloquear(r)
        if columna == "en_curso":
            self.poner_en_curso(r, True, cronometro=True)
        else:                                        # por hacer
            self.poner_en_curso(r, False)

    # ------------------------------------------------------------------ copia de seguridad
    def respaldar(self, forzar: bool = False):
        from . import respaldo
        if not forzar and (not self.cfg.respaldo_activo or not respaldo.hace_falta(self.cfg.respaldo_ultimo)):
            return None
        try:
            ruta = respaldo.crear(dir_datos(), copias=self.cfg.respaldo_copias)
        except OSError as e:
            self.error.emit(f"No pude crear la copia de seguridad: {e}")
            return None
        self.cfg.respaldo_ultimo = datetime.now().strftime("%Y-%m-%d")
        self.cfg.guardar()
        return ruta

    # ------------------------------------------------------------------ bloqueadas
    def bloquear(self, rec: Recordatorio, por: str) -> None:
        """La tarea espera a alguien o algo: no cuenta como atraso y se recuerda darle seguimiento."""
        por = (por or "").strip()
        if por:
            rec.en_curso, rec.en_curso_desde = False, None
        rec.bloqueado_por = por
        rec.bloqueado_desde = datetime.now().isoformat(timespec="seconds") if por else None
        rec.bloqueado_aviso = None
        self.guardar(rec)
        if por:
            rec.bitacora = list(rec.bitacora or []) + [{"fecha": rec.bloqueado_desde, "por": self.cfg.usuario,
                                                        "por_nombre": self.cfg.nombre_visible,
                                                        "texto": f"Bloqueada: esperando a {por}"}]
            self.agenda.guardar_local(rec)

    def desbloquear(self, rec: Recordatorio) -> None:
        if rec.bloqueado_por:
            rec.bitacora = list(rec.bitacora or []) + [{"fecha": datetime.now().isoformat(timespec="seconds"),
                                                        "por": self.cfg.usuario, "por_nombre": self.cfg.nombre_visible,
                                                        "texto": f"Desbloqueada (esperaba a {rec.bloqueado_por})"}]
        self.bloquear(rec, "")

    def bloqueadas(self) -> list[Recordatorio]:
        return [r for r in self.agenda.pendientes() if r.bloqueado_por]

    def _revisar_bloqueadas(self, ahora: datetime) -> bool:
        from .feriados import es_habil, habiles_entre
        if not es_habil(ahora) or ahora.hour < 9:
            return False
        for r in self.bloqueadas():
            ultimo = parse_iso(r.bloqueado_aviso) or parse_iso(r.bloqueado_desde)
            if not ultimo or habiles_entre(ultimo, ahora) < max(1, self.cfg.bloqueo_dias):
                continue
            r.bloqueado_aviso = ahora.isoformat(timespec="seconds")
            self.agenda.guardar_local(r)
            desde = parse_iso(r.bloqueado_desde) or ultimo
            dias = habiles_entre(desde, ahora)
            self.decir.emit(f"«{r.titulo}» sigue esperando a {r.bloqueado_por} desde el {desde:%d/%m} "
                            f"({dias} día{'s' if dias != 1 else ''} hábil{'es' if dias != 1 else ''}). "
                            "¿Le escribes para destrabarla?", 12)
            return True
        return False

    # ------------------------------------------------------------------ cronometro
    def cron_activo(self) -> Optional[Recordatorio]:
        return next((r for r in self.agenda.pendientes() if r.cron_inicio), None)

    def iniciar_cron(self, rec: Recordatorio) -> None:
        otro = self.cron_activo()
        if otro and otro.id != rec.id:
            self._parar_cron(otro)
            self.agenda.guardar_local(otro)
        if not rec.cron_inicio:
            rec.cron_inicio = datetime.now().isoformat(timespec="seconds")
            self.agenda.guardar_local(rec)
        self._cambio()

    def _parar_cron(self, rec: Recordatorio) -> None:
        ini = parse_iso(rec.cron_inicio)
        if ini:
            rec.tiempo_seg = int(rec.tiempo_seg or 0) + max(0, int((datetime.now() - ini).total_seconds()))
        rec.cron_inicio = None

    def detener_cron(self, rec: Recordatorio) -> None:
        self._parar_cron(rec)
        rec.tocar("", self.cfg.usuario)
        self.agenda.guardar_local(rec)
        self._publicar(rec)
        self._cambio()

    # ------------------------------------------------------------------ proyectos
    def proyectos(self) -> list[tuple[str, int, int]]:
        """[(proyecto, hechas, total)] de mis tareas (sin las reasignadas), por nombre."""
        cuenta: dict = {}
        for r in self.agenda.mis_recordatorios():
            if r.proyecto and r.estado != "reasignado":
                h, t = cuenta.get(r.proyecto, (0, 0))
                cuenta[r.proyecto] = (h + (0 if r.pendiente else 1), t + 1)
        return sorted(((p, h, t) for p, (h, t) in cuenta.items()), key=lambda x: x[0].lower())

    # ------------------------------------------------------------------ delegar un correo
    def personas_delegables(self) -> list[dict]:
        lista = self.usuarios_red or getattr(self, "directorio", [])
        return [u for u in lista if u.get("usuario") and u["usuario"] != self.cfg.usuario]

    def delegar_correo(self, c: Correo, usuario: str, nombre: str, nota: str = "",
                       compromiso: Optional[str] = None) -> Recordatorio:
        """Crea la tarea en la agenda de la otra persona y me deja un seguimiento bloqueado hasta que la cierre."""
        detalle = (f"Delegado por {self.cfg.nombre_visible} desde un correo.\nDe: {c.remitente}\n"
                   f"Recibido: {c.recibido:%d/%m/%Y %H:%M}" + (f"\nCuenta: {c.cuenta}" if c.cuenta else "")
                   + (f"\n\n{nota.strip()}" if nota.strip() else "")
                   + (f"\n\n—\n{c.cuerpo.strip()[:1500]}" if c.cuerpo else ""))
        prio = c.prioridad if c.prioridad in ("critica", "alta", "media") else "media"
        suyo = self.asignar_nuevo(usuario, nombre, c.asunto, detalle=detalle, prioridad=prio, correo_id=c.id,
                                  compromiso=compromiso)
        mio = self.crear(f"Seguimiento: {c.asunto}", ["local"], prioridad=prio, correo_id=c.id, origen="correo",
                         detalle=f"Delegado a {nombre}" + (f": {nota.strip()}" if nota.strip() else ""),
                         bloqueado_por=nombre, bloqueado_desde=datetime.now().isoformat(timespec="seconds"),
                         delegado={"usuario": usuario, "nombre": nombre, "rec_id": suyo.id}, compromiso=compromiso)
        self.atender_correo(c, True)
        return mio

    def _revisar_delegados(self) -> None:
        """(hilo de red) Si la persona ya cerro lo que le delegue, cierro mi seguimiento."""
        mios = [r for r in self.agenda.pendientes() if r.delegado.get("rec_id")]
        if not mios:
            return
        agendas: dict = {}
        listos = []
        for r in mios:
            u = r.delegado.get("usuario", "")
            if u not in agendas:
                try:
                    agendas[u] = {x.id: x for x in self.agenda.red.agenda(u)}
                except OSError:
                    agendas[u] = {}
            suyo = agendas[u].get(r.delegado["rec_id"])
            if suyo is None:
                continue
            from .storage import _unir_bitacora
            nueva = _unir_bitacora(r.bitacora, [c for c in suyo.bitacora if c.get("por") != self.cfg.usuario])
            cambio = len(nueva) != len(r.bitacora or [])
            r.bitacora = nueva
            if not suyo.pendiente and suyo.estado != "reasignado":
                if r.caso and suyo.caso:
                    r.caso = dict(r.caso, **{k: suyo.caso.get(k) for k in ("cerrado", "informado", "nota_cierre",
                                                                              "a_tiempo", "tomado", "resultado",
                                                                              "cerrado_por_nombre", "motivo",
                                                                              "respuesta_cliente")})
                r.bloqueado_por = ""
                r.marcar_hecho(True, self.cfg.usuario)
                listos.append(r)
                cambio = True
            if cambio:
                self.agenda.guardar_local(r)
        self._agendas_delegados = {u: list(x.values()) for u, x in agendas.items()}
        try:
            self._revisar_casos_derivados(agendas)
        except Exception:
            traceback.print_exc()
        if listos:
            self.delegados_listos.emit(listos)

    def comentar(self, rec: Recordatorio, texto: str) -> Optional[dict]:
        """Bitacora: agrega un comentario a una tarea (mia o de alguien de mi equipo)."""
        texto = (texto or "").strip()
        if not texto:
            return None
        c = {"fecha": datetime.now().isoformat(timespec="seconds"), "por": self.cfg.usuario,
             "por_nombre": self.cfg.nombre_visible, "texto": texto[:2000]}
        rec.bitacora = list(rec.bitacora or []) + [c]
        if not rec.asignado_a or rec.asignado_a == self.cfg.usuario:
            rec.tocar("comentario", self.cfg.usuario)
            self.agenda.guardar_local(rec)
            self._publicar(rec)
            self._cambio()
        else:                                               # tarea de otra persona: va a su agenda en red
            def tarea():
                if not self.agenda.red.disponible:
                    raise OSError("Carpeta de red no disponible")
                self.agenda.red.comentar(rec.asignado_a, rec.id, c)
                self._refrescar_equipo()
            self._en_fondo(tarea)
        return c

    def _repetir(self, rec: Recordatorio) -> Optional[Recordatorio]:
        """Crea la siguiente ocurrencia de un recordatorio repetitivo (una sola vez por ocurrencia)."""
        from . import repetir
        base = rec.inicio_dt or rec.dt
        if not base:
            return None
        sig = repetir.siguiente(rec.repetir, base, datetime.now() - timedelta(minutes=1))
        if not sig:
            return None
        if any(r.titulo == rec.titulo and r.repetir == rec.repetir and r.pendiente and r.inicio_dt == sig
               for r in self.agenda.mis_recordatorios()):
            return None
        delta = sig - base
        kw = {"detalle": rec.detalle, "prioridad": rec.prioridad, "lugar": rec.lugar, "repetir": rec.repetir,
              "pasos": [{"texto": p["texto"], "hecho": False} for p in rec.pasos],
              "fecha": (rec.dt + delta).isoformat() if rec.dt else None}
        if rec.inicio:
            kw["inicio"] = (rec.inicio_dt + delta).isoformat()
        if rec.fin:
            kw["fin"] = (rec.fin_dt + delta).isoformat()
        destinos = [d for d in ("local", "red", "google", "outlook") if rec.enlaces.get(d)] or ["local"]
        nuevo = self.crear(rec.titulo, destinos, **kw)
        self.decir.emit(f"↻ Programé el siguiente: {rec.titulo} — {sig:%d/%m %H:%M}", 5)
        return nuevo

    def eliminar(self, rec: Recordatorio, por_usuario: bool = True) -> None:
        """Borra un recordatorio y sus copias. Si es una reunion sincronizada, se recuerda (lapida) para
        que su original o una copia que tarda en irse no la vuelvan a traer."""
        info = None
        if rec.externo:
            from .espejo import lapida
            info = lapida(rec, por_usuario)
        elif any(isinstance(rec.enlaces.get(k), str) for k in ("google", "outlook")):
            info = {"enlaces": [v for k, v in rec.enlaces.items() if k in ("google", "outlook") and isinstance(v, str)]}
        self.agenda.eliminar_local(rec, info)
        self._en_fondo(lambda: (lambda e: e and self.error.emit("; ".join(e)))(
            self.agenda.eliminar_remoto(rec)))
        self._cambio()

    def mover_minutos(self, rec: Recordatorio, minutos: int) -> None:
        """«+15 min»: corre la reunion o tarea (aviso, inicio y fin) y lo publica en sus destinos."""
        from .siguiente import mover
        mover(rec, minutos)
        rec.notificado = False
        rec.pospuesto_hasta = None
        rec.tocar(f"movida {minutos:+d} min", self.cfg.usuario)
        self.guardar(rec)

    def mover_ajeno(self, rec: Recordatorio, minutos: int) -> None:
        """Supervisor o ejecutivo corre una tarea o reunion de otra persona (en su agenda en red).
        A esa persona le llega un aviso con la nueva hora."""
        if not self.cfg.puede("reasignar"):
            raise PermissionError("Tu perfil no permite mover tareas de otras personas")
        from .siguiente import mover
        duenio, titulo = rec.asignado_a, rec.titulo
        mover(rec, minutos)                                    # se ve al instante en la linea de tiempo

        def tarea():
            if not self.agenda.red.disponible:
                raise OSError("Carpeta de red no disponible")
            hecho = []

            def cambiar(items):
                for x in items:
                    if x.id == rec.id and x.pendiente:
                        mover(x, minutos)
                        x.notificado = False
                        x.tocar(f"movida {minutos:+d} min por {self.cfg.nombre_visible}", self.cfg.usuario)
                        hecho.append(x)
                return items
            self.agenda.red.modificar_agenda(duenio, cambiar)
            if hecho:
                nueva = hecho[0].inicio_dt or hecho[0].dt
                self.enviar_aviso(f"🕑 {self.cfg.nombre_visible} movió «{titulo[:60]}»"
                                  + (f" a las {nueva:%H:%M}" if nueva else "") + ".", [duenio], dias=1)
            self._refrescar_equipo()
        self._en_fondo(tarea)

    def avisarme_en(self, titulo: str, minutos: int = 15) -> Recordatorio:
        """Para citas externas: no se mueven (avisaria a los invitados); solo se recuerda mas tarde."""
        cuando = (datetime.now() + timedelta(minutes=minutos)).replace(second=0, microsecond=0)
        return self.crear(titulo, ["local"], prioridad="alta", fecha=cuando.isoformat())

    def posponer(self, rec: Recordatorio, minutos: int = 10) -> None:
        rec.pospuesto_hasta = (datetime.now() + timedelta(minutes=minutos)).replace(
            microsecond=0).isoformat()
        rec.notificado = False
        rec.tocar(f"pospuesto {minutos} min", self.cfg.usuario)
        self.agenda.guardar_local(rec)
        self._cambio()

    def revisar_recordatorios(self) -> None:
        ahora = datetime.now()
        for r in self.agenda.pendientes():
            cuando = parse_iso(r.pospuesto_hasta) or r.dt
            if cuando and cuando <= ahora and not r.notificado:
                r.notificado = True
                self.agenda.guardar_local(r)
                self.recordar.emit(r)
                self.recalcular_animo()
                return          # uno a la vez; el resto en el siguiente ciclo
        if self._avisar_evento_externo(ahora):
            return
        if self._revisar_pospuestos(ahora):
            return
        if self._avisar_compromisos(ahora):
            return
        self._revisar_casos(ahora)
        self._revisar_promesas(ahora)
        if self._revisar_bloqueadas(ahora):
            return
        if self._avisar_espera_clave(ahora):
            return
        if self._preparar_proxima(ahora):
            return
        if self._ofrecer_acta(ahora):
            return
        self._revisar_ausencia(ahora.date())
        self.respaldar()
        self.revisar_racha()
        # recordatorio periodico de correos criticos sin atender
        crit = [c for c in self.correos_pendientes() if c.prioridad in ("critica", "alta")]
        if crit and ahora - self._ultimo_aviso_correo > timedelta(minutes=30):
            self._ultimo_aviso_correo = ahora
            lista = "\n".join(f"• {c.asunto[:60]}" for c in crit[:3])
            self.decir.emit(f"Tienes {len(crit)} correo(s) importantes sin atender:\n{lista}", 14)
        self.recalcular_animo()

    # ------------------------------------------------------------------ red
    def _tick_red(self) -> None:
        self.sincronizar()
        if self.cfg.permisos["ver_agenda_de"]:
            self.refrescar_equipo()

    def _diag(self, componente: str, ok: bool, detalle: str = "", exc: BaseException | None = None) -> None:
        """Anota en «Estado de Enaap» como salio la ultima vuelta; si falla varias veces seguidas, avisa UNA vez."""
        from . import diagnostico
        avisar = diagnostico.error(componente, exc) if exc is not None else diagnostico.registrar(componente, ok, detalle)
        if avisar:
            self.decir.emit(f"⚠️ {componente} falló {diagnostico.AVISAR_TRAS} veces seguidas. Lo ves en "
                            "Configuración → Estado de Enaap.", 12)

    def sincronizar(self) -> None:
        if self.cfg.carpeta_red:
            self._en_fondo(self._sincronizar)

    def _sincronizar(self) -> None:
        try:
            llegados = [r for r in self.agenda.sincronizar() if r.id not in self._devueltos]
        except Exception as e:
            self._diag("Carpeta de red", False, exc=e)
            raise
        self.red_ok = self.agenda.red.disponible
        self._diag("Carpeta de red", self.red_ok,
                   "Sincronizada" if self.red_ok else f"No encuentro la carpeta {self.cfg.carpeta_red}")
        if llegados:
            self.asignados.emit(llegados)
        try:                                              # lideres autorizados
            from . import autorizados as AU
            self._autorizados = AU.leer(self.agenda.red.raiz)
            if not AU.autorizado(self._autorizados, self.cfg.usuario, self.cfg.perfil):
                self.perfil_revocado.emit(self.cfg.perfil)
        except (OSError, TypeError, AttributeError):
            pass
        try:                                              # lideres de turno
            from .storage import _leer_json
            t = _leer_json(self.agenda.red.raiz / "turnos_casos.json", [])
            self._turnos_red = t if isinstance(t, list) else []
        except (OSError, TypeError, AttributeError):
            pass
        try:                                              # tipos de caso definidos para el equipo
            from .storage import _leer_json
            t = _leer_json(self.agenda.red.raiz / "tipos_caso.json", None)
            self._tipos_caso_red = t if isinstance(t, list) and t else None
        except (OSError, TypeError, AttributeError):
            pass
        try:                                              # dias no laborables del equipo
            from . import feriados
            from .storage import _leer_json
            self._feriados_red = _leer_json(self.agenda.red.raiz / "feriados.json", []) or []
            feriados.poner_extra(self.cfg.dias_no_laborables, self._feriados_red)
        except (OSError, TypeError, AttributeError):
            pass
        try:
            self.directorio = self.agenda.red.usuarios()      # para delegar (cualquier perfil)
            self._revisar_delegados()
            self._revisar_escalamiento()
            self._revisar_reconocimientos()
        except OSError:
            pass
        resueltas = getattr(self.agenda, "aprobaciones_resueltas", [])
        if resueltas:
            self.agenda.aprobaciones_resueltas = []
            self.aprobacion_resuelta.emit(resueltas)
        nuevos = getattr(self.agenda, "comentarios_nuevos", [])
        if nuevos:
            self.agenda.comentarios_nuevos = []
            self.comentados.emit(nuevos)
        try:
            self._revisar_avisos()
        except OSError:
            pass
        self.datos_cambio.emit()

    # ------------------------------------------------------------------ avisos del supervisor
    def puede_enviar_avisos(self) -> bool:
        return bool(self.cfg.carpeta_red and self.cfg.permisos["ver_agenda_de"])

    def _revisar_avisos(self) -> None:
        """(hilo de red) Trae avisos nuevos para mi y las lecturas de los que envie."""
        from . import avisos as A
        red = self.agenda.red
        if not red.disponible:
            return
        self._revisar_reto(red)
        todos = red.avisos()
        for a in A.para_mi(todos, self.cfg.usuario, self.avisos_vistos.datos):
            self.avisos_vistos.add(a["id"])
            if a["id"] not in {x["id"] for x in self.avisos_pendientes}:
                self.avisos_pendientes.append(a)
            self.aviso_recibido.emit(a)
        if self.puede_enviar_avisos():
            mios = [a for a in todos if a.get("de", "").lower() == self.cfg.usuario.lower()]
            for a in mios:
                a["leidos"] = red.leidos_de(a["id"])
            self.avisos_enviados = mios
            self.avisos_cambio.emit()

    def _revisar_reto(self, red) -> None:
        from . import retos as RT
        actual = red.reto(RT.semana_de(date.today()))
        if (actual or {}).get("tipo") != (self.reto_actual or {}).get("tipo"):
            self.reto_actual = actual
            self.reto_cambio.emit(actual)
        self.reto_actual = actual
        if actual:
            p = RT.progreso(actual["tipo"], self)
            if p["cumplido"] and actual["semana"] not in self.cfg.retos_ganados:
                self.cfg.retos_ganados = list(self.cfg.retos_ganados) + [actual["semana"]]
                nuevo_premio = RT.PREMIO not in self.cfg.disfraces_ganados
                if nuevo_premio:
                    self.cfg.disfraces_ganados = list(self.cfg.disfraces_ganados) + [RT.PREMIO]
                self.cfg.guardar()
                self.reto_ganado.emit(dict(actual, premio_nuevo=nuevo_premio))

    def proponer_reto(self, tipo: str) -> None:
        from . import retos as RT
        r = RT.nuevo(tipo, self.cfg.nombre_visible)

        def tarea():
            if not self.agenda.red.disponible:
                raise OSError("Carpeta de red no disponible")
            self.agenda.red.publicar_reto(r)
            self.reto_actual = r
            self.reto_cambio.emit(r)
        self._en_fondo(tarea)
        self.enviar_aviso(f"🏆 Reto de la semana: {r['titulo']}. {RT.RETOS[tipo][1]}. ¡Quien lo cumpla gana el "
                          "disfraz Campeón!", ["*"], False, 7)

    def enviar_aviso(self, texto: str, para: list[str], urgente: bool = False, dias: int = 1,
                     extra: dict | None = None) -> dict:
        from . import avisos as A
        a = A.nuevo(self.cfg.usuario, self.cfg.nombre_visible, texto, para, urgente, dias)
        if extra:
            a.update(extra)

        def tarea():
            if not self.agenda.red.disponible:
                raise OSError("Carpeta de red no disponible: el aviso no se envió")
            self.agenda.red.publicar_aviso(a)
            a["leidos"] = []
            self.avisos_enviados = [a] + [x for x in self.avisos_enviados if x["id"] != a["id"]]
            self.avisos_cambio.emit()
        self._en_fondo(tarea)
        return a

    def confirmar_aviso(self, aviso_id: str) -> None:
        """«Entendido»: queda registrado para quien lo envio."""
        self.avisos_pendientes = [x for x in self.avisos_pendientes if x["id"] != aviso_id]
        self.datos_cambio.emit()
        self._en_fondo(lambda: self.agenda.red.marcar_aviso_leido(aviso_id, self.cfg.usuario,
                                                                    self.cfg.nombre_visible))

    def responder_aviso(self, aviso: dict, texto: str) -> None:
        self.confirmar_aviso(aviso["id"])
        self.enviar_aviso(f"Respuesta a «{aviso['texto'][:60]}»: {texto}", [aviso["de"]])

    def refrescar_equipo(self) -> None:
        """Pide en segundo plano una copia nueva de usuarios y agendas del equipo.
        El panel muestra la copia en memoria y se actualiza con `equipo_cambio`."""
        if not self.cfg.carpeta_red or self._equipo_en_curso:
            return
        self._equipo_en_curso = True
        self._en_fondo(self._refrescar_equipo)

    def _refrescar_equipo(self) -> None:
        try:
            red = self.agenda.red
            self.red_ok = red.disponible
            if not self.red_ok:
                return
            usuarios = red.usuarios()
            ver = set(self.cfg.permisos["ver_agenda_de"])
            equipo = [u for u in usuarios if u.get("perfil") in ver and u.get("usuario") != self.cfg.usuario]
            agendas = {u["usuario"]: red.agenda(u["usuario"]) for u in equipo}
            self.usuarios_red, self.equipo, self.agendas_equipo = usuarios, equipo, agendas
            try:
                from . import reconocimientos as RC
                self.reconocimientos_semana = RC.de_la_semana(RC.leer(red.raiz, 8))
            except OSError:
                pass
            if self.soy_lider():                   # todos los lideres ven todos los casos
                try:
                    casos = []
                    for u in usuarios:
                        recs = agendas.get(u["usuario"]) if u["usuario"] in agendas else red.agenda(u["usuario"])
                        casos += [r for r in recs if r.caso and not r.caso.get("seguimiento") and r.estado != "reasignado"]
                    vistos, unicos = set(), []
                    for r in casos:
                        if r.id not in vistos:
                            vistos.add(r.id)
                            unicos.append(r)
                    self.casos_equipo = unicos
                except OSError:
                    pass
            self.equipo_actualizado = datetime.now()
        finally:
            self._equipo_en_curso = False
            self.equipo_cambio.emit()

    def reasignar(self, rec: Recordatorio, a_usuario: str, a_nombre: str) -> None:
        def tarea():
            self.agenda.reasignar(rec, a_usuario, a_nombre)
            self.datos_cambio.emit()
            self._refrescar_equipo()
        self._en_fondo(tarea)

    def asignar_nuevo(self, a_usuario: str, a_nombre: str, titulo: str, **kw) -> Recordatorio:
        """Ejecutivo/Supervisor crea una tarea directamente en la agenda de otro usuario."""
        rec = Recordatorio(titulo=titulo, creado_por=self.cfg.usuario,
                           creado_por_nombre=self.cfg.nombre_visible, asignado_a=a_usuario,
                           asignado_a_nombre=a_nombre, destinos=["red"], origen="reasignacion", **kw)
        rec.tocar(f"asignado por {self.cfg.nombre_visible}", self.cfg.usuario)

        def tarea():
            if not self.agenda.red.disponible:
                raise OSError("Carpeta de red no disponible")
            self.agenda.red.upsert(rec)
            self._refrescar_equipo()
        self._en_fondo(tarea)
        return rec

    # ------------------------------------------------------------------ correo
    def revisar_correo(self) -> None:
        from .mail import cuentas_elegidas
        if not (self.cfg.puede("correo") and cuentas_elegidas(self.cfg)):
            return
        if self._leyendo_correo:            # la anterior no termino: no encolar otra
            return
        self._leyendo_correo = True
        self._en_fondo(self._revisar_correo_seguro, pool=self.pool_correo)

    def _revisar_correo_seguro(self) -> None:
        try:
            self._revisar_correo()
            self.estado_correo = ""
            errores = getattr(self.lector, "errores", None) if self.lector is not None else None
            self._diag("Correo", not errores, ("No pude leer: " + "; ".join(errores)) if errores else
                       f"{len(self.correos)} correos leídos en {getattr(self, 'ultima_lectura_s', '?')} s")
        except Exception as e:
            self.estado_correo = f"No pude leer el correo: {e}"
            self._diag("Correo", False, exc=e)
            self.correos_cambio.emit()
            raise
        finally:
            self._leyendo_correo = False

    def _revisar_correo(self) -> None:
        import time as _t
        if self.lector is None:
            self.lector = crear_lector(self.cfg)
        if self.lector is None:
            return
        if not self.correos:                # primera vez: mostrar la bandeja de entrada en segundos
            self.estado_correo = "Leyendo la bandeja de entrada…"
            self.correos_cambio.emit()
            try:
                self._publicar_correos(self.lector.ultimos(60, 0, solo_bandeja=True), primera=True)
            except TypeError:
                pass
            self.estado_correo = "Leyendo el resto del periodo y las subcarpetas…"
            self.correos_cambio.emit()
        t0 = _t.monotonic()
        correos = self.lector.ultimos(60, max(0, self.cfg.dias_correos))
        self.ultima_lectura_s = round(_t.monotonic() - t0, 1)
        self.estadisticas_correo = list(getattr(self.lector, "estadisticas", []) or [])
        if getattr(self.lector, "errores", None):      # alguna cuenta fallo; las demas si se leyeron
            self.error.emit("No pude leer: " + "; ".join(self.lector.errores))
        self._publicar_correos(correos)
        if self.cfg.seguimiento_activo and hasattr(self.lector, "enviados"):
            try:
                self.enviados = self.lector.enviados(max(3, self.cfg.seguimiento_ventana))
            except Exception as e:                 # sin carpeta de enviados: no frena el resto
                import logging
                logging.getLogger(__name__).info("No pude leer enviados: %s", e)
            self.recalcular_seguimientos(avisar=True)

    # ------------------------------------------------------------------ seguimiento de enviados
    def recalcular_seguimientos(self, avisar: bool = False) -> None:
        from .seguimiento import bandeja, calcular
        if not (self.cfg.seguimiento_activo and self.cfg.puede("correo")):
            self.seguimientos, self.bandeja_enviados = [], []
        else:
            self.seguimientos = calcular(self.enviados, self.correos, self.cfg, self.estado_seguimiento)
            self.bandeja_enviados = bandeja(self.enviados, self.correos, self.cfg, self.estado_seguimiento)
        if avisar:
            hoy = date.today().isoformat()
            nuevos = [x for x in self.seguimientos if self.estado_seguimiento.avisados.get(x.id) != hoy]
            if nuevos:
                for x in nuevos:
                    self.estado_seguimiento.avisados[x.id] = hoy
                self.estado_seguimiento.guardar()
                self.seguimiento_aviso.emit(nuevos)
        self.correos_cambio.emit()
        self.datos_cambio.emit()

    def seguimiento(self, sid: str):
        return next((x for x in self.seguimientos if x.id == sid), None)

    def descartar_seguimiento(self, sid: str, si: bool = True) -> None:
        """«Ya me respondieron» o «no hace falta seguirlo»."""
        self.estado_seguimiento.descartar(sid, si)
        self.recalcular_seguimientos()

    def posponer_seguimiento(self, sid: str, dias: int = 2) -> None:
        self.estado_seguimiento.posponer(sid, dias)
        self.recalcular_seguimientos()

    def abrir_enviado(self, sid: str) -> None:
        if self.lector is not None:
            self._en_fondo(self.lector.abrir, sid, pool=self.pool_correo)

    def insistir(self, sid: str) -> None:
        """Abre un correo de seguimiento listo para enviar (responder a todos en Outlook,
        redactar en Thunderbird o el programa de correo predeterminado)."""
        from .seguimiento import texto_insistir
        x = self.seguimiento(sid) or next((e for e in self.bandeja_enviados if e.id == sid), None)
        if x is None:
            return
        asunto, cuerpo = texto_insistir(x, self.cfg.nombre_visible)
        env = next((c for c in self.enviados if c.id == sid), None)
        self.redactar(x.para, asunto, cuerpo, env.origen if env else "", sid if env else "", todos=True)

    def responder_con(self, c: Correo, texto: str) -> None:
        """Respuesta ya escrita a un correo recibido (el usuario la revisa y envia)."""
        asunto = c.asunto if re.match(r"^\s*(re|rpta|res)\s*:", c.asunto or "", re.I) else f"RE: {c.asunto}"
        self.redactar(c.remitente, asunto, texto, c.origen, c.id, todos=False)

    def redactar(self, para: str, asunto: str, cuerpo: str, origen: str = "", entry_id: str = "",
                 todos: bool = False) -> None:
        if origen == "outlook" and entry_id:
            def responder():
                import win32com.client
                it = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI").GetItemFromID(entry_id)
                r = it.ReplyAll() if todos else it.Reply()
                r.Body = cuerpo.replace("\n", "\r\n") + "\r\n\r\n" + (r.Body or "")
                r.Display()
            self._en_fondo(responder, pool=self.pool_correo)
            return
        from .mail.thunderbird import exe_thunderbird
        exe = exe_thunderbird() if origen == "thunderbird" else None
        if exe:
            import subprocess
            # entre comillas simples Thunderbird acepta comas (varios destinatarios)
            limpio = {k: v.replace("'", "’") for k, v in {"to": para, "subject": asunto, "body": cuerpo}.items()}
            arg = ",".join(f"{k}='{v}'" for k, v in limpio.items())
            subprocess.Popen([exe, "-compose", arg], close_fds=True,
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
            return
        from urllib.parse import quote
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        destino = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", para or "")
        QDesktopServices.openUrl(QUrl(f"mailto:{','.join(destino)}?subject={quote(asunto)}&body={quote(cuerpo)}"))

    def notas(self):
        from .config import dir_datos
        from .notas import Notas
        return Notas(dir_datos() / "notas.json")

    def nota_a_tarea(self, nota: dict) -> Recordatorio:
        from .lenguaje import interpretar
        primera = nota["texto"].strip().splitlines()[0][:120]
        i = interpretar(primera)
        destinos = ["local"] + (["red"] if self.cfg.carpeta_red else [])
        rec = self.crear(i.titulo or primera, destinos, prioridad=i.prioridad, repetir=i.repetir,
                         fecha=i.fecha.isoformat() if i.fecha and i.con_hora else None,
                         detalle=nota["texto"] if "\n" in nota["texto"] or len(nota["texto"]) > 120 else "")
        self.notas().borrar(nota["id"])
        return rec

    def plantillas_tareas(self):
        from .config import dir_datos
        from .plantillas_tareas import Plantillas
        red = self.agenda.red.raiz / "plantillas_tareas.json" if self.cfg.carpeta_red and self.agenda.red.raiz else None
        try:                                   # la red puede estar caida: no esperar
            from .netshare import alcanzable
            if red is not None and not alcanzable(str(red.parent), timeout=1.0):
                red = None
        except Exception:
            red = None
        return Plantillas(dir_datos() / "plantillas_tareas.json", red)

    def personas_equipo(self) -> tuple[list[dict], dict]:
        """(equipo visible, cargas) para repartir tareas (copia en memoria del Tablero)."""
        from . import tablero as T
        if not (self.cfg.carpeta_red and self.cfg.permisos["ver_agenda_de"]):
            return [], {}
        personas = [u for u in self.equipo if not (u.get("avance") or {}).get("ausente_activa")]
        cargas = {f.usuario: f.carga for f in T.filas(personas, self.agendas_equipo)}
        return personas, cargas

    def aplicar_plantilla_tareas(self, asignaciones: list, nombre_plantilla: str) -> int:
        destinos = ["local"] + (["red"] if self.cfg.carpeta_red else [])
        for a in asignaciones:
            detalle = f"De la plantilla «{nombre_plantilla}»"
            if not a.usuario or a.usuario == self.cfg.usuario:
                self.crear(a.titulo, destinos, detalle=detalle, fecha=a.fecha.isoformat(), prioridad=a.prioridad)
            else:
                self.asignar_nuevo(a.usuario, a.nombre, a.titulo, detalle=detalle, fecha=a.fecha.isoformat(),
                                   prioridad=a.prioridad)
        return len(asignaciones)

    def plantillas_respuesta(self):
        from .config import dir_datos
        from .plantillas_respuesta import Plantillas
        return Plantillas(dir_datos() / "plantillas_respuesta.json")

    def responder_plantilla(self, c: Correo, nombre: str, atender: bool = True) -> bool:
        from .plantillas_respuesta import completar
        p = self.plantillas_respuesta().buscar(nombre)
        if not p:
            return False
        self.responder_con(c, completar(p["texto"], c, self.cfg.nombre_visible))
        if atender:
            self.atender_correo(c, True)
        return True

    # ------------------------------------------------------------------ preparar reunion
    def reuniones_proximas(self, dias: float = 1, atras_horas: float = 1, incluir_hechas: bool = False) -> list[dict]:
        """Reuniones propias y de calendarios externos entre `atras_horas` atras y `dias` adelante."""
        ahora = datetime.now()
        desde, hasta = ahora - timedelta(hours=atras_horas), ahora + timedelta(days=dias)
        propias = self.agenda.mis_recordatorios() if incluir_hechas else self.agenda.pendientes()
        out = []
        for r in propias:
            ini = r.inicio_dt
            if r.es_reunion and r.estado != "reasignado" and ini and desde <= ini <= hasta:
                out.append({"id": r.id, "titulo": r.titulo, "inicio": ini, "fin": r.fin_dt, "lugar": r.lugar,
                            "fuente": "Enaap", "uid": r.ical_uid or ""})
        for ev in self.eventos_externos():
            if ev.get("todo_el_dia") or not (desde <= ev["inicio"] <= hasta):
                continue
            fuente = {"thunderbird": "Thunderbird", "outlook": "Outlook"}.get(ev.get("fuente"), "Google")
            out.append({"id": ev["id"], "titulo": ev["titulo"], "inicio": ev["inicio"], "fin": ev.get("fin"),
                        "lugar": ev.get("lugar", ""), "fuente": fuente, "uid": ev.get("uid", "")})
        return sorted(out, key=lambda r: r["inicio"])

    def reunion_en_curso(self, ahora: datetime | None = None) -> Optional[dict]:
        ahora = ahora or datetime.now()
        for r in self.reuniones_proximas(dias=0.01, atras_horas=10):
            fin = r.get("fin") or r["inicio"] + timedelta(hours=1)
            if r["inicio"] <= ahora < fin:
                return dict(r, fin=fin)
        return None

    def preparar(self, titulo: str, uid: str = ""):
        """Correos relacionados con una reunion (para el boton de Mi agenda)."""
        from .preparar import relacionados
        return relacionados(titulo, self.correos, uid, tope=20)

    def _preparar_proxima(self, ahora: datetime) -> bool:
        if not self.cfg.preparar_activo:
            return False
        from .preparar import Preparacion, relacionados
        minutos = max(1, self.cfg.preparar_minutos)
        for r in self.reuniones_proximas():
            clave = f"{r['id']}|{r['inicio']:%Y%m%d%H%M}"
            falta = (r["inicio"] - ahora).total_seconds() / 60
            if not (0 < falta <= minutos) or clave in self.preparadas:
                continue
            correos, claves = relacionados(r["titulo"], self.correos, r.get("uid", "")) \
                if self.cfg.puede("correo") else ([], [])
            previa, tareas = self.pendientes_acta_anterior(r["titulo"], r["inicio"])
            abiertas = [t for t in tareas if t["estado"] != "hecha"]
            if not correos and not abiertas:
                continue
            self.preparadas.add(clave)
            p = Preparacion(r["id"], r["titulo"], r["inicio"], r.get("lugar", ""), r.get("fuente", ""), correos, claves)
            p.acta_anterior = previa
            p.tareas_abiertas = abiertas
            self.preparar_reunion.emit(p)
            return True
        return False

    # ------------------------------------------------------------------ acta de reunion
    def _ofrecer_acta(self, ahora: datetime) -> bool:
        if not self.cfg.acta_ofrecer:
            return False
        from .acta import terminadas
        lista = terminadas(self.reuniones_proximas(dias=0, atras_horas=6, incluir_hechas=True), ahora,
                           self.actas_ofrecidas.datos)
        if not lista:
            return False
        r = lista[0]
        self.actas_ofrecidas.add(r["clave"])
        self.ofrecer_acta.emit(r)
        return True

    def indice_actas(self):
        from .acta import IndiceActas
        from .config import dir_datos
        return IndiceActas(dir_datos() / "actas" / "indice.json")

    def pendientes_acta_anterior(self, titulo: str, antes_de: datetime) -> tuple[dict | None, list[dict]]:
        """(acta anterior de la misma reunion, sus tareas con estado)."""
        from .acta import estado_tareas
        previa = self.indice_actas().anterior(titulo, antes_de)
        if not previa:
            return None, []
        return previa, estado_tareas(previa, self.agenda.mis_recordatorios(), self.agendas_equipo)

    def guardar_acta(self, acta) -> str:
        """Guarda el acta (local y red) y crea sus tareas. Devuelve la ruta local."""
        from .config import dir_datos
        acta.autor = self.cfg.nombre_visible
        carpeta = dir_datos() / "actas"
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / acta.nombre_archivo()
        ruta.write_text(acta.texto(), encoding="utf-8")
        destinos = ["local"] + (["red"] if self.cfg.carpeta_red else [])
        creadas = []
        for t in acta.tareas:
            detalle = f"Tarea del acta «{acta.titulo}» ({acta.inicio:%d/%m})"
            fecha = t.fecha.isoformat() if t.fecha else None
            if not t.responsable or t.responsable == self.cfg.usuario:
                r = self.crear(t.titulo, destinos, detalle=detalle, fecha=fecha, prioridad=t.prioridad, acta=acta.id)
            else:
                r = self.asignar_nuevo(t.responsable, t.responsable_nombre, t.titulo, detalle=detalle, fecha=fecha,
                                       prioridad=t.prioridad, acta=acta.id)
            creadas.append({"id": r.id, "titulo": t.titulo, "responsable": t.responsable or self.cfg.usuario,
                            "responsable_nombre": t.responsable_nombre or self.cfg.nombre_visible})
        self.indice_actas().agregar(acta, str(ruta), creadas)
        if self.cfg.carpeta_red:
            texto, nombre = acta.texto(), acta.nombre_archivo()
            self._en_fondo(lambda: self.agenda.red.disponible and self.agenda.red.guardar_acta(nombre, texto))
        return str(ruta)

    # ------------------------------------------------------------------ plan del dia
    def plan_del_dia(self):
        from .plan import armar
        correos = self.correos_pendientes() if self.cfg.puede("correo") else []
        dur = None
        if self.cfg.tiempos_reales:
            from .tiempos import reales
            dur = reales(self.agenda.mis_recordatorios())
        return armar(self.agenda.pendientes(), self.reuniones_proximas(dias=1, atras_horas=12, incluir_hechas=False),
                     correos, self.cfg, duraciones=dur)

    # ------------------------------------------------------------------ cierre del dia
    def resumen_cierre(self) -> dict:
        hoy = date.today()
        from .feriados import siguiente_habil
        mañana = siguiente_habil(hoy)
        from .compromiso import a_dt
        pend = [r for r in self.agenda.pendientes() if not r.es_reunion and (not r.dt or r.dt.date() <= hoy
                                                                            or (a_dt(r.compromiso) or datetime.max).date() <= hoy)]
        correos = self.correos_pendientes() if self.cfg.puede("correo") else []
        return {"logros": self.historial.logros(), "meta": self.historial.meta, "racha": self.historial.racha(),
                "foco_min": self.minutos_foco_hoy(), "pendientes": pend, "correos": len(correos),
                "vencidos": sum(1 for r in pend if r.vencido), "manana": mañana}

    def pasar_a_manana(self) -> int:
        """Reprograma para el siguiente dia habil (a la hora de inicio de la jornada, escalonadas)
        los pendientes de hoy y los vencidos (no las reuniones ni los que se repiten)."""
        r = self.resumen_cierre()
        try:
            h, m = (int(x) for x in self.cfg.jornada_inicio.split(":")[:2])
        except ValueError:
            h, m = 8, 30
        base = datetime.combine(r["manana"], datetime.min.time()).replace(hour=h, minute=m)
        n = 0
        for rec in sorted(r["pendientes"], key=lambda x: ({"critica": 0, "alta": 1}.get(x.prioridad, 2),
                                                          x.dt or datetime.max)):
            if rec.repetir:
                continue
            rec.fecha = (base + timedelta(minutes=15 * min(n, 12))).isoformat()
            rec.notificado = False
            rec.pospuesto_hasta = None
            rec.tocar("pasado a mañana", self.cfg.usuario)
            self.guardar(rec)
            n += 1
        self._cambio()
        return n

    def aplicar_plan(self, plan) -> int:
        """Pone aviso a la hora planificada a las tareas que no tenian hora. Devuelve cuantas."""
        propias = {r.id: r for r in self.agenda.mis_recordatorios()}
        n = 0
        for b in plan.tareas_planificadas():
            for rid in b.ids:
                r = propias.get(rid)
                if r is not None and r.pendiente and r.dt is None:
                    r.fecha = b.inicio.isoformat()
                    r.notificado = False
                    self.guardar(r)
                    n += 1
        self._cambio()
        return n

    # ------------------------------------------------------------------ ausencia (traspaso)
    def programar_ausencia(self, desde, hasta, motivo: str = "", a: str = "auto", devolver: bool = True) -> None:
        c = self.cfg
        c.ausencia_desde, c.ausencia_hasta = desde.isoformat(), hasta.isoformat()
        c.ausencia_motivo, c.ausencia_a, c.ausencia_devolver = motivo, a or "auto", devolver
        c.ausencia_estado = "programada"
        c.guardar()
        self._revisar_ausencia(date.today())
        self.sincronizar()

    def cancelar_ausencia(self) -> None:
        """Ya volvi (o se cancelo): devuelve lo pendiente si estaba activa."""
        if self.cfg.ausencia_estado == "activa":
            self._terminar_ausencia()
        else:
            self.cfg.ausencia_estado = ""
            self.cfg.guardar()
            self.sincronizar()

    def _revisar_ausencia(self, hoy) -> None:
        from . import ausencia as AU
        if self._ausencia_en_curso or not self.cfg.carpeta_red:
            return
        if AU.debe_empezar(self.cfg, hoy):
            self._ausencia_en_curso = True
            self._en_fondo(self._iniciar_ausencia)
        elif AU.debe_terminar(self.cfg, hoy):
            self._terminar_ausencia()

    def _personas_para_traspaso(self) -> tuple[list[dict], dict]:
        from . import tablero as T
        from .ausencia import a_fecha
        red = self.agenda.red
        usuarios = red.usuarios()
        hoy = date.today()
        personas = []
        for u in usuarios:
            av = u.get("avance") or {}
            hasta = a_fecha(av.get("ausente_hasta", ""))
            if u.get("usuario") == self.cfg.usuario or (hasta and hasta >= hoy and av.get("ausente_activa")):
                continue
            personas.append(u)
        if self.cfg.permisos["ver_agenda_de"]:                 # supervisor / ejecutivo: su equipo
            ver = set(self.cfg.permisos["ver_agenda_de"])
            personas = [u for u in personas if u.get("perfil") in ver] or personas
        else:                                                 # agente: sus pares
            personas = [u for u in personas if u.get("perfil") == self.cfg.perfil] or personas
        agendas = {u["usuario"]: red.agenda(u["usuario"]) for u in personas}
        cargas = {f.usuario: f.carga for f in T.filas(personas, agendas)}
        return personas, cargas

    def _iniciar_ausencia(self) -> None:
        from . import ausencia as AU
        from .config import dir_datos
        from .models import ESTADO_REASIGNADO
        try:
            red = self.agenda.red
            if not red.disponible:
                return
            hasta = AU.a_fecha(self.cfg.ausencia_hasta)
            recs = AU.que_traspasar(self.agenda.mis_recordatorios(), hasta)
            personas, cargas = self._personas_para_traspaso()
            plan = AU.repartir(recs, personas, cargas, self.cfg.ausencia_a)
            reg = AU.Registro(dir_datos() / "traspasos.json")
            for rec, p in plan:
                red.reasignar(rec, p["usuario"], p.get("nombre") or p["usuario"], self.cfg.usuario)
                rec.estado = ESTADO_REASIGNADO
                rec.tocar(f"traspasado por ausencia a {p.get('nombre') or p['usuario']}", self.cfg.usuario)
                self.agenda.guardar_local(rec)
                reg.anotar(rec, p)
            reg.guardar()
            self.cfg.ausencia_estado = "activa"
            self.cfg.guardar()
            quienes = sorted({p.get("nombre") or p["usuario"] for _, p in plan})
            self.decir.emit(f"Listo: pasé {len(plan)} pendiente(s) a {', '.join(quienes) or 'nadie'} mientras "
                            f"estés {AU.resumen(self.cfg)}. ¡Que descanses!" if plan else
                            f"Quedaste {AU.resumen(self.cfg)}. No tenías pendientes que pasar.", 10)
            self.datos_cambio.emit()
        finally:
            self._ausencia_en_curso = False
            self.sincronizar()

    def _terminar_ausencia(self) -> None:
        self.cfg.ausencia_estado = ""
        self.cfg.guardar()
        if not self.cfg.ausencia_devolver:
            self.decir.emit("¡Bienvenido de vuelta!", 6)
            self.sincronizar()
            return
        self._ausencia_en_curso = True
        self._en_fondo(self._devolver)

    def _devolver(self) -> None:
        from . import ausencia as AU
        from .config import dir_datos
        try:
            red = self.agenda.red
            if not red.disponible:
                self.cfg.ausencia_estado = "activa"          # se reintenta cuando haya red
                self.cfg.guardar()
                return
            reg = AU.Registro(dir_datos() / "traspasos.json")
            devueltos, hechos = 0, 0
            for x in reg.pendientes_de_devolver():
                suyo = next((r for r in red.agenda(x["a"]) if r.id == x["id"]), None)
                if suyo is not None and suyo.pendiente and suyo.asignado_a == x["a"]:
                    self._devueltos.add(suyo.id)
                    red.reasignar(suyo, self.cfg.usuario, self.cfg.nombre_visible, self.cfg.usuario)
                    devueltos += 1
                elif suyo is not None and not suyo.pendiente:
                    hechos += 1
                x["devuelto"] = True
            reg.guardar()
            self.decir.emit(f"¡Bienvenido de vuelta! Te devolví {devueltos} pendiente(s)"
                            + (f"; {hechos} ya los resolvió tu equipo 🙌" if hechos else "") + ".", 10)
        finally:
            self._ausencia_en_curso = False
            self.sincronizar()
    def iniciar_foco(self, minutos: int | None = None, tarea: str = "") -> None:
        minutos = max(5, min(240, int(minutos or self.cfg.foco_minutos)))
        if self.foco:
            self.terminar_foco(False, avisar=False)
        ahora = datetime.now()
        self.foco = {"inicio": ahora, "fin": ahora + timedelta(minutes=minutos), "minutos": minutos, "tarea": tarea}
        self.t_foco.start(minutos * 60_000)
        self.foco_cambio.emit(self.foco)
        self.datos_cambio.emit()

    def terminar_foco(self, completo: bool = False, avisar: bool = True) -> None:
        if not self.foco:
            return
        f, self.foco = self.foco, None
        self.t_foco.stop()
        hechos = max(0, int((min(datetime.now(), f["fin"]) - f["inicio"]).total_seconds() // 60))
        if hechos:
            self.historial.evento("foco_min", hechos)
        if completo:
            self.historial.evento("focos")
        f.update({"completo": completo, "hechos": hechos})
        if avisar:
            self.foco_cambio.emit({"fin_de": f})
        self.datos_cambio.emit()

    def _resumen_publico(self) -> dict:
        """Lo que se publica en la carpeta de red para el Tablero del equipo."""
        d = self.historial.resumen()
        d["correos_pendientes"] = len(self.correos_pendientes()) if self.cfg.puede("correo") else None
        d["correos_criticos"] = sum(1 for c in self.correos_pendientes() if c.prioridad == "critica") \
            if self.cfg.puede("correo") else None
        d["sin_respuesta"] = len(self.seguimientos)
        d["foco_min"] = self.minutos_foco_hoy()
        d["concentrado_hasta"] = self.foco["fin"].isoformat(timespec="minutes") if self.foco else ""
        from . import ausencia as AU
        d["ausente_desde"] = self.cfg.ausencia_desde if self.cfg.ausencia_estado else ""
        d["ausente_hasta"] = self.cfg.ausencia_hasta if self.cfg.ausencia_estado else ""
        d["ausente_activa"] = self.cfg.ausencia_estado == "activa"
        d["ausente_motivo"] = self.cfg.ausencia_motivo if self.cfg.ausencia_estado else ""
        d["ausencia"] = AU.resumen(self.cfg)
        d["jornada"] = {"inicio": self.cfg.jornada_inicio, "fin": self.cfg.jornada_fin, "almuerzo": self.cfg.almuerzo,
                        "almuerzo_min": self.cfg.almuerzo_min, "sabado": self.cfg.casos_sabado,
                        "domingo": self.cfg.casos_domingo, "dias": self.cfg.casos_dias}
        if self.cfg.pulso_fecha == date.today().isoformat() and self.cfg.pulso_valor:
            d["pulso"] = self.cfg.pulso_valor
        if self.reto_actual:
            from . import retos as RT
            d["reto"] = dict(RT.progreso(self.reto_actual["tipo"], self), semana=self.reto_actual["semana"],
                             tipo=self.reto_actual["tipo"])
        return d

    def minutos_foco_hoy(self) -> int:
        return int(self.historial._dia().get("foco_min", 0))

    def mis_direcciones(self) -> set:
        """Mis correos: los escritos en Configuración + los de las cuentas elegidas."""
        out = {d.strip().lower() for d in self.cfg.mis_correos if "@" in d}
        for c in self.cfg.cuentas_correo:
            for k in ("nombre", "id"):
                for d in priority._EMAIL.findall(str(c.get(k, ""))):
                    out.add(d.lower())
        return out

    def mis_nombres(self) -> list:
        """Mi nombre en tokens (para «Ávila, Paola» o «Paola Ávila» en Para/CC de Outlook)."""
        partes = priority.normalizar(self.cfg.nombre or "").split()
        return [set(partes)] if len(partes) >= 2 else []

    def _clasificar(self, correos) -> None:
        dirs, nombres = self.mis_direcciones(), self.mis_nombres()
        for c in correos:
            priority.clasificar(c, dirs, nombres, [], [], self.cfg.opcional_palabras, self.cfg.opcional_remitentes,
                                self.cfg.remitentes_clave)

    def reclasificar_correos(self) -> None:
        """Tras cambiar mis direcciones o las exoneraciones en Configuración."""
        self._clasificar(self.correos)
        for c in self.correos:
            priority.evaluar_correo(c, self.cfg.asuntos)
        self.correos = priority.ordenar_correos(self.correos)
        self._pendientes_cache = None
        self.correos_cambio.emit()
        self.datos_cambio.emit()

    def correos_opcionales(self) -> list[Correo]:
        """En copia o enviados a un grupo: importantes pero secundarios (no cuentan como pendientes)."""
        ocultos = self.pospuestos.ocultos(datetime.now())
        return [c for c in self.correos if c.id not in ocultos
                and priority.es_opcional(c, self.cfg.asuntos, self.atendidos.datos, self.cfg.copia_opcional)]

    def correos_exonerados(self) -> list[Correo]:
        return [c for c in self.correos if c.exonerado]

    def _publicar_correos(self, correos, primera: bool = False) -> None:
        self._clasificar(correos)
        from .plazos import detectar
        cache = self.__dict__.setdefault("_plazos_cache", {})
        for c in correos:
            c.compromiso = self.compromisos.datos.get(c.id, "")
            if c.id not in cache:
                p = detectar(f"{c.asunto}\n{c.cuerpo}", c.recibido)
                cache[c.id] = (p[0].isoformat(), p[1]) if p else ("", "")
            c.plazo, c.plazo_frase = cache[c.id]
            cp = self.__dict__.setdefault("_preguntas_cache", {})
            if c.id not in cp:
                from .preguntas import detectar as preguntas
                cp[c.id] = preguntas(c.cuerpo) if c.cuerpo else []
            c.preguntas = cp[c.id]
            ce = self.__dict__.setdefault("_expedientes_cache", {})
            if c.id not in ce:
                from .expedientes import detectar as expedientes
                ce[c.id] = expedientes(f"{c.asunto}\n{(c.cuerpo or '')[:3000]}")
            c.expedientes = ce[c.id]
        for c in correos:
            priority.evaluar_correo(c, self.cfg.asuntos)
        self.correos = priority.ordenar_correos(correos)
        self._pendientes_cache = None
        if not primera:
            self._procesar_convocatorias(correos)
        self.correos_cambio.emit()
        self.datos_cambio.emit()
        if primera:
            return

        hoy = date.today().isoformat()
        if self.cfg.resumen_ultimo_dia != hoy and correos:
            self.ultimo_resumen = resumir(correos, 20)
            self.cfg.resumen_ultimo_dia = hoy
            self.cfg.guardar()
            self.resumen_listo.emit(self.ultimo_resumen)
        else:
            self.ultimo_resumen = resumir(correos, 20)

    def correos_pendientes(self) -> list[Correo]:
        # memoizado: se llama muchas veces por segundo (animo, panel, avisos)
        ahora = datetime.now()
        clave = (id(self.correos), len(self.correos), self.atendidos.version, id(self.cfg.asuntos),
                 self.pospuestos.version, ahora.strftime("%Y%m%d%H%M"), self.cfg.copia_opcional)
        if self._pendientes_cache and self._pendientes_cache[0] == clave:
            return self._pendientes_cache[1]
        ocultos = self.pospuestos.ocultos(ahora)
        res = [c for c in self.correos if c.id not in ocultos
               and priority.es_pendiente(c, self.cfg.asuntos, self.atendidos.datos, self.cfg.copia_opcional)]
        self._pendientes_cache = (clave, res)
        return res

    def comprometer_correo(self, c: Correo, fecha: str | None) -> None:
        """Fecha en que me comprometo a atender el correo (None la quita)."""
        self.compromisos.poner(c.id, fecha)
        c.compromiso = fecha or ""
        priority.evaluar_correo(c, self.cfg.asuntos)
        self._pendientes_cache = None
        self.correos_cambio.emit()
        self.datos_cambio.emit()

    def comprometer(self, rec: Recordatorio, fecha: str | None) -> None:
        rec.compromiso = fecha or None
        rec.tocar(f"compromiso: {fecha}" if fecha else "sin compromiso", self.cfg.usuario)
        self.guardar(rec)
        self._cambio()

    def compromisos_proximos(self, dias: int = 0) -> list[tuple[str, object, str]]:
        """[(tipo, objeto, fecha)] con compromiso vencido o que vence en los proximos `dias`."""
        from .compromiso import a_dt
        limite = datetime.combine(date.today() + timedelta(days=dias), datetime.max.time())
        out = []
        for r in self.agenda.pendientes():
            d = a_dt(r.compromiso)
            if d and d <= limite:
                out.append(("rec", r, r.compromiso))
        for c in self.correos_pendientes() if self.cfg.puede("correo") else []:
            d = a_dt(c.compromiso)
            if d and d <= limite:
                out.append(("correo", c, c.compromiso))
        return sorted(out, key=lambda x: a_dt(x[2]))

    def _avisar_compromisos(self, ahora: datetime) -> bool:
        hoy = ahora.date().isoformat()
        from .feriados import es_habil
        if self.cfg.compromisos_ultimo == hoy or not es_habil(ahora):
            return False
        try:
            h, m = (int(x) for x in self.cfg.jornada_inicio.split(":")[:2])
        except ValueError:
            h, m = 8, 30
        if (ahora.hour, ahora.minute) < (h, m):
            return False
        self.cfg.compromisos_ultimo = hoy
        self.cfg.guardar()
        lista = self.compromisos_proximos(0)
        if lista:
            self.compromisos_hoy.emit(lista)
        return bool(lista)

    # ------------------------------------------------------------------ historial de atendidos
    def historial_atendidos(self, desde: date, hasta: date) -> list[dict]:
        """Lo atendido entre dos fechas: correos (con asunto aunque ya no se lean) y tareas terminadas."""
        out = []
        ini, fin = desde.isoformat(), (hasta + timedelta(days=1)).isoformat()
        por_id = {c.id: c for c in self.correos}
        vistos = set()
        for cid, d in self.registro.datos.items():
            if ini <= d.get("fecha", "") < fin and cid in self.atendidos:
                out.append({"tipo": "correo", "fecha": datetime.fromisoformat(d["fecha"]), "titulo": d.get("asunto", ""),
                            "detalle": d.get("remitente", ""), "cuenta": d.get("cuenta", ""), "id": cid})
                vistos.add(cid)
        for cid, dia in self.atendidos.datos.items():           # atendidos antes de existir el registro
            if cid in vistos or not dia or not (ini <= dia < fin):
                continue
            c = por_id.get(cid)
            out.append({"tipo": "correo", "fecha": datetime.fromisoformat(dia), "id": cid,
                        "titulo": c.asunto if c else "(correo ya fuera del periodo leído)",
                        "detalle": c.remitente if c else "", "cuenta": c.cuenta if c else "", "sin_hora": True})
        for r in self.agenda.mis_recordatorios():
            h = parse_iso(r.hecho_en)
            if r.estado == "hecho" and h and ini <= h.date().isoformat() < fin:
                out.append({"tipo": "tarea", "fecha": h, "titulo": r.titulo, "id": r.id,
                            "detalle": ("reunión" if r.es_reunion else NOMBRE_PRIORIDAD.get(r.prioridad, ""))
                            + (f" · comprometida {r.compromiso[8:10]}/{r.compromiso[5:7]}" if r.compromiso else "")})
        return sorted(out, key=lambda x: x["fecha"], reverse=True)

    def para_despues(self, c: Correo, hasta: datetime) -> None:
        """Esconde el correo hasta `hasta`; a esa hora vuelve como pendiente y Enaap avisa."""
        self.pospuestos.poner(c.id, hasta)
        self._pendientes_cache = None
        self.correos_cambio.emit()
        self.datos_cambio.emit()

    def _revisar_pospuestos(self, ahora: datetime) -> bool:
        ids = self.pospuestos.vencidos(ahora)
        if not ids:
            return False
        for k in ids:
            self.pospuestos.quitar(k)
        volvieron = [c for c in self.correos if c.id in ids and c.id not in self.atendidos]
        self._pendientes_cache = None
        if volvieron:
            self.correo_volvio.emit(volvieron)
        self.correos_cambio.emit()
        self.datos_cambio.emit()
        return bool(volvieron)

    def atender_correos(self, correos: list, atendido: bool = True) -> int:
        """Marca varios a la vez (una sola escritura a disco y un solo redibujo)."""
        cambian = [c for c in correos if (c.id in self.atendidos) != atendido]
        if not cambian:
            return 0
        self.atendidos.varios([c.id for c in cambian], atendido)
        self.registro.anotar(cambian, atendido)
        self._logro(len(cambian) if atendido else -len(cambian), "correos")
        if atendido and self.lector is not None and len(cambian) <= 500:
            for c in cambian:
                self._en_fondo(self.lector.marcar_leido, c.id, pool=self.pool_correo)
        self._pendientes_cache = None
        self.correos_cambio.emit()
        self._cambio()
        return len(cambian)

    def atender_correo(self, c: Correo, atendido: bool = True) -> None:
        if (c.id in self.atendidos) != atendido:
            self._logro(+1 if atendido else -1, "correos")
        (self.atendidos.add if atendido else self.atendidos.discard)(c.id)
        self.registro.anotar([c], atendido)
        if atendido and self.lector is not None:
            self._en_fondo(self.lector.marcar_leido, c.id, pool=self.pool_correo)
        self._cambio()

    # ------------------------------------------------------------------ puente con Thunderbird
    def usa_thunderbird(self) -> bool:
        try:
            from .mail import cuentas_elegidas
            return self.cfg.puede("correo") and any(c.get("cliente") == "thunderbird"
                                                    for c in cuentas_elegidas(self.cfg))
        except Exception:
            return False

    def iniciar_puente_tb(self):
        """Servidor local para el complemento de Thunderbird (marca como leido lo que atiendes)."""
        if not self.usa_thunderbird():
            return None
        try:
            from . import puente_tb
            p = puente_tb.iniciar(dir_datos())
            try:                                   # complemento viejo ya instalado: se reemplaza solo
                p.actualizar_instalados([Path(x) for x in self.perfiles_thunderbird()])
            except Exception:
                traceback.print_exc()
            return p
        except Exception:
            traceback.print_exc()
            return None

    def instalar_complemento_tb(self) -> tuple[Path | None, list]:
        """Arma el complemento y lo deja en los perfiles de Thunderbird. (xpi, perfiles)."""
        p = self.iniciar_puente_tb()
        if p is None:
            from . import puente_tb
            p = puente_tb.iniciar(dir_datos())
        perfiles = [Path(x) for x in self.perfiles_thunderbird()]
        hechos = p.instalar_en_perfiles(perfiles)
        return p.armar_complemento(), hechos

    def abrir_correo(self, c: Correo) -> None:
        if self.lector is not None:
            self._en_fondo(self.lector.abrir, c.id, pool=self.pool_correo)

    def recordatorio_desde_correo(self, c: Correo, minutos: int = 60) -> Recordatorio:
        destinos = ["local"] + (["red"] if self.cfg.carpeta_red else [])
        return self.crear(f"Responder: {c.asunto}", destinos,
                          detalle=f"De: {c.remitente}\nRecibido: {c.recibido:%d/%m %H:%M}\n{c.motivo}",
                          fecha=(datetime.now() + timedelta(minutes=minutos)).replace(
                              second=0, microsecond=0).isoformat(),
                          prioridad=c.prioridad if c.prioridad != "baja" else "media",
                          origen="correo", correo_id=c.id)

    def _procesar_convocatorias(self, correos: list[Correo]) -> None:
        destino = self.cfg.permisos.get("convocatorias_a")
        if not destino:
            return
        nuevas = 0
        para_google: list[Recordatorio] = []
        for c in correos:
            conv = c.convocatoria
            if not conv or conv.get("metodo") == "CANCEL":
                continue
            uid = conv.get("uid") or c.id
            if uid in self.convocatorias or conv["fin"] < datetime.now():
                continue
            api = destino == "google" and getattr(self.google, "modo", "") == "api" and self.google.conectado()
            destinos = ["local"] + (["google"] if api else [])
            rec = self.agenda.nuevo(
                conv.get("titulo") or c.asunto, ["local"], publicar=False,
                detalle=f"Convocatoria de {conv.get('organizador') or c.remitente}\n"
                        f"Lugar: {conv.get('lugar', '')}",
                fecha=(conv["inicio"] - timedelta(minutes=10)).isoformat(),
                fin=conv["fin"].isoformat(), inicio=conv["inicio"].isoformat(),
                lugar=conv.get("lugar", ""), prioridad="alta",
                origen="convocatoria", correo_id=c.id, ical_uid=uid)
            if "google" in destinos:
                try:
                    rec.enlaces["google"] = self.google.importar_convocatoria(conv, rec.id)
                    rec.destinos = destinos
                    self.agenda.guardar_local(rec)
                except Exception as e:
                    self.error.emit(f"No pude enlazar la convocatoria a Google: {e}")
            elif destino == "google" and self.google is not None:
                para_google.append(rec)
            self.convocatorias.add(uid)
            nuevas += 1
        if para_google:            # sin conexion a la API: ofrecer agregarlas con un clic
            self.sugerir_google.emit(para_google)
        elif nuevas:
            donde = "tu Google Calendar" if destino == "google" and self.google else "tu agenda local"
            self.decir.emit(f"Agendé {nuevas} convocatoria(s) nueva(s) en {donde} 📅", 8)

    # ------------------------------------------------------------------ google
    @property
    def google_modo(self) -> str:
        return getattr(self.google, "modo", "") if self.google is not None else ""

    def conectar_google(self) -> bool:
        """Inicia el permiso de Google en un hilo PROPIO: no espera detras de la
        sincronizacion de red ni congela la interfaz. Emite `google_url` con la
        pagina de permisos y luego `google_conectado` con el resultado."""
        if self.google_modo != "api":
            return False
        if getattr(self, "_conectando", False):
            if getattr(self, "_url_google", ""):
                self.google_url.emit(self._url_google)      # ya en curso: reabrir
            return True
        self._conectando, self._url_google = True, ""

        def al_url(url):
            self._url_google = url
            self.google_url.emit(url)

        def tarea():
            try:
                self.google.conectar(al_url=al_url)
                self.google_conectado.emit(True, "")
            except Exception as e:
                traceback.print_exc()
                self.google_conectado.emit(False, f"{type(e).__name__}: {e}")
            finally:
                self._conectando = False
        threading.Thread(target=tarea, name="enaap-google", daemon=True).start()
        return True

    def refrescar_agenda_google(self) -> None:
        """Trae (en segundo plano) los eventos de Google Calendar de -7 a +60 dias."""
        g = self.google
        if self.google_modo != "api" or not g.conectado():
            return

        def tarea():
            try:
                hoy = datetime.now()
                self.eventos_google = g.eventos(hoy - timedelta(days=7), hoy + timedelta(days=60))
                self.eventos_google_error = ""
                self._fuentes_ok.add("google")
                self._diag("Google Calendar", True, f"{len(self.eventos_google)} eventos")
            except PermissionError as e:            # permiso vencido o revocado: avisar una vez
                self._fuentes_ok.discard("google")
                self.eventos_google_error = "permiso vencido: vuelve a conectar"
                self._diag("Google Calendar", False, "Permiso vencido: vuelve a conectar Google")
                self.decir.emit(str(e), 15)
            except Exception as e:
                self._fuentes_ok.discard("google")
                self.eventos_google_error = str(e)
                self._diag("Google Calendar", False, exc=e)
            self.agenda_google_cambio.emit()
        threading.Thread(target=tarea, name="enaap-agenda", daemon=True).start()

    def refrescar_agendas_externas(self) -> None:
        self.refrescar_agenda_google()
        self.refrescar_agenda_thunderbird()
        self.refrescar_agenda_outlook()

    def refrescar_agenda_outlook(self) -> None:
        cal = self.outlook_cal
        if cal is None:
            return

        def tarea():
            try:
                hoy = datetime.now()
                self.eventos_outlook = cal.eventos(hoy - timedelta(days=7), hoy + timedelta(days=60))
                self._fuentes_ok.add("outlook")
                self._diag("Outlook", True, f"{len(self.eventos_outlook)} eventos")
            except Exception as e:
                self._fuentes_ok.discard("outlook")
                self._diag("Outlook", False, exc=e)
            self.agenda_google_cambio.emit()
        self._en_fondo(tarea, pool=self.pool_correo)       # COM de Outlook en su hilo

    def destinos_disponibles(self) -> list[str]:
        """Destinos que tienen sentido en este equipo (perfil + programas presentes)."""
        out = []
        for d in self.cfg.permisos["destinos"]:
            if d == "outlook" and self.outlook_cal is None:
                continue
            if d == "thunderbird" and not self.perfiles_thunderbird():
                continue
            if d == "red" and not self.cfg.carpeta_red:
                continue
            out.append(d)
        return out

    # ------------------------------------------------------------------ thunderbird (calendario)
    def perfiles_thunderbird(self) -> list:
        """Perfiles de Thunderbird conocidos (cacheado 2 min: recorre carpetas del disco)."""
        import time as _t
        clave = (tuple(sorted(str(c.get("perfil")) for c in self.cfg.cuentas_correo)),
                 tuple(self.cfg.thunderbird_rutas))
        previo = getattr(self, "_perfiles_tb", None)
        if previo and previo[0] == clave and _t.monotonic() - previo[1] < 120:
            return previo[2]
        res = self._buscar_perfiles_thunderbird()
        self._perfiles_tb = (clave, _t.monotonic(), res)
        return res

    def _buscar_perfiles_thunderbird(self) -> list:
        """Perfiles de Thunderbird conocidos: los de las cuentas elegidas, los elegidos a
        mano y los de las ubicaciones habituales."""
        from pathlib import Path
        from .mail.thunderbird import perfiles_en, perfiles_thunderbird
        perfiles = []
        for c in self.cfg.cuentas_correo:
            if c.get("cliente") == "thunderbird" and c.get("perfil"):
                perfiles.append(Path(c["perfil"]))
        for r in self.cfg.thunderbird_rutas:
            try:
                perfiles += perfiles_en(Path(r))
            except OSError:
                continue
        try:
            perfiles += perfiles_thunderbird(self.cfg.thunderbird_rutas)
        except OSError:
            pass
        vistos, out = set(), []
        for p in perfiles:
            k = str(p).lower()
            if k not in vistos and (p / "calendar-data").is_dir():
                vistos.add(k)
                out.append(p)
        return out

    def refrescar_agenda_thunderbird(self) -> None:
        if not self.cfg.agenda_thunderbird:
            self.eventos_thunderbird = []
            return

        def tarea():
            from .calendario_tb import leer_eventos
            try:
                hoy = datetime.now()
                perfiles = self.perfiles_thunderbird()
                self.eventos_thunderbird = leer_eventos(perfiles, hoy - timedelta(days=7), hoy + timedelta(days=60))
                self.eventos_thunderbird_error = ""
                # una lectura vacia solo vale si se encontro el calendario (perfil movido = no borrar nada)
                if perfiles:
                    self._fuentes_ok.add("thunderbird")
                    self._diag("Agenda de Thunderbird", True, f"{len(self.eventos_thunderbird)} eventos")
                else:
                    self._fuentes_ok.discard("thunderbird")
                    self._diag("Agenda de Thunderbird", False, "No encontré el perfil de Thunderbird con calendario")
            except Exception as e:
                self._fuentes_ok.discard("thunderbird")
                self._diag("Agenda de Thunderbird", False, exc=e)
                self.eventos_thunderbird_error = str(e)
            self.agenda_google_cambio.emit()
        threading.Thread(target=tarea, name="enaap-agenda-tb", daemon=True).start()

    def enviar_a_thunderbird(self, rec: Recordatorio) -> None:
        """Agrega Thunderbird como destino de un recordatorio ya creado."""
        uid = self._importar_en_thunderbird(rec)
        rec.enlaces["thunderbird"] = uid
        if "thunderbird" not in rec.destinos:
            rec.destinos.append("thunderbird")
        self.agenda.guardar_local(rec)
        self.datos_cambio.emit()

    def ruta_calendario_tb(self):
        from .config import dir_datos
        carpeta = dir_datos() / "ics"
        carpeta.mkdir(exist_ok=True)
        return carpeta / "enaap_calendario.ics"

    def _actualizar_calendario_tb(self) -> bool:
        """Reescribe el calendario que Thunderbird lee (solo si cambio). True si hay eventos para Thunderbird."""
        from .calendario_tb import ics_calendario
        eventos = []
        for r in self.agenda.mis_recordatorios():
            if "thunderbird" not in r.destinos or not r.pendiente or r.estado == "reasignado":
                continue
            ini = r.inicio_dt or r.dt
            if not ini:
                continue
            fin = r.fin_dt or ini + timedelta(minutes=60 if r.es_reunion else 30)
            eventos.append({"uid": f"{r.id}@agente-enaap", "titulo": r.titulo, "inicio": ini, "fin": fin,
                            "lugar": r.lugar, "detalle": r.detalle, "actualizado": parse_iso(r.actualizado)})
        ruta = self.ruta_calendario_tb()
        texto = ics_calendario(sorted(eventos, key=lambda e: e["inicio"]))
        try:
            previo = ruta.read_text(encoding="utf-8") if ruta.exists() else ""
        except OSError:
            previo = ""
        if texto != previo:
            from .archivos import escribir_texto
            escribir_texto(ruta, texto)
        return bool(eventos)

    def _preparar_calendario_tb(self) -> None:
        """Al abrir: si hay eventos para Thunderbird, deja el calendario al dia y la suscripcion puesta."""
        if any("thunderbird" in r.destinos for r in self.agenda.mis_recordatorios()):
            self._actualizar_calendario_tb()
            self.suscribir_thunderbird()

    def suscribir_thunderbird(self) -> str:
        """Registra el calendario «Agente Enaap» en los perfiles de Thunderbird.
        Devuelve "ya" (ya lo muestra), "reiniciar" (se vera al volver a abrir Thunderbird) o "sin_perfil"."""
        from .calendario_tb import suscribir, suscrito
        perfiles = self.perfiles_thunderbird()
        if not perfiles:
            return "sin_perfil"
        ruta = self.ruta_calendario_tb()
        if not ruta.exists():
            self._actualizar_calendario_tb()
        pendientes = []
        for p in perfiles:
            suscribir(p, ruta)                         # idempotente: deja el bloque en user.js
            if not suscrito(p):
                pendientes.append(p)
        return "reiniciar" if pendientes else "ya"

    def _importar_en_thunderbird(self, rec: Recordatorio) -> str:
        """El evento va al calendario «Agente Enaap» que Thunderbird lee solo (sin asistente de
        importacion). La primera vez hay que volver a abrir Thunderbird. Devuelve el UID usado."""
        if "thunderbird" not in rec.destinos:
            rec.destinos.append("thunderbird")
        self.agenda.guardar_local(rec)
        self._actualizar_calendario_tb()
        estado = self.suscribir_thunderbird()
        if estado == "sin_perfil":
            raise FileNotFoundError("No encontré el perfil de Thunderbird: elígelo en Configuración → Correo")
        if estado == "reiniciar" and not getattr(self, "_aviso_tb_reinicio", False):
            self._aviso_tb_reinicio = True
            from .calendario_tb import thunderbird_abierto
            self.decir.emit("Listo: agregué el calendario «Agente Enaap» a Thunderbird. "
                            + ("Ciérralo y vuelve a abrirlo una vez para verlo; desde ahí tus reuniones "
                               "aparecen solas." if thunderbird_abierto() else
                               "Lo verás la próxima vez que abras Thunderbird; desde ahí tus reuniones aparecen solas."),
                            12)
        return f"{rec.id}@agente-enaap"

    # ------------------------------------------------------------------ avisos de eventos externos
    def _lapidas(self) -> dict:
        try:
            return self.agenda.local.lapidas()
        except AttributeError:
            return {}

    def _externos_crudos(self) -> list[dict]:
        """Eventos de Google, Outlook y Thunderbird que no son copia de un recordatorio de Enaap."""
        mios = self.agenda.mis_recordatorios()
        propios = {r.id for r in mios}
        # una convocatoria importada del correo tapa SOLO su dia: una reunion diaria comparte el mismo
        # identificador en todas sus fechas (antes desaparecia la serie entera)
        uids = {(r.ical_uid.lower(), f"{r.inicio_dt:%Y%m%d}") for r in mios
                if r.ical_uid and not r.externo and r.inicio_dt}
        de_outlook = {r.enlaces.get("outlook") for r in mios if r.enlaces.get("outlook")}
        de_google = {r.enlaces.get("google") for r in mios if isinstance(r.enlaces.get("google"), str)}
        from .espejo import Bloqueo
        borrado = Bloqueo(self._lapidas(), datetime.now())
        out = []
        for ev in self.eventos_google + self.eventos_outlook + self.eventos_thunderbird:
            uid = ev.get("uid", "") or ""
            if borrado.copia_borrada(ev):                # copia de algo ya borrado que tarda en irse
                continue
            if ev.get("enaap_id") in propios or (uid and (uid.lower(), f"{ev['inicio']:%Y%m%d}") in uids) \
                    or uid.split("@")[0] in propios or ev.get("entry_id") in de_outlook \
                    or uid.split("@")[0] in de_google:          # copia de Enaap en Google vista desde Thunderbird
                continue
            out.append(ev)
        return out

    def eventos_externos(self) -> list[dict]:
        """Eventos externos que NO estan ya en Enaap (ni como copia ni como espejo sincronizado)."""
        from .espejo import clave, clave_tiempo, es_copia_atendida, uid_dia
        mios = self.agenda.mis_recordatorios()
        espejos = {r.externo.get("clave") for r in mios if r.externo}
        uids = {u for u in (uid_dia(r) for r in mios if r.externo) if u}
        en_enaap = {clave_tiempo(r.titulo, r.inicio_dt) for r in mios if r.inicio_dt and r.estado != "reasignado"}
        out, vistos = [], set()
        from .espejo import Bloqueo
        bloq = Bloqueo(self._lapidas(), datetime.now())
        for ev in self._externos_crudos():
            if clave(ev) in espejos or es_copia_atendida(ev.get("titulo", "")) or uid_dia(ev) in uids or bloq(ev):
                continue
            ct = clave_tiempo(ev["titulo"], ev["inicio"])
            if ct in en_enaap or ct in vistos:      # copia de algo de Enaap, o el mismo evento en dos calendarios
                continue
            vistos.add(ct)
            out.append(ev)
        return out

    # ------------------------------------------------------------------ sincronizar agendas (espejos)
    def _espejar_externos(self) -> None:
        """Pasa a Enaap los eventos de Outlook/Google/Thunderbird (y los mantiene al dia)."""
        if not getattr(self.cfg, "sincronizar_agendas", True) or getattr(self, "_espejando", False):
            return
        self._espejando = True
        try:
            from . import espejo as E
            ahora = datetime.now()
            mios = self.agenda.mis_recordatorios()
            crudos = self._externos_crudos()
            sobran = E.duplicados(mios, {E.clave(ev) for ev in crudos})   # repetidos: se deja uno
            for rec in sobran:
                self.eliminar(rec, por_usuario=False)
            # solo se descarta lo que falta en una fuente cuya ULTIMA lectura salio bien (un error, un
            # permiso vencido o un perfil movido sacan la fuente de _fuentes_ok: no se borra nada)
            ok = set(self._fuentes_ok)
            cambios = len(sobran)
            fuera = {r.id for r in sobran}
            for _ in range(2):           # 2da vuelta: lo descartado ya no tapa al evento vigente
                vivos = [r for r in mios if r.id not in fuera]
                espejos = [r for r in vivos if r.externo]
                propios = {E.clave_tiempo(r.titulo, r.inicio_dt) for r in vivos
                           if r.inicio_dt and r.estado != "reasignado"}
                bloq = E.Bloqueo(self._lapidas(), ahora)
                p = E.plan(crudos, espejos, propios, ahora, self.cfg.dias_sincronizar, ok, bloqueado=bloq)
                if not p["descartar"]:
                    break
                for rec in p["descartar"]:          # lo borraron o cancelaron en su calendario
                    self.eliminar(rec, por_usuario=False)
                    fuera.add(rec.id)
                    cambios += 1
            for ev in p["crear"]:
                self.espejar(ev)
                cambios += 1
            for rec, ev in p["actualizar"]:
                movida = rec.inicio_dt != ev["inicio"]
                E.aplicar_evento(rec, ev, self.cfg.aviso_externos_min)
                if movida:
                    rec.notificado = False
                rec.tocar(f"actualizado desde {E.NOMBRE.get(rec.externo.get('fuente'), 'otro calendario')}",
                          self.cfg.usuario)
                self.agenda.guardar_local(rec)
                self._publicar(rec)
                cambios += 1
            # las reuniones que ya terminaron quedan atendidas solas (sin sumar a la racha)
            for rec in espejos:
                fin = rec.fin_dt or (rec.inicio_dt + timedelta(hours=1) if rec.inicio_dt else None)
                if rec.pendiente and fin and fin < ahora - timedelta(hours=1):
                    self.agenda.completar(rec, True, publicar=False)
                    self._publicar(rec)
                    cambios += 1
            if cambios:
                self._actualizar_calendario_tb()
                self._cambio()
            self._diag("Sincronizar agendas", True, f"{len(crudos)} eventos externos · {cambios} cambios"
                       + ("" if ok else " · sin calendarios leídos bien todavía"))
        except Exception as e:
            self._diag("Sincronizar agendas", False, exc=e)
        finally:
            self._espejando = False

    def espejar(self, ev: dict, publicar: bool = True) -> Recordatorio:
        """Crea en Enaap el espejo de un evento externo (enlazado a su original)."""
        from . import espejo as E
        fuente = ev.get("fuente") or "google"
        disponibles = [d for d in self.destinos_disponibles()
                       if d != "google" or (self.google_modo == "api" and self.google and self.google.conectado())]
        destinos = E.destinos_para(fuente, disponibles, self.cfg.copiar_a_calendarios) if publicar else ["local"]
        rec = self.agenda.nuevo(ev.get("titulo") or "(Reunión)", destinos, publicar=False, prioridad="alta",
                                origen="sincronizado", detalle=f"De {E.NOMBRE.get(fuente, fuente)}"
                                + (f" · {ev['calendario']}" if ev.get("calendario") else ""))
        E.aplicar_evento(rec, ev, self.cfg.aviso_externos_min)
        rec.externo = {"fuente": fuente, "clave": E.clave(ev), "id": ev.get("id", ""), "uid": ev.get("uid", ""),
                       "calendario": ev.get("calendario", "")}
        rec.ical_uid = ev.get("uid", "")
        if ev["id"] in self.externos_avisados:          # ya se aviso antes de sincronizar
            rec.notificado = True
        self.agenda.guardar_local(rec)
        if publicar:
            self._publicar(rec)
        return rec

    def atender_externo(self, ev: dict) -> Recordatorio:
        """«Hecho» sobre un evento de Outlook/Google/Thunderbird: queda atendido y no se vuelve a recordar."""
        rec = self.espejar(ev, publicar=False)
        self.externos_avisados.add(ev["id"])
        self.agenda.completar(rec, True, publicar=False)
        self._cambio()
        return rec

    def _avisar_evento_externo(self, ahora: datetime) -> bool:
        if not self.cfg.avisar_externos:
            return False
        margen = timedelta(minutes=max(0, self.cfg.aviso_externos_min))
        for ev in self.eventos_externos():
            if ev.get("todo_el_dia") or ev["id"] in self.externos_avisados:
                continue
            if ev["inicio"] - margen <= ahora < ev["inicio"] + timedelta(minutes=5):
                self.externos_avisados.add(ev["id"])
                fuente = {"thunderbird": f"Thunderbird · {ev.get('calendario', '')}",
                          "outlook": "Outlook"}.get(ev.get("fuente"), "Google Calendar")
                aviso = Recordatorio(ev["titulo"], detalle=f"Evento de {fuente}", prioridad="alta",
                                     fecha=(ev["inicio"] - margen).isoformat(), inicio=ev["inicio"].isoformat(),
                                     fin=ev["fin"].isoformat() if ev.get("fin") else None,
                                     lugar=ev.get("lugar", ""), origen="externo", id=ev["id"])
                self.recordar.emit(aviso)
                return True
        return False

    def nueva_reunion(self, titulo: str, inicio: datetime, fin: datetime, aviso_min: int,
                      destinos, lugar: str = "", detalle: str = "", prioridad: str = "alta",
                      repetir: str = "", proyecto: str = "") -> Recordatorio:
        """Reunion / sesion: avisa `aviso_min` antes de `inicio`. Destinos: local, red,
        google y/o thunderbird (este ultimo se importa con un clic en Thunderbird)."""
        return self.crear(titulo, list(destinos) or ["local"], detalle=detalle, lugar=lugar,
                          prioridad=prioridad,
                          fecha=(inicio - timedelta(minutes=aviso_min)).replace(second=0, microsecond=0).isoformat(),
                          inicio=inicio.replace(second=0, microsecond=0).isoformat(),
                          fin=fin.replace(second=0, microsecond=0).isoformat(), repetir=repetir, proyecto=proyecto)

    def abrir_en_google(self, recs: list[Recordatorio]) -> None:
        from .gcal import MARCA_NAVEGADOR, enlace_de_recordatorio
        import webbrowser
        for r in recs[:5]:
            webbrowser.open(enlace_de_recordatorio(r))
            if not r.enlaces.get("google"):
                r.enlaces["google"] = MARCA_NAVEGADOR
                if "google" not in r.destinos:
                    r.destinos.append("google")
                self.agenda.guardar_local(r)
        self.datos_cambio.emit()

    # ------------------------------------------------------------------ animo
    # ------------------------------------------------------------------ racha
    def _logro(self, delta: int, tipo: str) -> None:
        h = self.historial
        antes_hoy, antes_racha = h.logros(), h.racha()
        h.evento(tipo, delta)
        if delta > 0 and antes_hoy < h.meta <= h.logros():
            r = h.racha()
            self.racha_evento.emit("meta", f"¡Meta del día cumplida! ({h.logros()}/{h.meta}) · "
                                           f"Racha de {r} día{'s' if r != 1 else ''} 🔥")
            for n, icono, texto, _ in h.medallas():
                if antes_racha < n <= r:
                    self.racha_evento.emit("medalla", f"{icono} ¡Nueva medalla: {texto} seguidos!")
        self.sincronizar()                     # publica el avance para el tablero del equipo

    def revisar_racha(self) -> None:
        """Aviso de la tarde: si la meta del dia no esta cumplida, cuanto falta."""
        ahora = datetime.now()
        h = self.historial
        clave = date.today().isoformat()
        if ahora.hour < 17 or (h.fines_libres and ahora.weekday() >= 5) or self._aviso_racha == clave:
            return
        falta = h.meta - h.logros()
        if falta > 0 and self.recordatorios():
            self._aviso_racha = clave
            r = h.racha()
            txt = (f"Te falta{'n' if falta > 1 else ''} {falta} para cumplir la meta de hoy"
                   + (f" y mantener tu racha de {r} día{'s' if r != 1 else ''} 🔥" if r else "") + ".")
            self.racha_evento.emit("aviso", txt)

    def recalcular_animo(self) -> mood.Animo:
        pend = [r for r in self.recordatorios() if r.pendiente]
        corr = self.correos_pendientes()
        self.historial.foto(len(pend) + len(corr), sum(1 for r in pend if r.vencido),
                            sum(1 for r in pend if r.prioridad == "critica") +
                            sum(1 for c in corr if c.prioridad == "critica"))
        a = mood.calcular(self.recordatorios(), self.correos_pendientes())
        self.animo_cambio.emit(a)
        return a

    def _cambio(self) -> None:
        self.recalcular_animo()
        try:                                      # el calendario de Thunderbird refleja ediciones y tareas hechas
            if self.cfg.agenda_thunderbird and self.ruta_calendario_tb().exists():
                self._actualizar_calendario_tb()
        except OSError:
            pass
        self.datos_cambio.emit()

    # ------------------------------------------------------------------ util
    @property
    def es_agente(self) -> bool:
        return self.cfg.perfil == PERFIL_AGENTE

    def marca_tiempo(self) -> str:
        return ahora_iso()
