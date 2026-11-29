"""Modelos de datos: recordatorios/tareas y correos."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Optional

PRIORIDADES = ("critica", "alta", "media", "baja")
NOMBRE_PRIORIDAD = {"critica": "Crítica", "alta": "Alta", "media": "Media", "baja": "Baja"}
PESO_PRIORIDAD = {"critica": 4, "alta": 3, "media": 2, "baja": 1}

ESTADO_PENDIENTE = "pendiente"
ESTADO_HECHO = "hecho"
ESTADO_REASIGNADO = "reasignado"


def ahora_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def parse_iso(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s)
        return d.replace(tzinfo=None) if d.tzinfo else d
    except ValueError:
        return None


@dataclass
class Recordatorio:
    titulo: str
    detalle: str = ""
    fecha: Optional[str] = None            # ISO local; None = sin hora (solo checklist)
    fin: Optional[str] = None              # fin de la reunion / sesion
    inicio: Optional[str] = None           # inicio real de la reunion (fecha = momento del aviso)
    lugar: str = ""
    prioridad: str = "media"
    estado: str = ESTADO_PENDIENTE
    creado_por: str = ""                   # usuario Windows
    creado_por_nombre: str = ""
    asignado_a: str = ""                   # usuario Windows dueno actual
    asignado_a_nombre: str = ""
    origen: str = "manual"                 # manual | correo | convocatoria | reasignacion | sincronizado
    correo_id: str = ""
    ical_uid: str = ""
    destinos: list = field(default_factory=list)       # local / red / google
    enlaces: dict = field(default_factory=dict)        # {"google": eventId, "red": ruta}
    externo: dict = field(default_factory=dict)        # espejo de un evento de Outlook/Google/Thunderbird:
                                                       # {"fuente", "clave", "id", "uid", "calendario"}
    notificado: bool = False
    pospuesto_hasta: Optional[str] = None
    historial: list = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    creado: str = field(default_factory=ahora_iso)
    actualizado: str = field(default_factory=ahora_iso)
    hecho_en: Optional[str] = None
    repetir: str = ""                      # regla de repeticion (ver repetir.py); "" = una vez
    acta: str = ""                         # id del acta de la que salio la tarea
    pasos: list = field(default_factory=list)   # subtareas: [{"texto": str, "hecho": bool}]
    compromiso: Optional[str] = None       # fecha comprometida (AAAA-MM-DD o con hora), aparte del aviso
    bitacora: list = field(default_factory=list)   # comentarios: [{"fecha", "por", "por_nombre", "texto"}]
    proyecto: str = ""                     # proyecto / etiqueta («Cierre 2026», «Auditoría»)
    bloqueado_por: str = ""                # esperando a alguien o algo: no cuenta como atraso
    bloqueado_desde: Optional[str] = None
    bloqueado_aviso: Optional[str] = None  # ultimo recordatorio de seguimiento
    tiempo_seg: int = 0                    # tiempo trabajado (cronometro)
    cron_inicio: Optional[str] = None      # cronometro en marcha desde
    delegado: dict = field(default_factory=dict)   # {"usuario", "nombre", "rec_id"} si lo delegue
    en_curso: bool = False                 # ya la estoy atendiendo («En curso»)
    en_curso_desde: Optional[str] = None
    aprobacion: dict = field(default_factory=dict)  # visto bueno: {estado, supervisor, supervisor_nombre, ...}
    cuadrante: str = ""                    # matriz urgente/importante elegida a mano ("" = automatico)
    objetivo: str = ""                     # id del objetivo de la semana al que aporta
    caso: dict = field(default_factory=dict)       # caso de atencion con plazo (ver casos.py)

    # ---------------------------------------------------------------------
    def tocar(self, accion: str = "", por: str = "") -> None:
        self.actualizado = ahora_iso()
        if accion:
            self.historial.append({"fecha": self.actualizado, "accion": accion, "por": por})

    def marcar_hecho(self, hecho: bool, por: str = "") -> None:
        self.estado = ESTADO_HECHO if hecho else ESTADO_PENDIENTE
        self.hecho_en = ahora_iso() if hecho else None
        self.tocar("completado" if hecho else "reabierto", por)

    @property
    def pendiente(self) -> bool:
        return self.estado == ESTADO_PENDIENTE

    @property
    def dt(self) -> Optional[datetime]:
        return parse_iso(self.fecha)

    @property
    def inicio_dt(self) -> Optional[datetime]:
        """Hora en que ocurre (reunion) o, si es un recordatorio simple, su hora."""
        d = parse_iso(self.inicio)
        if d:
            return d
        if self.origen == "convocatoria" and self.dt:      # registros antiguos: aviso 10 min antes
            from datetime import timedelta
            return self.dt + timedelta(minutes=10)
        return self.dt

    @property
    def fin_dt(self) -> Optional[datetime]:
        return parse_iso(self.fin)

    @property
    def segundos_trabajados(self) -> int:
        extra = 0
        ini = parse_iso(self.cron_inicio)
        if ini:
            extra = max(0, int((datetime.now() - ini).total_seconds()))
        return int(self.tiempo_seg or 0) + extra

    @property
    def avance_pasos(self) -> tuple[int, int]:
        return sum(1 for p in self.pasos if p.get("hecho")), len(self.pasos)

    @property
    def es_reunion(self) -> bool:
        return bool(self.fin) or self.origen == "convocatoria"

    @property
    def vencido(self) -> bool:
        # una reunion vence cuando termina (su `fecha` es solo el momento del aviso)
        if self.bloqueado_por:                               # esperando a otros: no es atraso propio
            return False
        if self.compromiso and self.pendiente:              # con compromiso, vence la fecha comprometida
            from .compromiso import vencido
            return vencido(self.compromiso)
        d = (self.fin_dt or self.inicio_dt) if self.es_reunion else self.dt
        return bool(d and self.pendiente and d < datetime.now())

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Recordatorio":
        campos = cls.__dataclass_fields__
        r = cls(**{k: v for k, v in d.items() if k in campos})
        r.pasos = [dict(p) for p in (r.pasos or []) if isinstance(p, dict) and p.get("texto")]
        if not isinstance(r.delegado, dict):
            r.delegado = {}
        if not isinstance(r.externo, dict):
            r.externo = {}
        if not isinstance(r.aprobacion, dict):
            r.aprobacion = {}
        if not isinstance(r.caso, dict):
            r.caso = {}
        r.bitacora = [dict(c) for c in (r.bitacora or []) if isinstance(c, dict) and c.get("texto")]
        if r.prioridad not in PRIORIDADES:
            r.prioridad = "media"
        return r


@dataclass
class Correo:
    id: str
    asunto: str
    remitente: str
    recibido: datetime
    leido: bool = False
    importante: bool = False
    cuerpo: str = ""
    es_convocatoria: bool = False
    convocatoria: Optional[dict] = None     # {uid, titulo, inicio, fin, lugar, organizador}
    origen: str = ""                         # outlook | thunderbird
    cuenta: str = ""                         # cuenta de donde vino (p. ej. juan@empresa.pe)
    para: str = ""                           # destinatarios (para los enviados)
    refs: str = ""                           # Message-ID a los que responde (In-Reply-To + References)
    hilo: str = ""                           # conversacion de Outlook (ConversationID)
    cc: str = ""                             # con copia
    rol: str = ""                            # para (me nombran en Para) | copia | otro (lista/grupo) | "" sin datos
    exonerado: str = ""                      # motivo si no cuenta nada (cumpleaños, remitente…)
    opcional_por: str = ""                   # motivo si va a «opcional» (comunicado, boletín…)
    compromiso: str = ""                     # fecha en que me comprometi a atenderlo
    clave: str = ""                          # remitente clave (jefe, gerencia…) que lo hizo subir
    plazo: str = ""                          # fecha que pide el correo («para el viernes») AAAA-MM-DD
    plazo_frase: str = ""
    preguntas: list = field(default_factory=list)   # preguntas / pedidos que te hacen en el texto nuevo
    expedientes: list = field(default_factory=list)  # «Exp. 2481», «Oficio 123-2026»… que menciona
    # calculados por el motor de prioridad
    prioridad: str = "baja"
    puntaje: float = 0.0
    motivo: str = ""

    @property
    def horas_espera(self) -> float:
        return max(0.0, (datetime.now() - self.recibido).total_seconds() / 3600)
