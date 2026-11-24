"""
Traspaso por ausencia: «Vacaciones del 2 al 10». El dia de inicio Enaap reparte tus pendientes
(los que vencen durante la ausencia, los vencidos y los sin fecha; no las reuniones ni los que
se repiten) entre el equipo, o se los pasa a una persona. Al volver te devuelve lo que siga
pendiente. Todo queda anotado en <datos>/traspasos.json.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path


def a_fecha(txt: str) -> date | None:
    try:
        return date.fromisoformat(txt[:10])
    except (TypeError, ValueError):
        return None


def que_traspasar(recs: list, hasta: date) -> list:
    limite = datetime.combine(hasta, datetime.max.time())
    return [r for r in recs if r.pendiente and r.estado != "reasignado" and not r.es_reunion and not r.repetir
            and (r.dt is None or r.dt <= limite)]


def repartir(recs: list, personas: list[dict], cargas: dict | None = None, a: str = "auto") -> list[tuple]:
    """[(rec, persona)]. Con a=usuario, todo a esa persona; en auto, siempre al menos cargado."""
    if not personas:
        return []
    if a and a != "auto":
        destino = next((p for p in personas if p["usuario"] == a), None)
        return [(r, destino) for r in recs] if destino else []
    carga = {p["usuario"]: float((cargas or {}).get(p["usuario"], 0)) for p in personas}
    peso = {"critica": 3, "alta": 2, "media": 1, "baja": 1}
    out = []
    for r in sorted(recs, key=lambda r: -peso[r.prioridad]):        # lo pesado primero, para equilibrar
        p = min(personas, key=lambda p: (carga[p["usuario"]], p["usuario"]))
        carga[p["usuario"]] += peso[r.prioridad]
        out.append((r, p))
    return out


class Registro:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        try:
            self.items: list[dict] = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.items = []

    def guardar(self) -> None:
        try:
            self.ruta.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def anotar(self, rec, persona: dict) -> None:
        self.items.append({"id": rec.id, "titulo": rec.titulo, "a": persona["usuario"],
                           "a_nombre": persona.get("nombre") or persona["usuario"],
                           "fecha": datetime.now().isoformat(timespec="minutes"), "devuelto": False})

    def pendientes_de_devolver(self) -> list[dict]:
        return [x for x in self.items if not x.get("devuelto")]


def resumen(cfg) -> str:
    d, h = a_fecha(cfg.ausencia_desde), a_fecha(cfg.ausencia_hasta)
    if not (d and h and cfg.ausencia_estado):
        return ""
    motivo = f" ({cfg.ausencia_motivo})" if cfg.ausencia_motivo else ""
    return f"ausente del {d:%d/%m} al {h:%d/%m}{motivo}"


def debe_empezar(cfg, hoy: date) -> bool:
    d = a_fecha(cfg.ausencia_desde)
    return cfg.ausencia_estado == "programada" and d is not None and d <= hoy


def debe_terminar(cfg, hoy: date) -> bool:
    h = a_fecha(cfg.ausencia_hasta)
    return cfg.ausencia_estado == "activa" and h is not None and hoy > h


def regreso(cfg) -> date | None:
    h = a_fecha(cfg.ausencia_hasta)
    return h + timedelta(days=1) if h else None
