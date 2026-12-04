"""
Calendario de Thunderbird (Lightning) para "Mi agenda".

Thunderbird guarda sus calendarios en el perfil:
  calendar-data/local.sqlite   calendarios locales ("Inicio", etc.)
  calendar-data/cache.sqlite   copia local de calendarios remotos (CalDAV, Google suscrito)
Tablas: cal_events (titulo, inicio/fin en microsegundos), cal_properties (LOCATION...),
cal_recurrence (RRULE/EXDATE). Los nombres de los calendarios estan en prefs.js
(calendar.registry.<id>.name).

Thunderbird mantiene esas bases abiertas: se copian (con su -wal) a una carpeta
temporal y se leen en solo lectura, sin riesgo para los datos de Thunderbird.

Para que los eventos de Enaap aparezcan en Thunderbird no se escribe en su base ni se usa
su asistente de importacion: Enaap mantiene UN archivo de calendario (enaap_calendario.ics) y
lo suscribe una sola vez en el perfil como calendario «Agente Enaap» (de solo lectura, archivo
local que Thunderbird vuelve a leer cada minuto). La suscripcion se escribe en user.js, asi que
Thunderbird la toma la proxima vez que se abre.
"""

from __future__ import annotations

import re
import shutil
import sqlite3
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ALLDAY = 8


def _local(us: int, tz: str | None) -> datetime:
    if not tz or tz == "floating":       # hora "de pared": guardada como si fuera UTC
        return datetime(1970, 1, 1) + timedelta(microseconds=us)
    d = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=us)
    return d.astimezone().replace(tzinfo=None)


def nombres_calendarios(perfil: Path) -> dict[str, dict]:
    """{cal_id: {"nombre", "deshabilitado"}} desde prefs.js."""
    out: dict[str, dict] = {}
    try:
        texto = (perfil / "prefs.js").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return out
    for cid, clave, valor in re.findall(
            r'user_pref\("calendar\.registry\.([^.]+)\.(name|disabled)",\s*(.+?)\);', texto):
        d = out.setdefault(cid, {"nombre": "", "deshabilitado": False})
        valor = valor.strip()
        if clave == "name":
            d["nombre"] = valor.strip('"').encode().decode("unicode_escape", "ignore") \
                if "\\u" in valor else valor.strip('"')
        else:
            d["deshabilitado"] = valor == "true"
    return out


def _copiar_db(db: Path, destino: Path) -> Path | None:
    if not db.is_file():
        return None
    copia = destino / f"{db.parent.parent.name}_{db.name}"
    shutil.copy2(db, copia)
    for extra in ("-wal", "-shm"):
        if Path(str(db) + extra).is_file():
            shutil.copy2(str(db) + extra, str(copia) + extra)
    return copia


def _ocurrencias(ini: datetime, fin: datetime, reglas: list[str], desde: datetime,
                 hasta: datetime) -> list[datetime]:
    """Expande RRULE/RDATE/EXDATE con dateutil (si falta, solo la primera)."""
    rrules = [r for r in reglas if r.upper().startswith(("RRULE", "RDATE", "EXDATE", "EXRULE"))]
    if not rrules:
        return [ini]
    try:
        from dateutil.rrule import rrulestr
        texto = "\n".join(r if ":" in r else f"RRULE:{r}" for r in rrules)
        regla = rrulestr(texto, dtstart=ini, forceset=True, ignoretz=True)
        dur = fin - ini
        return list(regla.between(desde - dur, hasta, inc=True))[:500]
    except Exception:
        return [ini]


def leer_perfil(perfil: Path, desde: datetime, hasta: datetime) -> list[dict]:
    nombres = nombres_calendarios(perfil)
    eventos: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="enaap_cal_") as tmp:
        for nombre_db in ("local.sqlite", "cache.sqlite"):
            copia = _copiar_db(perfil / "calendar-data" / nombre_db, Path(tmp))
            if not copia:
                continue
            try:
                con = sqlite3.connect(f"file:{copia}?mode=ro", uri=True)
            except sqlite3.Error:
                continue
            try:
                eventos += _leer_db(con, nombres, desde, hasta)
            except sqlite3.Error:
                pass
            finally:
                con.close()
    return eventos


def _leer_db(con, nombres, desde, hasta) -> list[dict]:
    cur = con.cursor()
    props: dict[tuple, dict] = {}
    for item, cal, rid, clave, valor in cur.execute(
            "SELECT item_id, cal_id, recurrence_id, key, value FROM cal_properties "
            "WHERE key IN ('LOCATION','DESCRIPTION','STATUS')"):
        props.setdefault((cal, item, rid), {})[clave] = valor
    reglas: dict[tuple, list[str]] = {}
    try:
        for item, cal, ical in cur.execute("SELECT item_id, cal_id, icalString FROM cal_recurrence"):
            reglas.setdefault((cal, item), []).append(ical.strip())
    except sqlite3.Error:
        pass
    filas = cur.execute("SELECT cal_id, id, title, flags, event_start, event_end, event_start_tz, "
                        "event_end_tz, recurrence_id, recurrence_id_tz FROM cal_events").fetchall()
    excepciones: dict[tuple, set] = {}
    for cal, uid, *_, rid, rid_tz in filas:
        if rid is not None:
            excepciones.setdefault((cal, uid), set()).add(_local(rid, rid_tz))
    out = []
    for cal, uid, titulo, flags, s, e, stz, etz, rid, _rtz in filas:
        info = nombres.get(cal, {})
        if info.get("deshabilitado") or s is None:
            continue
        if nombres and cal not in nombres:       # calendario borrado en Thunderbird: sus datos quedan
            continue                             # en la base, pero ya no existe para el usuario
        ini, fin = _local(s, stz), _local(e if e is not None else s, etz or stz)
        p = props.get((cal, uid, rid), {})
        if p.get("STATUS", "").upper() == "CANCELLED":
            continue
        if rid is None:
            starts = _ocurrencias(ini, fin, reglas.get((cal, uid), []), desde, hasta)
            starts = [x for x in starts if x not in excepciones.get((cal, uid), set())]
        else:
            starts = [ini]                       # una ocurrencia modificada
        for st in starts:
            fn = st + (fin - ini)
            if fn < desde or st > hasta:
                continue
            out.append({"id": f"tb:{cal}:{uid}:{st:%Y%m%d%H%M}", "uid": uid, "titulo": titulo or "(sin título)",
                        "inicio": st, "fin": fn, "todo_el_dia": bool((flags or 0) & ALLDAY),
                        "lugar": p.get("LOCATION", "") or "", "detalle": p.get("DESCRIPTION", "") or "",
                        "calendario": info.get("nombre") or "Thunderbird", "fuente": "thunderbird"})
    return out


def leer_eventos(perfiles: list[Path], desde: datetime, hasta: datetime) -> list[dict]:
    vistos, out = set(), []
    for perfil in perfiles:
        for ev in leer_perfil(Path(perfil), desde, hasta):
            if ev["id"] not in vistos:
                vistos.add(ev["id"])
                out.append(ev)
    return sorted(out, key=lambda e: e["inicio"])


# --------------------------------------------------------------------------- escribir (.ics)
def _ics_fecha(d: datetime) -> str:
    local = d.replace(tzinfo=datetime.now().astimezone().tzinfo) if d.tzinfo is None else d
    return local.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _esc(t: str) -> str:
    return (t or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_de_reunion(titulo: str, inicio: datetime, fin: datetime, aviso_min: int = 10,
                   lugar: str = "", detalle: str = "", uid: str = "") -> str:
    uid = uid or f"{uuid.uuid4().hex}@agente-enaap"
    lineas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Agente Enaap//ES", "METHOD:PUBLISH",
              "BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{_ics_fecha(datetime.now())}",
              f"DTSTART:{_ics_fecha(inicio)}", f"DTEND:{_ics_fecha(fin)}", f"SUMMARY:{_esc(titulo)}"]
    if lugar:
        lineas.append(f"LOCATION:{_esc(lugar)}")
    lineas.append(f"DESCRIPTION:{_esc((detalle + chr(10) + '[Agente Enaap]').strip())}")
    lineas += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(titulo)}",
               f"TRIGGER:-PT{max(0, int(aviso_min))}M", "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lineas) + "\r\n"


# --------------------------------------------------------------------------- calendario suscrito
ID_CAL = "agente-enaap"
NOMBRE_CAL = "Agente Enaap"
_INICIO, _FIN = "// --- Agente Enaap: calendario (no editar) ---", "// --- fin Agente Enaap ---"


def ics_calendario(eventos: list[dict]) -> str:
    """eventos: [{"uid", "titulo", "inicio", "fin", "lugar", "detalle"}] -> VCALENDAR completo."""
    lineas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Agente Enaap//ES", "CALSCALE:GREGORIAN",
              f"X-WR-CALNAME:{NOMBRE_CAL}"]
    for e in eventos:
        lineas += ["BEGIN:VEVENT", f"UID:{e['uid']}", f"DTSTAMP:{_ics_fecha(e.get('actualizado') or e['inicio'])}",
                   f"DTSTART:{_ics_fecha(e['inicio'])}", f"DTEND:{_ics_fecha(e['fin'])}",
                   f"SUMMARY:{_esc(e['titulo'])}"]
        if e.get("lugar"):
            lineas.append(f"LOCATION:{_esc(e['lugar'])}")
        lineas.append(f"DESCRIPTION:{_esc(((e.get('detalle') or '') + chr(10) + '[Agente Enaap]').strip())}")
        lineas.append("END:VEVENT")
    lineas.append("END:VCALENDAR")
    return "\r\n".join(lineas) + "\r\n"


def suscrito(perfil: Path) -> bool:
    """True si Thunderbird ya tiene el calendario «Agente Enaap» registrado (prefs.js)."""
    try:
        texto = (Path(perfil) / "prefs.js").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return f'calendar.registry.{ID_CAL}.uri' in texto


def _prefs(ruta_ics: Path) -> list[str]:
    uri = Path(ruta_ics).resolve().as_uri()
    valores = {"type": '"ics"', "uri": f'"{uri}"', "name": f'"{NOMBRE_CAL}"', "color": '"#188A5C"',
               "readOnly": "true", "cache.enabled": "false", "refreshInterval": '"1"', "disabled": "false",
               "suppressAlarms": "true", "calendar-main-in-composite": "true", "imip.identity.disabled": "true"}
    return [f'user_pref("calendar.registry.{ID_CAL}.{k}", {v});' for k, v in valores.items()]


def suscribir(perfil: Path, ruta_ics: Path) -> bool:
    """Escribe (o actualiza) la suscripcion en user.js del perfil. True si cambio algo."""
    ujs = Path(perfil) / "user.js"
    try:
        actual = ujs.read_text(encoding="utf-8", errors="ignore") if ujs.exists() else ""
    except OSError:
        return False
    bloque = "\n".join([_INICIO] + _prefs(ruta_ics) + [_FIN])
    if _INICIO in actual and _FIN in actual:
        a, b = actual.index(_INICIO), actual.index(_FIN) + len(_FIN)
        nuevo = actual[:a] + bloque + actual[b:]
    else:
        nuevo = (actual.rstrip() + "\n\n" if actual.strip() else "") + bloque + "\n"
    if nuevo == actual:
        return False
    try:
        tmp = ujs.with_name("user.js.enaap")
        tmp.write_text(nuevo, encoding="utf-8")
        tmp.replace(ujs)
    except OSError:
        return False
    return True


def thunderbird_abierto() -> bool:
    import subprocess
    import sys
    if sys.platform != "win32":
        return False
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq thunderbird.exe", "/NH"], capture_output=True,
                           text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "thunderbird.exe" in r.stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return False
