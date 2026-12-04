"""
Linea de tiempo del dia (sin interfaz): filas por persona o por lider y bloques con hora.

Un bloque es una reunion (con su duracion), una tarea con hora (30 min por defecto), un evento de
Outlook/Google/Thunderbird (no se mueve) o un caso (de su creacion a su vencimiento).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from . import casos as CA

PASO_MIN = 15                         # el arrastre se ajusta de a 15 minutos
DURACION_TAREA = timedelta(minutes=30)


@dataclass
class Bloque:
    id: str
    titulo: str
    ini: datetime
    fin: datetime
    tipo: str                          # reunion | tarea | evento | caso
    rec: object = None
    duenio: str = ""                   # usuario en cuya agenda esta
    hecho: bool = False
    en_curso: bool = False
    estado: str = ""                   # caso: verde | ambar | rojo | vencido
    detalle: str = ""
    carril: int = 0

    @property
    def externo(self) -> bool:
        return self.tipo == "evento"


@dataclass
class Fila:
    clave: str                         # usuario
    nombre: str
    sub: str = ""
    bloques: list = field(default_factory=list)
    yo: bool = False
    estado: str = ""                   # en_turno | disponible | fuera (modo casos)

    @property
    def carriles(self) -> int:
        return 1 + max((b.carril for b in self.bloques), default=0)


def _iso(v):
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v)[:19])
    except ValueError:
        return None


def del_dia(ini: datetime, fin: datetime, dia: date) -> bool:
    a, b = datetime.combine(dia, time(0, 0)), datetime.combine(dia + timedelta(days=1), time(0, 0))
    return ini < b and fin > a


def bloques_de(recs: list, dia: date, duenio: str = "", ahora: datetime | None = None,
               incluir_casos: bool = True) -> list[Bloque]:
    ahora = ahora or datetime.now()
    out = []
    for r in recs:
        if getattr(r, "estado", "") in ("reasignado", "descartado"):
            continue
        c = r.caso or {}
        hecho = not r.pendiente
        if c and not c.get("seguimiento"):
            if not incluir_casos:
                continue
            ini, fin = _iso(c.get("creado")), _iso(c.get("vence"))
            if ini and fin and del_dia(ini, fin, dia):
                est = "cerrado" if c.get("cerrado") else CA.estado(c, ahora)[0]
                out.append(Bloque(r.id, r.titulo, ini, max(fin, ini + timedelta(minutes=10)), "caso", r, duenio,
                                  hecho=bool(c.get("cerrado")), estado=est,
                                  detalle=" · ".join(x for x in (c.get("tipo", ""), c.get("cliente", ""),
                                                                 "" if c.get("tomado") else "sin tomar") if x)))
            continue
        if c:                         # seguimiento del agente: no ocupa la linea
            continue
        if r.es_reunion and r.inicio_dt:
            ini = r.inicio_dt
            fin = r.fin_dt or ini + timedelta(hours=1)
            tipo = "evento" if getattr(r, "externo", None) else "reunion"   # sincronizada: la hora la manda su calendario
        elif r.dt:
            ini = r.dt
            fin = ini + DURACION_TAREA
            tipo = "tarea"
        else:
            continue
        if del_dia(ini, fin, dia):
            out.append(Bloque(r.id, r.titulo, ini, fin, tipo, r, duenio, hecho=hecho,
                              en_curso=bool(getattr(r, "en_curso", False)) and not hecho, detalle=r.lugar or ""))
    return out


def bloques_externos(eventos: list[dict], dia: date, duenio: str = "") -> list[Bloque]:
    out = []
    for ev in eventos:
        if ev.get("todo_el_dia"):
            continue
        ini = ev["inicio"]
        fin = ev.get("fin") or ini + timedelta(hours=1)
        if del_dia(ini, fin, dia):
            out.append(Bloque(str(ev.get("id") or ev.get("uid") or ev.get("titulo")), ev.get("titulo", "(Reunión)"),
                              ini, fin, "evento", None, duenio, detalle=ev.get("lugar", "") or ""))
    return out


def asignar_carriles(bloques: list[Bloque]) -> list[Bloque]:
    """Bloques que se cruzan van en carriles distintos (uno debajo del otro)."""
    fines: list[datetime] = []
    for b in sorted(bloques, key=lambda x: (x.ini, x.fin)):
        for k, f in enumerate(fines):
            if f <= b.ini:
                b.carril, fines[k] = k, b.fin
                break
        else:
            b.carril = len(fines)
            fines.append(b.fin)
    return bloques


def filtrar(bloques: list[Bloque], filtro: str) -> list[Bloque]:
    if filtro == "reuniones":
        return [b for b in bloques if b.tipo in ("reunion", "evento")]
    if filtro == "tareas":
        return [b for b in bloques if b.tipo == "tarea"]
    if filtro == "casos":
        return [b for b in bloques if b.tipo == "caso"]
    return bloques


def ajustar(dt: datetime, paso: int = PASO_MIN) -> datetime:
    """Redondea a los `paso` minutos mas cercanos."""
    m = dt.hour * 60 + dt.minute + dt.second / 60
    m = int(round(m / paso)) * paso
    return datetime.combine(dt.date(), time(0, 0)) + timedelta(minutes=m)


def mover_rec(rec, nuevo_ini: datetime) -> int:
    """Corre la reunion o tarea para que empiece en `nuevo_ini`. Devuelve los minutos movidos."""
    from .siguiente import mover
    base = rec.inicio_dt if rec.es_reunion and rec.inicio_dt else rec.dt
    if base is None:
        return 0
    minutos = int(round((nuevo_ini - base).total_seconds() / 60))
    if minutos:
        mover(rec, minutos)
    return minutos


def puede_arrastrar(b: Bloque, yo: str, puede_reasignar: bool, soy_lider: bool, modo: str) -> bool:
    if b.externo or b.hecho:
        return False
    if b.tipo == "caso":
        return modo == "casos" and soy_lider          # solo para pasarlo a otro lider
    return b.duenio == yo or puede_reasignar


def cambia_hora(b: Bloque) -> bool:
    """Un caso no cambia de hora (su plazo lo fija el tipo); reuniones y tareas si."""
    return b.tipo in ("reunion", "tarea")


def puede_soltar_en(b: Bloque, fila_destino: Fila, yo: str, puede_reasignar: bool, soy_lider: bool,
                    modo: str) -> bool:
    """¿Se puede pasar el bloque a otra fila (reasignar)?"""
    if fila_destino.clave == b.duenio:
        return True
    if b.externo or b.hecho:
        return False
    if b.tipo == "caso":
        return modo == "casos" and soy_lider
    return modo == "personas" and puede_reasignar


def horas_sin_cobertura(cob: list, dia: date) -> list[int]:
    """Horas del dia en que ningun lider esta en horario ni de turno (matriz 7x24 de mapa_calor.cobertura)."""
    fila = cob[dia.weekday()] if cob else [1] * 24
    return [h for h in range(24) if not fila[h]]
