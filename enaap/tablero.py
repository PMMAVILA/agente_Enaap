"""
Tablero del equipo (supervisor / ejecutivo): carga de cada persona y sugerencias para balancear.

Usa lo que cada Enaap publica en la carpeta de red: su agenda y su avance (racha, correos
pendientes, enviados sin respuesta, minutos de concentracion, si esta concentrado ahora).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .models import parse_iso

EN_LINEA_MIN = 10       # minutos desde la ultima conexion para considerarlo en linea


@dataclass
class Fila:
    usuario: str
    nombre: str
    perfil: str
    soy_yo: bool
    pendientes: list = field(default_factory=list)      # Recordatorio
    vencidos: int = 0
    criticos: int = 0
    correos: int | None = None
    correos_criticos: int | None = None
    sin_respuesta: int = 0
    racha: int = 0
    hoy: int = 0
    meta: int = 0
    cumplimiento: float | None = None   # porcentaje 0-100
    foco_min: int = 0
    estado: str = ""            # en linea / concentrado / hace X / sin conexion
    en_linea: bool = False
    carga: float = 0.0
    nivel: str = "ligera"       # ligera | media | alta
    ausente: bool = False


def _hace(d: datetime | None, ahora: datetime) -> str:
    if not d:
        return "sin conexión"
    s = (ahora - d).total_seconds()
    if s < EN_LINEA_MIN * 60:
        return "en línea"
    if s < 3600:
        return f"hace {int(s // 60)} min"
    if s < 86400:
        return f"hace {int(s // 3600)} h"
    return f"hace {int(s // 86400)} d"


def _porcentaje(v) -> float | None:
    if v is None:
        return None
    v = float(v)
    return v * 100 if v <= 1 else v          # versiones viejas o datos en fraccion


def carga_de(f: Fila) -> float:
    """Puntaje de carga: los vencidos y criticos pesan doble; los correos, la mitad."""
    return len(f.pendientes) + 2 * f.vencidos + 2 * f.criticos + 0.5 * (f.correos or 0) + 0.5 * f.sin_respuesta


def filas(usuarios: list[dict], agendas: dict, yo: dict | None = None, ahora: datetime | None = None) -> list[Fila]:
    """usuarios: perfiles de la carpeta de red (con 'avance'); agendas: usuario -> [Recordatorio].
    yo: {"usuario", "nombre", "perfil", "recs", "avance"} para incluirme como referencia."""
    ahora = ahora or datetime.now()
    out = []
    lista = [(u, agendas.get(u["usuario"], []), False) for u in usuarios]
    if yo:
        lista.append(({"usuario": yo["usuario"], "nombre": yo["nombre"], "perfil": yo["perfil"],
                       "avance": yo.get("avance") or {}, "ultima_conexion": ahora.isoformat()}, yo.get("recs", []), True))
    for u, recs, soy in lista:
        av = u.get("avance") or {}
        pend = [r for r in recs if r.pendiente and r.estado != "reasignado"]
        f = Fila(u["usuario"], u.get("nombre") or u["usuario"], u.get("perfil", ""), soy, pend,
                 vencidos=sum(1 for r in pend if r.vencido), criticos=sum(1 for r in pend if r.prioridad == "critica"),
                 correos=av.get("correos_pendientes"), correos_criticos=av.get("correos_criticos"),
                 sin_respuesta=int(av.get("sin_respuesta") or 0), racha=int(av.get("racha") or 0),
                 hoy=int(av.get("hoy") or 0), meta=int(av.get("meta") or 0),
                 cumplimiento=_porcentaje(av.get("cumplimiento_7d")), foco_min=int(av.get("foco_min") or 0))
        ultima = parse_iso(u.get("ultima_conexion"))
        hasta = parse_iso(av.get("concentrado_hasta"))
        f.en_linea = bool(ultima and ahora - ultima < timedelta(minutes=EN_LINEA_MIN))
        f.estado = f"concentrado hasta {hasta:%H:%M}" if (hasta and hasta > ahora and f.en_linea) else _hace(ultima, ahora)
        vuelve = parse_iso(av.get("ausente_hasta") or "")
        if av.get("ausente_activa") and vuelve and vuelve.date() >= ahora.date():
            f.ausente = True
            f.estado = f"ausente hasta {vuelve:%d/%m}" + (f" · {av['ausente_motivo']}" if av.get("ausente_motivo") else "")
        f.carga = carga_de(f)
        out.append(f)
    _niveles(out)
    return sorted(out, key=lambda f: (f.soy_yo, -f.carga))


def _niveles(fs: list[Fila]) -> None:
    otros = [f.carga for f in fs if not f.soy_yo] or [f.carga for f in fs]
    prom = sum(otros) / len(otros) if otros else 0
    for f in fs:
        relativa = f.carga / prom if prom else 0
        if f.carga >= 16 or (len(otros) >= 3 and relativa >= 1.5 and f.carga >= 6):
            f.nivel = "alta"
        elif f.carga >= 8 or (len(otros) >= 3 and relativa >= 1.15 and f.carga >= 4):
            f.nivel = "media"
        else:
            f.nivel = "ligera"


@dataclass
class Sugerencia:
    rec: object            # Recordatorio
    de: Fila
    a: Fila


def sugerir_balanceo(fs: list[Fila], maximo: int = 5) -> list[Sugerencia]:
    """Pasa tareas no criticas (ni reuniones) de los mas cargados a los menos cargados."""
    personas = [f for f in fs if not f.soy_yo and not f.ausente]
    if len(personas) < 2:
        return []
    cargas = {f.usuario: f.carga for f in personas}
    out: list[Sugerencia] = []
    for _ in range(maximo):
        mas = max(personas, key=lambda f: cargas[f.usuario])
        menos = min(personas, key=lambda f: cargas[f.usuario])
        if mas is menos or cargas[mas.usuario] - cargas[menos.usuario] < 3:
            break
        ya = {id(s.rec) for s in out}
        movibles = [r for r in mas.pendientes if id(r) not in ya and not r.es_reunion
                    and r.prioridad != "critica" and r.origen != "externo"
                    and not getattr(r, "bloqueado_por", "") and not getattr(r, "cron_inicio", None)]
        if not movibles:
            break
        # primero lo vencido y lo mas antiguo: es lo que mas alivia
        r = sorted(movibles, key=lambda r: (not r.vencido, r.dt or datetime.max))[0]
        peso = 1 + (2 if r.vencido else 0)
        cargas[mas.usuario] -= peso
        cargas[menos.usuario] += peso
        out.append(Sugerencia(r, mas, menos))
    return out


def reparto_rojo(fs: list[Fila], por_persona: int = 2) -> list[Sugerencia]:
    """Para quien esta en rojo: 1-2 tareas que conviene pasar a quien tiene menos carga (que no este en rojo)."""
    personas = [f for f in fs if not f.soy_yo and not f.ausente]
    rojos = [f for f in personas if f.nivel == "alta"]
    receptores = [f for f in personas if f.nivel != "alta"]
    if not rojos or not receptores:
        return []
    cargas = {f.usuario: f.carga for f in personas}
    out: list[Sugerencia] = []
    for de in sorted(rojos, key=lambda f: -f.carga):
        movibles = sorted([r for r in de.pendientes if not r.es_reunion and r.prioridad != "critica"
                           and r.origen != "externo" and not getattr(r, "bloqueado_por", "")
                           and not getattr(r, "cron_inicio", None)],
                          key=lambda r: (not r.vencido, r.dt or datetime.max))
        for r in movibles[:por_persona]:
            a = min(receptores, key=lambda f: (not f.en_linea, cargas[f.usuario]))
            peso = 1 + (2 if r.vencido else 0)
            cargas[de.usuario] -= peso
            cargas[a.usuario] += peso
            out.append(Sugerencia(r, de, a))
    return out
