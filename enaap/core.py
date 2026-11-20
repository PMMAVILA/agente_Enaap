"""
Nucleo del agente: une configuracion, agenda, correo, Google y temporizadores.
Emite señales Qt que consumen el avatar (overlay) y el panel.

El trabajo lento (Outlook COM, red SMB, Google) corre en UN hilo de fondo
(ThreadPoolExecutor de 1 worker), para que los objetos COM queden siempre en el
mismo hilo y la interfaz nunca se congele.
"""

from __future__ import annotations

import json
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from . import mood, priority
from .config import Config, PERFIL_AGENTE, dir_datos
from .mail import crear_lector
from .models import Correo, Recordatorio, ahora_iso, parse_iso
from .storage import Agenda
from .summary import resumir


class _Persistente:
    """Conjunto de ids persistido en disco (correos atendidos, convocatorias importadas)."""

    def __init__(self, nombre: str):
        self.ruta = dir_datos() / nombre
        try:
            self.datos = set(json.loads(self.ruta.read_text(encoding="utf-8")))
        except Exception:
            self.datos = set()

    def __contains__(self, k):
        return k in self.datos

    def add(self, k):
        self.datos.add(k)
        self.ruta.write_text(json.dumps(sorted(self.datos)[-5000:]), encoding="utf-8")

    def discard(self, k):
        self.datos.discard(k)
        self.ruta.write_text(json.dumps(sorted(self.datos)), encoding="utf-8")


class Nucleo(QObject):
    recordar = Signal(object)              # Recordatorio que vence ahora
    decir = Signal(str, int)               # texto para el globo, segundos
    animo_cambio = Signal(object)          # mood.Animo
    datos_cambio = Signal()                # refrescar panel
    correos_cambio = Signal()
    resumen_listo = Signal(object)         # dict de summary.resumir
    asignados = Signal(list)               # recordatorios que me reasignaron
    error = Signal(str)

    def __init__(self, cfg: Config):
        super().__init__()
        self.cfg = cfg
        self.lock = threading.RLock()
        self.google = None
        self.agenda = Agenda(cfg)
        self.lector = None
        self.correos: list[Correo] = []
        self.atendidos = _Persistente("correos_atendidos.json")
        self.convocatorias = _Persistente("convocatorias_importadas.json")
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="enaap")
        self.ultimo_resumen: Optional[dict] = None
        self._ultimo_aviso_correo = datetime.min
        self.aplicar_config(cfg)

        self.t_recordatorios = QTimer(self, interval=20_000, timeout=self.revisar_recordatorios)
        self.t_red = QTimer(self, interval=60_000, timeout=self.sincronizar)
        self.t_correo = QTimer(self, timeout=self.revisar_correo)

    # ------------------------------------------------------------------ config
    def aplicar_config(self, cfg: Config) -> None:
        self.cfg = cfg
        self.agenda.reconfigurar(cfg)
        self.google = None
        if cfg.puede("google") and cfg.google_credenciales:
            from .gcal import GoogleCalendar
            self.google = GoogleCalendar(cfg.google_credenciales, cfg.google_calendario)
        self.agenda.google = self.google
        self.lector = None
        self.correos = [] if not cfg.puede("correo") else self.correos

    def iniciar(self) -> None:
        self.t_recordatorios.start()
        self.t_red.start()
        if self.cfg.puede("correo"):
            self.t_correo.start(max(1, self.cfg.minutos_revision_correo) * 60_000)
            QTimer.singleShot(1500, self.revisar_correo)
        QTimer.singleShot(800, self.sincronizar)
        QTimer.singleShot(400, self.recalcular_animo)
        QTimer.singleShot(3000, self.revisar_recordatorios)

    def detener(self) -> None:
        for t in (self.t_recordatorios, self.t_red, self.t_correo):
            t.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)

    def _en_fondo(self, fn, *a):
        def envoltura():
            try:
                fn(*a)
            except Exception as e:      # nunca tumbar el hilo
                traceback.print_exc()
                self.error.emit(str(e))
        self.pool.submit(envoltura)

    # ------------------------------------------------------------------ recordatorios
    def recordatorios(self) -> list[Recordatorio]:
        with self.lock:
            return priority.ordenar_recordatorios(
                [r for r in self.agenda.mis_recordatorios() if r.estado != "reasignado"])

    def crear(self, titulo: str, destinos, **kw) -> Recordatorio:
        with self.lock:
            rec = self.agenda.nuevo(titulo, destinos, **kw)
        self._avisar_errores()
        self._cambio()
        return rec

    def guardar(self, rec: Recordatorio) -> None:
        with self.lock:
            rec.tocar("editado", self.cfg.usuario)
            self.agenda.guardar(rec)
        self._avisar_errores()
        self._cambio()

    def completar(self, rec: Recordatorio, hecho: bool = True) -> None:
        with self.lock:
            self.agenda.completar(rec, hecho)
        self._avisar_errores()
        self._cambio()

    def eliminar(self, rec: Recordatorio) -> None:
        with self.lock:
            self.agenda.eliminar(rec)
        self._cambio()

    def posponer(self, rec: Recordatorio, minutos: int = 10) -> None:
        with self.lock:
            rec.pospuesto_hasta = (datetime.now() + timedelta(minutes=minutos)).replace(
                microsecond=0).isoformat()
            rec.notificado = False
            rec.tocar(f"pospuesto {minutos} min", self.cfg.usuario)
            self.agenda.local.upsert(rec)
        self._cambio()

    def revisar_recordatorios(self) -> None:
        ahora = datetime.now()
        with self.lock:
            for r in self.agenda.pendientes():
                cuando = parse_iso(r.pospuesto_hasta) or r.dt
                if cuando and cuando <= ahora and not r.notificado:
                    r.notificado = True
                    self.agenda.local.upsert(r)
                    self.recordar.emit(r)
                    self.recalcular_animo()
                    return          # uno a la vez; el resto en el siguiente ciclo
        # recordatorio periodico de correos criticos sin atender
        crit = [c for c in self.correos_pendientes() if c.prioridad in ("critica", "alta")]
        if crit and ahora - self._ultimo_aviso_correo > timedelta(minutes=30):
            self._ultimo_aviso_correo = ahora
            lista = "\n".join(f"• {c.asunto[:60]}" for c in crit[:3])
            self.decir.emit(f"Tienes {len(crit)} correo(s) importantes sin atender:\n{lista}", 14)
        self.recalcular_animo()

    # ------------------------------------------------------------------ red
    def sincronizar(self) -> None:
        if self.cfg.carpeta_red:
            self._en_fondo(self._sincronizar)

    def _sincronizar(self) -> None:
        with self.lock:
            llegados = self.agenda.sincronizar()
        if llegados:
            self.asignados.emit(llegados)
        self.datos_cambio.emit()

    def reasignar(self, rec: Recordatorio, a_usuario: str, a_nombre: str) -> None:
        with self.lock:
            self.agenda.reasignar(rec, a_usuario, a_nombre)
        self._cambio()

    def asignar_nuevo(self, a_usuario: str, a_nombre: str, titulo: str, **kw) -> Recordatorio:
        """Ejecutivo/Supervisor crea una tarea directamente en la agenda de otro usuario."""
        rec = Recordatorio(titulo=titulo, creado_por=self.cfg.usuario,
                           creado_por_nombre=self.cfg.nombre_visible, asignado_a=a_usuario,
                           asignado_a_nombre=a_nombre, destinos=["red"], origen="reasignacion", **kw)
        rec.tocar(f"asignado por {self.cfg.nombre_visible}", self.cfg.usuario)
        with self.lock:
            self.agenda.red.upsert(rec)
        self._cambio()
        return rec

    # ------------------------------------------------------------------ correo
    def revisar_correo(self) -> None:
        if self.cfg.puede("correo") and self.cfg.cliente_correo != "ninguno":
            self._en_fondo(self._revisar_correo)

    def _revisar_correo(self) -> None:
        if self.lector is None:
            self.lector = crear_lector(self.cfg)
        if self.lector is None:
            return
        correos = self.lector.ultimos(60)
        for c in correos:
            priority.evaluar_correo(c, self.cfg.asuntos)
        self.correos = priority.ordenar_correos(correos)
        self._procesar_convocatorias(correos)
        self.correos_cambio.emit()
        self.datos_cambio.emit()

        hoy = date.today().isoformat()
        if self.cfg.resumen_ultimo_dia != hoy and correos:
            self.ultimo_resumen = resumir(correos, 20)
            self.cfg.resumen_ultimo_dia = hoy
            self.cfg.guardar()
            self.resumen_listo.emit(self.ultimo_resumen)
        else:
            self.ultimo_resumen = resumir(correos, 20)

    def correos_pendientes(self) -> list[Correo]:
        return [c for c in self.correos
                if priority.es_pendiente(c, self.cfg.asuntos, self.atendidos.datos)]

    def atender_correo(self, c: Correo, atendido: bool = True) -> None:
        (self.atendidos.add if atendido else self.atendidos.discard)(c.id)
        if atendido and self.lector is not None:
            self._en_fondo(self.lector.marcar_leido, c.id)
        self._cambio()

    def abrir_correo(self, c: Correo) -> None:
        if self.lector is not None:
            self._en_fondo(self.lector.abrir, c.id)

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
        for c in correos:
            conv = c.convocatoria
            if not conv or conv.get("metodo") == "CANCEL":
                continue
            uid = conv.get("uid") or c.id
            if uid in self.convocatorias or conv["fin"] < datetime.now():
                continue
            destinos = ["local"] + (["google"] if destino == "google" and self.google else [])
            with self.lock:
                rec = self.agenda.nuevo(
                    conv.get("titulo") or c.asunto, ["local"],
                    detalle=f"Convocatoria de {conv.get('organizador') or c.remitente}\n"
                            f"Lugar: {conv.get('lugar', '')}",
                    fecha=(conv["inicio"] - timedelta(minutes=10)).isoformat(),
                    fin=conv["fin"].isoformat(), prioridad="alta",
                    origen="convocatoria", correo_id=c.id, ical_uid=uid)
                if "google" in destinos:
                    try:
                        rec.enlaces["google"] = self.google.importar_convocatoria(conv, rec.id)
                        rec.destinos = destinos
                        self.agenda.local.upsert(rec)
                    except Exception as e:
                        self.error.emit(f"No pude enlazar la convocatoria a Google: {e}")
            self.convocatorias.add(uid)
            nuevas += 1
        if nuevas:
            donde = "tu Google Calendar" if destino == "google" and self.google else "tu agenda local"
            self.decir.emit(f"Agendé {nuevas} convocatoria(s) nueva(s) en {donde} 📅", 8)

    # ------------------------------------------------------------------ animo
    def recalcular_animo(self) -> mood.Animo:
        a = mood.calcular(self.recordatorios(), self.correos_pendientes())
        self.animo_cambio.emit(a)
        return a

    def _cambio(self) -> None:
        self.recalcular_animo()
        self.datos_cambio.emit()

    def _avisar_errores(self) -> None:
        if self.agenda.errores:
            self.error.emit("; ".join(self.agenda.errores))

    # ------------------------------------------------------------------ util
    @property
    def es_agente(self) -> bool:
        return self.cfg.perfil == PERFIL_AGENTE

    def marca_tiempo(self) -> str:
        return ahora_iso()
