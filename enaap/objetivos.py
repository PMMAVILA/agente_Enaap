"""Objetivos de la semana: hasta 5 por semana, con tareas vinculadas y avance."""

from __future__ import annotations

import json
import uuid
from datetime import date, timedelta
from pathlib import Path


def semana_de(d: date | None = None) -> str:
    d = d or date.today()
    return (d - timedelta(days=d.weekday())).isoformat()


class Objetivos:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        try:
            self.datos: dict[str, list] = json.loads(self.ruta.read_text(encoding="utf-8"))
        except Exception:
            self.datos = {}

    def guardar(self) -> None:
        semanas = sorted(self.datos)[-26:]
        self.datos = {k: self.datos[k] for k in semanas}
        try:
            self.ruta.write_text(json.dumps(self.datos, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def de(self, semana: str | None = None) -> list[dict]:
        return self.datos.get(semana or semana_de(), [])

    def poner(self, textos: list[str], semana: str | None = None) -> list[dict]:
        semana = semana or semana_de()
        previos = {o["texto"]: o for o in self.de(semana)}
        nuevos = []
        for t in [x.strip() for x in textos if x and x.strip()][:5]:
            o = previos.get(t) or {"id": uuid.uuid4().hex[:10], "texto": t[:160], "hecho": False}
            nuevos.append(o)
        self.datos[semana] = nuevos
        self.guardar()
        return nuevos

    def marcar(self, oid: str, hecho: bool, semana: str | None = None) -> None:
        for o in self.de(semana):
            if o["id"] == oid:
                o["hecho"] = hecho
        self.guardar()


def avance(objetivo: dict, recs: list) -> tuple[int, int, float]:
    """(hechas, total, porcentaje). Si no tiene tareas vinculadas, cuenta la marca manual."""
    tareas = [r for r in recs if getattr(r, "objetivo", "") == objetivo["id"] and r.estado != "reasignado"]
    if not tareas:
        return (1 if objetivo.get("hecho") else 0), 1, 100.0 if objetivo.get("hecho") else 0.0
    hechas = sum(1 for r in tareas if not r.pendiente)
    pct = 100.0 if objetivo.get("hecho") else round(100 * hechas / len(tareas))
    return hechas, len(tareas), pct
