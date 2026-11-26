"""
Plan del dia: Enaap acomoda tus pendientes en los huecos libres de tu jornada.

  * Las reuniones (propias y de Google / Outlook / Thunderbird) y el almuerzo son fijos.
  * Las tareas se ordenan: vencidas, criticas, con hora hoy, altas, el resto.
  * Los correos importantes se agrupan en bloques de «Responder correos».
  * Si hay 2 o mas criticas y un hueco de 50 min o mas, propone un bloque de concentracion.
  * Lo que no cabe queda en «Para mañana».
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

DURACION = {"critica": 45, "alta": 30, "media": 25, "baja": 15}     # minutos por tarea
MIN_CORREO = 8
MIN_HUECO = 15


@dataclass
class Bloque:
    inicio: datetime
    fin: datetime
    tipo: str                 # reunion | tarea | correos | foco | almuerzo
    titulo: str
    ids: list = field(default_factory=list)     # recordatorios / correos que incluye
    prioridad: str = "media"
    detalle: str = ""

    @property
    def minutos(self) -> int:
        return int((self.fin - self.inicio).total_seconds() // 60)


@dataclass
class Plan:
    bloques: list
    para_manana: list         # titulos que no cupieron
    libre_min: int
    inicio: datetime
    fin: datetime

    def tareas_planificadas(self) -> list[Bloque]:
        return [b for b in self.bloques if b.tipo in ("tarea", "foco")]


def _hora(txt: str, por_defecto: str) -> time:
    try:
        h, m = (int(x) for x in (txt or por_defecto).split(":")[:2])
        return time(h, m)
    except ValueError:
        h, m = (int(x) for x in por_defecto.split(":"))
        return time(h, m)


def _redondear(d: datetime, paso: int = 5) -> datetime:
    d = d.replace(second=0, microsecond=0)
    extra = (-d.minute) % paso
    return d + timedelta(minutes=extra)


def _orden_tarea(r, ahora: datetime):
    from .compromiso import a_dt
    hoy = ahora.date()
    con_hora_hoy = bool(r.dt and r.dt.date() == hoy)
    rango = {"critica": 1, "alta": 3, "media": 4, "baja": 5}[r.prioridad]
    comp = a_dt(getattr(r, "compromiso", None))
    if r.vencido:
        rango = 0
    elif comp and comp.date() <= hoy:                 # comprometida para hoy: casi primero
        rango = min(rango, 1)
    elif con_hora_hoy and r.prioridad in ("media", "baja"):
        rango = 2
    return (rango, r.dt or datetime.max, r.creado)


def armar(recordatorios: list, reuniones: list[dict], correos: list, cfg, ahora: datetime | None = None,
          duraciones: dict | None = None) -> Plan:
    """recordatorios: pendientes propios; reuniones: dicts con inicio/fin/titulo; correos: pendientes.
    duraciones: minutos por prioridad (tiempos reales); por defecto DURACION."""
    ahora = ahora or datetime.now()
    DUR = dict(DURACION, **(duraciones or {}))
    hoy = ahora.date()
    j_ini = datetime.combine(hoy, _hora(getattr(cfg, "jornada_inicio", ""), "08:30"))
    j_fin = datetime.combine(hoy, _hora(getattr(cfg, "jornada_fin", ""), "17:30"))
    alm_ini = datetime.combine(hoy, _hora(getattr(cfg, "almuerzo", ""), "13:00"))
    alm_fin = alm_ini + timedelta(minutes=max(0, int(getattr(cfg, "almuerzo_min", 60))))
    inicio = max(j_ini, _redondear(ahora))
    fijos: list[Bloque] = []
    for r in reuniones:
        ini = r["inicio"]
        fin = r.get("fin") or ini + timedelta(hours=1)
        if ini.date() == hoy and fin > inicio and ini < j_fin:
            fijos.append(Bloque(ini, fin, "reunion", r["titulo"], [r.get("id", "")], detalle=r.get("lugar", "")))
    if alm_fin > inicio and alm_ini < j_fin and alm_fin > alm_ini:
        fijos.append(Bloque(max(alm_ini, inicio), alm_fin, "almuerzo", "Almuerzo"))
    fijos.sort(key=lambda b: b.inicio)

    # huecos libres entre lo fijo
    huecos, cursor = [], inicio
    for b in fijos:
        if b.inicio - cursor >= timedelta(minutes=MIN_HUECO):
            huecos.append([cursor, b.inicio])
        cursor = max(cursor, b.fin)
    if j_fin - cursor >= timedelta(minutes=MIN_HUECO):
        huecos.append([cursor, j_fin])
    libre = sum(int((f - i).total_seconds() // 60) for i, f in huecos)

    from .compromiso import a_dt as _comp
    tareas = sorted([r for r in recordatorios if r.pendiente and not r.es_reunion
                     and not getattr(r, "bloqueado_por", "")
                     and (not r.dt or r.dt.date() <= hoy or ((_comp(getattr(r, "compromiso", None)) or datetime.max)
                                                              .date() <= hoy))],
                    key=lambda r: _orden_tarea(r, ahora))
    criticos = [r for r in tareas if r.prioridad == "critica" or r.vencido]
    pendientes: list = []

    # bloque de concentracion con las criticas, en el primer hueco grande
    if len(criticos) >= 2:
        for h in huecos:
            if h[1] - h[0] >= timedelta(minutes=50):
                minutos = min(90, max(50, sum(DUR[r.prioridad] for r in criticos[:3])))
                minutos = min(minutos, int((h[1] - h[0]).total_seconds() // 60))
                dentro = []
                usado = 0
                for r in criticos:
                    if usado + DUR[r.prioridad] <= minutos or not dentro:
                        dentro.append(r)
                        usado += DUR[r.prioridad]
                fin = h[0] + timedelta(minutes=minutos)
                fijos.append(Bloque(h[0], fin, "foco", "Concentración: " + ", ".join(r.titulo for r in dentro[:3]),
                                    [r.id for r in dentro], "critica"))
                h[0] = fin
                tareas = [r for r in tareas if r not in dentro]
                break

    def colocar(minutos: int, crear):
        for h in huecos:
            if h[1] - h[0] >= timedelta(minutes=minutos):
                b = crear(h[0], h[0] + timedelta(minutes=minutos))
                h[0] = b.fin
                fijos.append(b)
                return True
        return False

    # tareas; tras las 2 primeras, un bloque de correos importantes
    def urgente(c):
        d = _comp(getattr(c, "compromiso", ""))
        return c.prioridad in ("critica", "alta") or bool(d and d.date() <= hoy)
    importantes = [c for c in correos if urgente(c)]
    otros = [c for c in correos if not urgente(c)]
    correos_puestos = False

    def poner_correos(lista, titulo):
        if not lista:
            return
        minutos = min(60, max(15, len(lista) * MIN_CORREO))
        colocar(minutos, lambda i, f: Bloque(i, f, "correos", titulo, [c.id for c in lista[:minutos // MIN_CORREO]],
                                             "alta" if lista is importantes else "media",
                                             f"{min(len(lista), minutos // MIN_CORREO)} de {len(lista)} correos"))

    for k, r in enumerate(tareas):
        if k == 2 and not correos_puestos:
            poner_correos(importantes, "Responder correos importantes")
            correos_puestos = True
        ok = colocar(DUR[r.prioridad], lambda i, f, r=r: Bloque(i, f, "tarea", r.titulo, [r.id], r.prioridad,
                                                                     "vencida" if r.vencido else ""))
        if not ok:
            pendientes.append(r.titulo)
    if not correos_puestos:
        poner_correos(importantes, "Responder correos importantes")
    poner_correos(otros, "Revisar el resto del correo")

    fijos.sort(key=lambda b: b.inicio)
    return Plan(fijos, pendientes, libre, inicio, j_fin)
