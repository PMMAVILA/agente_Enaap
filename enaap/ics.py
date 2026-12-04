"""Lectura minima de convocatorias iCalendar (text/calendar) sin dependencias."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional


def _desplegar(texto: str) -> list[str]:
    lineas: list[str] = []
    for ln in texto.replace("\r\n", "\n").split("\n"):
        if ln.startswith((" ", "\t")) and lineas:
            lineas[-1] += ln[1:]
        else:
            lineas.append(ln)
    return lineas


def _fecha(valor: str, params: str) -> Optional[datetime]:
    v = valor.strip()
    try:
        if "VALUE=DATE" in params.upper() and len(v) == 8:
            return datetime.strptime(v, "%Y%m%d")
        if v.endswith("Z"):
            d = datetime.strptime(v, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            return d.astimezone().replace(tzinfo=None)      # a hora local
        return datetime.strptime(v[:15], "%Y%m%dT%H%M%S")    # hora "flotante"/TZID
    except ValueError:
        return None


def _texto(v: str) -> str:
    return v.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").strip()


def parsear_convocatoria(texto: str) -> Optional[dict]:
    """Devuelve {uid, titulo, inicio, fin, lugar, organizador, metodo} del primer VEVENT."""
    metodo = ""
    ev: dict = {}
    dentro = False
    for ln in _desplegar(texto):
        if ":" not in ln:
            continue
        nombre, valor = ln.split(":", 1)
        clave, _, params = nombre.partition(";")
        clave = clave.upper()
        if clave == "METHOD":
            metodo = valor.strip().upper()
        elif clave == "BEGIN" and valor.strip().upper() == "VEVENT":
            dentro = True
        elif clave == "END" and valor.strip().upper() == "VEVENT":
            break
        elif dentro:
            if clave == "UID":
                ev["uid"] = valor.strip()
            elif clave == "SUMMARY":
                ev["titulo"] = _texto(valor)
            elif clave == "DTSTART":
                ev["inicio"] = _fecha(valor, params)
            elif clave == "DTEND":
                ev["fin"] = _fecha(valor, params)
            elif clave == "DURATION" and "inicio" in ev:
                ev["fin"] = ev["inicio"] + _duracion(valor)
            elif clave == "LOCATION":
                ev["lugar"] = _texto(valor)
            elif clave == "ORGANIZER":
                ev["organizador"] = valor.replace("mailto:", "").replace("MAILTO:", "").strip()
            elif clave == "DESCRIPTION":
                ev["descripcion"] = _texto(valor)[:2000]
    if not ev.get("inicio"):
        return None
    ev.setdefault("titulo", "(Reunión)")
    ev.setdefault("fin", ev["inicio"] + timedelta(hours=1))
    ev["metodo"] = metodo or "REQUEST"
    return ev


def _duracion(v: str) -> timedelta:
    import re
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?", v.strip())
    if not m:
        return timedelta(hours=1)
    d, h, mi = (int(x) if x else 0 for x in m.groups())
    return timedelta(days=d, hours=h, minutes=mi)
