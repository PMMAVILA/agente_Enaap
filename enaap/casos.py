"""
Casos de atencion con plazo: el agente lo registra (tipo, titulo, plantilla) y lo deriva a su
lider (supervisor). El lider recibe un pop-up al llegar y cuando se acerca el vencimiento; si se
vence, se alerta al ejecutivo (jefe de los supervisores).

Tipos por defecto (editables; el supervisor/ejecutivo puede dejarlos para todo el equipo en la
carpeta de red, tipos_caso.json):
  Cancelación              dentro del mismo dia (hasta la hora de salida)
  NC                       en linea, maximo 2 horas
  OCC                      maximo 48 horas
  Escalamiento de visita   1 hora
"""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta

TIPOS_DEFECTO = [
    {"nombre": "Cancelación", "plazo": "fin_dia", "resultados": ["Ingresado", "Retenido"],
     "plantilla": "Cliente: {cliente}\nN° de caso: {numero}\nMotivo de la cancelación:\nProducto / servicio:\n"
                  "Fecha de solicitud: {fecha}\nObservaciones:"},
    {"nombre": "NC", "plazo": "2", "resultados": ["Atendido", "Rechazado"],
     "plantilla": "Cliente: {cliente}\nN° de caso: {numero}\nMonto:\nMotivo de la nota de crédito:\n"
                  "Comprobante relacionado:\nObservaciones:"},
    {"nombre": "OCC", "plazo": "48", "resultados": ["Atendido", "Rechazado"],
     "plantilla": "Cliente: {cliente}\nN° de caso: {numero}\nDetalle de la OCC:\nÁrea responsable:\nObservaciones:"},
    {"nombre": "Escalamiento de visita", "plazo": "1", "resultados": ["Atendido", "Rechazado"],
     "plantilla": "Cliente: {cliente}\nN° de caso: {numero}\nDirección:\nTeléfono de contacto:\n"
                  "Motivo del escalamiento:\nFecha / franja de la visita:\nObservaciones:"},
]


RESULTADOS_DEFECTO = ["Atendido", "Rechazado"]


def resultados(tipo: dict | None, nombre_tipo: str = "") -> list[str]:
    """Respuestas posibles al cerrar un caso de ese tipo (Cancelación: Ingresado / Retenido)."""
    r = [x.strip() for x in ((tipo or {}).get("resultados") or []) if str(x).strip()]
    if r:
        return r
    base = next((t for t in TIPOS_DEFECTO if t["nombre"].lower() == (nombre_tipo or (tipo or {}).get("nombre", "")).lower()), None)
    return list(base["resultados"]) if base else list(RESULTADOS_DEFECTO)


def _hora(txt: str, defecto: str) -> time:
    try:
        h, m = (int(x) for x in (txt or defecto).split(":")[:2])
        return time(h, m)
    except ValueError:
        h, m = (int(x) for x in defecto.split(":"))
        return time(h, m)


def plazo_texto(tipo: dict) -> str:
    p = str(tipo.get("plazo", "")).strip()
    if p == "fin_dia":
        return "dentro del mismo día"
    try:
        h = float(p)
    except ValueError:
        return p
    if h < 1:
        return f"{int(round(h * 60))} min"
    return f"{int(h) if h == int(h) else h} hora{'s' if h != 1 else ''}"


def vencimiento(tipo: dict, creado: datetime, jornada_fin: str = "17:30") -> datetime:
    """Momento en que vence un caso de ese tipo creado en `creado`."""
    p = str(tipo.get("plazo", "")).strip()
    if p == "fin_dia":
        fin = datetime.combine(creado.date(), _hora(jornada_fin, "17:30"))
        return fin if fin > creado + timedelta(minutes=30) else datetime.combine(creado.date(), time(23, 59))
    try:
        horas = float(p)
    except ValueError:
        horas = 24
    return creado + timedelta(hours=max(0.05, horas))


def umbral_aviso(caso: dict) -> timedelta:
    """Cuanto antes del vencimiento avisar: el 25 % del plazo (entre 10 min y 12 h)."""
    try:
        total = datetime.fromisoformat(caso["vence"]) - datetime.fromisoformat(caso["creado"])
    except (KeyError, ValueError):
        total = timedelta(hours=2)
    return min(timedelta(hours=12), max(timedelta(minutes=10), total * 0.25))


def estado(caso: dict, ahora: datetime | None = None) -> tuple[str, timedelta]:
    """("verde" | "ambar" | "rojo" | "vencido" | "cerrado", tiempo restante)."""
    ahora = ahora or datetime.now()
    if caso.get("cerrado"):
        return "cerrado", timedelta(0)
    try:
        vence = datetime.fromisoformat(caso["vence"])
    except (KeyError, ValueError):
        return "verde", timedelta(0)
    resta = vence - ahora
    if resta <= timedelta(0):
        return "vencido", resta
    if resta <= umbral_aviso(caso):
        return "rojo", resta
    if resta <= umbral_aviso(caso) * 2:
        return "ambar", resta
    return "verde", resta


def texto_restante(resta: timedelta) -> str:
    s = int(resta.total_seconds())
    futuro = s > 0
    s = abs(s)
    if s < 3600:
        t = f"{max(1, s // 60)} min"
    elif s < 48 * 3600:
        h, m = s // 3600, (s % 3600) // 60
        t = f"{h} h" + (f" {m:02d} min" if m and h < 10 else "")
    else:
        t = f"{s // 86400} d {(s % 86400) // 3600} h"
    return f"vence en {t}" if futuro else f"venció hace {t}"


EMOJI = {"verde": "🟢", "ambar": "🟡", "rojo": "🔴", "vencido": "⛔", "cerrado": "✔"}


def completar_plantilla(texto: str, cliente: str = "", numero: str = "", ahora: datetime | None = None) -> str:
    ahora = ahora or datetime.now()
    campos = {"cliente": cliente, "numero": numero, "fecha": f"{ahora:%d/%m/%Y %H:%M}"}
    return re.sub(r"\{(\w+)\}", lambda m: campos.get(m.group(1), m.group(0)), texto or "")


def detectar_numero(texto: str) -> str:
    """N° de caso / ticket en un texto: «Caso 123456», «Ticket #4521», «CAS-0012», «SR 99881»."""
    m = re.search(r"\b(?:caso|ticket|incidencia|requerimiento|reclamo|sr|cas|inc|req)\s*(?:n[°º.o]?|nro\.?|#|-)?\s*"
                  r"([A-Z]{0,4}-?\d{3,12})\b", texto or "", re.I)
    return m.group(1).upper() if m else ""


def resumen(por_usuario: dict, ahora: datetime | None = None, desde: datetime | None = None) -> dict:
    """por_usuario: {usuario: [Recordatorio]}. Solo cuenta el caso real (no el seguimiento del agente).
    {"abiertos", "por_vencer", "vencidos", "sin_tomar", "cerrados", "a_tiempo", "pct_a_tiempo",
     "por_persona": {usuario: {...}}, "vencidos_lista": [rec]}"""
    ahora = ahora or datetime.now()
    out = {"abiertos": 0, "por_vencer": 0, "vencidos": 0, "sin_tomar": 0, "cerrados": 0, "a_tiempo": 0,
           "por_persona": {}, "vencidos_lista": [], "por_tipo": {}}
    vistos = set()
    for usuario, recs in por_usuario.items():
        for r in recs:
            c = getattr(r, "caso", None) or {}
            if not c or c.get("seguimiento") or r.id in vistos or r.estado == "reasignado":
                continue
            vistos.add(r.id)
            p = out["por_persona"].setdefault(usuario, {"abiertos": 0, "por_vencer": 0, "vencidos": 0, "sin_tomar": 0})
            t = out["por_tipo"].setdefault(c.get("tipo", "—"), {"abiertos": 0, "vencidos": 0, "cerrados": 0, "a_tiempo": 0,
                                                              "resultados": {}})
            if c.get("cerrado"):
                if desde and c["cerrado"] < desde.isoformat():
                    continue
                out["cerrados"] += 1
                t["cerrados"] += 1
                if c.get("resultado"):
                    t["resultados"][c["resultado"]] = t["resultados"].get(c["resultado"], 0) + 1
                if c.get("a_tiempo"):
                    out["a_tiempo"] += 1
                    t["a_tiempo"] += 1
                continue
            if not r.pendiente:
                continue
            e, _ = estado(c, ahora)
            out["abiertos"] += 1
            p["abiertos"] += 1
            t["abiertos"] += 1
            if not c.get("tomado"):
                out["sin_tomar"] += 1
                p["sin_tomar"] += 1
            if e == "vencido":
                out["vencidos"] += 1
                p["vencidos"] += 1
                t["vencidos"] += 1
                out["vencidos_lista"].append(r)
            elif e == "rojo":
                out["por_vencer"] += 1
                p["por_vencer"] += 1
    out["pct_a_tiempo"] = round(100 * out["a_tiempo"] / out["cerrados"]) if out["cerrados"] else None
    return out


# --------------------------------------------------------------------------- reincidencia y rellamada
def registrar_alerta(caso: dict, nivel: str, ahora: datetime | None = None) -> dict:
    """Anota la alerta en el historial del caso (maximo 60) y el dia en `dias_alerta`."""
    ahora = ahora or datetime.now()
    alertas = list(caso.get("alertas") or [])[-59:] + [{"fecha": ahora.isoformat(timespec="minutes"), "nivel": nivel}]
    dias = sorted(set(caso.get("dias_alerta") or []) | {ahora.date().isoformat()})
    return dict(caso, alertas=alertas, dias_alerta=dias[-30:])


def dias_seguidos(caso: dict, hoy=None) -> int:
    """Cuantos dias habiles seguidos (terminando hoy) tuvo alertas el caso."""
    from datetime import date
    from .feriados import es_habil
    hoy = hoy or date.today()
    dias = {date.fromisoformat(d) for d in caso.get("dias_alerta") or []}
    if hoy not in dias:
        return 0
    n, d = 0, hoy
    while d in dias or (not es_habil(d) and n):
        if d in dias:
            n += 1
        d -= timedelta(days=1)
        if (hoy - d).days > 40:
            break
    return n


def _norm(t: str) -> str:
    from .priority import normalizar
    return " ".join(normalizar(t or "").split())


def rellamadas(nuevo: dict, previos: list, dias: int = 3, ahora: datetime | None = None) -> list:
    """Casos anteriores (Recordatorio) del mismo N° de caso o del mismo cliente en los ultimos `dias`."""
    ahora = ahora or datetime.now()
    limite = (ahora - timedelta(days=dias)).isoformat()
    num, cli = _norm(nuevo.get("numero")), _norm(nuevo.get("cliente"))
    out = []
    for r in previos:
        c = getattr(r, "caso", None) or {}
        if not c or c.get("creado", "") < limite:
            continue
        if (num and _norm(c.get("numero")) == num) or (cli and len(cli) >= 4 and _norm(c.get("cliente")) == cli):
            out.append(r)
    return out
