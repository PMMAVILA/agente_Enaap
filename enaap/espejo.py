"""
Sincronizacion de agendas: Enaap como centro.

Cada evento de Outlook, Google o Thunderbird (que no venga de Enaap) pasa a Enaap como un
recordatorio «espejo» enlazado a su original. Asi se puede marcar como atendido (deja de
recordarse), aparece en Hoy, en la linea de tiempo y en la agenda del equipo, y se copia a los
demas calendarios conectados. Si el original cambia de hora o de titulo, el espejo se actualiza;
si desaparece (lo borraron o cancelaron), el espejo se descarta.

Para no duplicar ni entrar en bucles:
  * la clave del espejo es fuente + uid + fecha (una reunion repetitiva da un espejo por dia);
  * un evento que coincide en titulo (sin «✔») y dia con algo de Enaap se considera copia, y lo que
    empieza con «✔» (copia ya atendida) nunca se espeja;
  * el espejo no se copia de vuelta al calendario de donde vino.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

FUENTES = ("google", "outlook", "thunderbird")
NOMBRE = {"google": "Google Calendar", "outlook": "Outlook", "thunderbird": "Thunderbird"}


def titulo_normal(t: str) -> str:
    """Titulo para comparar: sin «✔ » ni espacios de mas, en minusculas."""
    t = re.sub(r"^\s*[✔✓]\s*", "", t or "")
    return re.sub(r"\s+", " ", t).strip().lower()


def clave_tiempo(titulo: str, inicio: datetime) -> tuple[str, str]:
    """Mismo titulo el mismo dia = el mismo evento (asi una copia que todavia no se movio no se duplica)."""
    return titulo_normal(titulo), f"{inicio:%Y%m%d}"


def es_copia_atendida(titulo: str) -> bool:
    """Las copias de Enaap ya atendidas llevan «✔» al inicio del titulo."""
    return bool(re.match(r"^\s*[✔✓]", titulo or ""))


def clave(ev: dict) -> str:
    fuente = ev.get("fuente") or "google"
    base = ev.get("uid") or ev.get("entry_id") or ev.get("id") or ev.get("titulo", "")
    return f"{fuente}:{base}:{ev['inicio']:%Y%m%d}"


def destinos_para(fuente: str, disponibles: list[str], copiar: bool) -> list[str]:
    """Adonde va el espejo: siempre este equipo (y la red); a los demas calendarios si se pide.
    Nunca de vuelta al calendario de origen."""
    out = ["local"]
    if "red" in disponibles:
        out.append("red")
    if copiar:
        out += [d for d in ("google", "outlook", "thunderbird") if d in disponibles and d != fuente]
    return out


def plan(eventos: list[dict], espejos: list, propios_claves: set, ahora: datetime, dias: int,
         fuentes_ok: set, ventana_lectura: tuple[datetime, datetime] | None = None) -> dict:
    """Que hacer: {"crear": [ev], "actualizar": [(rec, ev)], "descartar": [rec]}.

    espejos: recordatorios con `externo`. propios_claves: claves (titulo, hora) de lo demas de Enaap
    (para no espejar copias). fuentes_ok: fuentes que se leyeron bien en esta vuelta (solo se descarta
    lo que falta en una fuente leida)."""
    por_clave = {r.externo.get("clave"): r for r in espejos if r.externo.get("clave")}
    limite = ahora + timedelta(days=max(1, dias))
    crear, actualizar, vistos = [], [], set()
    ya_en_esta_vuelta = set()
    for ev in eventos:
        if ev.get("todo_el_dia"):
            continue
        fin = ev.get("fin") or ev["inicio"] + timedelta(hours=1)
        k = clave(ev)
        vistos.add(k)
        rec = por_clave.get(k)
        if rec is not None:
            if (rec.titulo != ev.get("titulo") or rec.inicio_dt != ev["inicio"] or rec.fin_dt != fin
                    or (rec.lugar or "") != (ev.get("lugar") or "")):
                actualizar.append((rec, ev))
            continue
        if fin < ahora - timedelta(minutes=30) or ev["inicio"] > limite or es_copia_atendida(ev.get("titulo", "")):
            continue
        ct = clave_tiempo(ev.get("titulo", ""), ev["inicio"])
        if ct in propios_claves or ct in ya_en_esta_vuelta:       # es copia de algo de Enaap
            continue
        ya_en_esta_vuelta.add(ct)
        crear.append(ev)
    desde, hasta = ventana_lectura or (ahora - timedelta(days=7), ahora + timedelta(days=60))
    descartar = []
    for r in espejos:
        k = r.externo.get("clave")
        if not r.pendiente or k in vistos or r.externo.get("fuente") not in fuentes_ok:
            continue
        ini = r.inicio_dt
        if ini and desde <= ini <= hasta:
            descartar.append(r)
    return {"crear": crear, "actualizar": actualizar, "descartar": descartar}


def aplicar_evento(rec, ev: dict, aviso_min: int) -> None:
    """Copia hora, titulo y lugar del original al espejo."""
    fin = ev.get("fin") or ev["inicio"] + timedelta(hours=1)
    rec.titulo = ev.get("titulo") or rec.titulo
    rec.inicio = ev["inicio"].replace(microsecond=0).isoformat()
    rec.fin = fin.replace(microsecond=0).isoformat()
    rec.fecha = (ev["inicio"] - timedelta(minutes=max(0, aviso_min))).replace(microsecond=0).isoformat()
    rec.lugar = ev.get("lugar") or ""
