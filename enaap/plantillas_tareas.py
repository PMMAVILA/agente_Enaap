"""
Plantillas de tareas: un proceso que se repite (p. ej. «Cierre de mes») como lista de tareas con
responsable, plazo relativo y prioridad. Al aplicarla se crean todas: las mias en mi agenda,
las de otra persona asignadas en la suya y las «automático» a quien tenga menos carga.

Se guardan en <datos>/plantillas_tareas.json y, si hay carpeta de red, en
<red>/AgenteEnaap/plantillas_tareas.json para que todo el equipo las use.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

DEFECTO = [
    {"nombre": "Cierre de mes", "descripcion": "Tareas de cierre contable y administrativo", "tareas": [
        {"titulo": "Conciliar cuentas bancarias", "responsable": "auto", "dias": 0, "hora": "10:00", "prioridad": "alta"},
        {"titulo": "Revisar facturas pendientes", "responsable": "auto", "dias": 0, "hora": "15:00", "prioridad": "media"},
        {"titulo": "Validar planilla", "responsable": "auto", "dias": 1, "hora": "10:00", "prioridad": "alta"},
        {"titulo": "Consolidar reporte de cierre", "responsable": "", "dias": 2, "hora": "12:00", "prioridad": "critica"},
        {"titulo": "Enviar cierre a gerencia", "responsable": "", "dias": 3, "hora": "09:00", "prioridad": "alta"},
    ]},
    {"nombre": "Ingreso de personal nuevo", "descripcion": "Bienvenida y accesos", "tareas": [
        {"titulo": "Crear usuario y correo", "responsable": "auto", "dias": 0, "hora": "09:00", "prioridad": "alta"},
        {"titulo": "Preparar equipo de cómputo", "responsable": "auto", "dias": 0, "hora": "11:00", "prioridad": "media"},
        {"titulo": "Inducción al área", "responsable": "", "dias": 1, "hora": "10:00", "prioridad": "media"},
        {"titulo": "Revisión de la primera semana", "responsable": "", "dias": 7, "hora": "16:00", "prioridad": "baja"},
    ]},
]


@dataclass
class Asignacion:
    titulo: str
    usuario: str              # "" = yo
    nombre: str
    fecha: datetime
    prioridad: str


def _dia_habil(d: date, dias: int) -> date:
    """`dias` dias habiles despues de d (0 = el mismo dia, o el siguiente habil si cae en fin de semana)."""
    while d.weekday() >= 5:
        d += timedelta(days=1)
    n = 0
    while n < dias:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return d


def planificar(plantilla: dict, base: date, personas: list[dict], cargas: dict, yo: tuple[str, str]) -> list[Asignacion]:
    """Resuelve responsables y fechas. personas: [{usuario, nombre}] del equipo."""
    carga = {p["usuario"]: float(cargas.get(p["usuario"], 0)) for p in personas}
    nombres = {p["usuario"]: p.get("nombre") or p["usuario"] for p in personas}
    peso = {"critica": 3, "alta": 2, "media": 1, "baja": 1}
    out = []
    for t in plantilla.get("tareas", []):
        try:
            h, m = (int(x) for x in str(t.get("hora") or "09:00").split(":")[:2])
        except ValueError:
            h, m = 9, 0
        fecha = datetime.combine(_dia_habil(base, int(t.get("dias") or 0)), time(h, m))
        quien = t.get("responsable") or ""
        prioridad = t.get("prioridad") if t.get("prioridad") in peso else "media"
        if quien == "auto":
            if carga:
                quien = min(carga, key=lambda u: (carga[u], u))
                carga[quien] += peso[prioridad]
            else:
                quien = ""
        if quien and quien not in nombres:
            quien = ""                                      # esa persona ya no esta: me la quedo
        out.append(Asignacion(t["titulo"], quien, nombres.get(quien, yo[1]) if quien else yo[1], fecha, prioridad))
    return out


class Plantillas:
    def __init__(self, ruta: Path, ruta_red: Path | None = None):
        self.ruta, self.ruta_red = ruta, ruta_red
        self.items = self._leer(ruta) or [json.loads(json.dumps(d)) for d in DEFECTO]
        self.compartidas: list[dict] = []
        if ruta_red is not None:
            propios = {p["nombre"] for p in self.items}
            self.compartidas = [p for p in (self._leer(ruta_red) or []) if p["nombre"] not in propios]

    @staticmethod
    def _leer(ruta: Path) -> list[dict]:
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            return [d for d in datos if d.get("nombre") and isinstance(d.get("tareas"), list)]
        except (OSError, ValueError):
            return []

    def todas(self) -> list[dict]:
        return self.items + self.compartidas

    def guardar(self, compartir: bool = False) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")
        if compartir and self.ruta_red is not None:
            try:
                previas = {p["nombre"]: p for p in self._leer(self.ruta_red)}
                previas.update({p["nombre"]: p for p in self.items})
                self.ruta_red.parent.mkdir(parents=True, exist_ok=True)
                self.ruta_red.write_text(json.dumps(list(previas.values()), ensure_ascii=False, indent=1),
                                         encoding="utf-8")
            except OSError:
                pass

    def buscar(self, nombre: str) -> dict | None:
        return next((p for p in self.todas() if p["nombre"].lower() == nombre.lower()), None)
