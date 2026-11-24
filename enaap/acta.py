"""
Acta de reunion: al terminar una reunion Enaap ofrece anotar acuerdos y tareas. Las tareas se
crean solas (las mias en mi agenda; las de otra persona del equipo, asignadas en la red) y el
acta se guarda como texto en <datos>/actas y, si hay carpeta de red, en <red>/AgenteEnaap/actas.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path


@dataclass
class TareaActa:
    titulo: str
    responsable: str = ""          # usuario ("" = yo)
    responsable_nombre: str = ""
    fecha: datetime | None = None
    prioridad: str = "media"


@dataclass
class Acta:
    titulo: str
    inicio: datetime
    asistentes: str = ""
    acuerdos: str = ""
    tareas: list = field(default_factory=list)
    autor: str = ""

    @property
    def id(self) -> str:
        return f"{self.inicio:%Y%m%d%H%M}-{hashlib.sha1(self.titulo.encode()).hexdigest()[:6]}"

    @property
    def base(self) -> str:
        return base_de(self.titulo)

    def nombre_archivo(self) -> str:
        limpio = re.sub(r"[^\w\- ]+", "", self.titulo, flags=re.U).strip().replace(" ", "_")[:50] or "reunion"
        return f"{self.inicio:%Y-%m-%d_%H%M}_{limpio}.md"

    def texto(self) -> str:
        filas = [f"# Acta: {self.titulo}", "",
                 f"- Fecha: {self.inicio:%d/%m/%Y %H:%M}",
                 f"- Registrada por: {self.autor}"]
        if self.asistentes.strip():
            filas.append(f"- Asistentes: {self.asistentes.strip()}")
        filas += ["", "## Acuerdos", ""]
        acuerdos = [x.strip(" -•\t") for x in self.acuerdos.splitlines() if x.strip()]
        filas += [f"- {x}" for x in acuerdos] or ["- (sin acuerdos registrados)"]
        filas += ["", "## Tareas", ""]
        if self.tareas:
            for t in self.tareas:
                quien = t.responsable_nombre or "yo"
                cuando = f" · para el {t.fecha:%d/%m %H:%M}" if t.fecha else ""
                filas.append(f"- [ ] {t.titulo} — {quien}{cuando} · prioridad {t.prioridad}")
        else:
            filas.append("- (sin tareas)")
        return "\n".join(filas) + "\n"


def terminadas(reuniones: list[dict], ahora: datetime, ya, ventana_min: int = 20) -> list[dict]:
    """Reuniones que terminaron hace menos de `ventana_min` y aun no se ofrecieron.
    reuniones: dicts con id, titulo, inicio, fin (opcional: 1 h si falta)."""
    out = []
    for r in reuniones:
        fin = r.get("fin") or (r["inicio"] + timedelta(hours=1))
        clave = f"{r['id']}|{r['inicio']:%Y%m%d%H%M}"
        if clave in ya or not (fin <= ahora <= fin + timedelta(minutes=ventana_min)):
            continue
        out.append(dict(r, fin=fin, clave=clave))
    return out


# --------------------------------------------------------------------------- seguimiento entre actas
def base_de(titulo: str) -> str:
    """Clave para reconocer «la misma reunion» otra semana (sin fechas ni palabras vacias)."""
    from .preparar import palabras_clave
    return " ".join(sorted(k for k in palabras_clave(titulo) if not k.isdigit()))


class IndiceActas:
    """datos/actas/indice.json: cada acta con las tareas que creo (ids de recordatorio)."""

    def __init__(self, ruta: Path):
        self.ruta = ruta
        try:
            self.actas: list[dict] = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.actas = []

    def agregar(self, acta: "Acta", archivo: str, tareas: list[dict]) -> None:
        self.actas = [a for a in self.actas if a["id"] != acta.id]
        self.actas.append({"id": acta.id, "titulo": acta.titulo, "base": acta.base,
                           "inicio": acta.inicio.isoformat(timespec="minutes"), "archivo": archivo,
                           "acuerdos": len([x for x in acta.acuerdos.splitlines() if x.strip()]), "tareas": tareas})
        self.actas = self.actas[-500:]
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            self.ruta.write_text(json.dumps(self.actas, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def anterior(self, titulo: str, antes_de: datetime) -> dict | None:
        """La ultima acta de la misma reunion, anterior a `antes_de`."""
        base = base_de(titulo)
        if not base:
            return None
        previas = [a for a in self.actas if a.get("base") == base and a["inicio"] < antes_de.isoformat(timespec="minutes")]
        return max(previas, key=lambda a: a["inicio"]) if previas else None

    def de_la_semana(self, desde: datetime) -> list[dict]:
        return sorted((a for a in self.actas if a["inicio"] >= desde.isoformat(timespec="minutes")),
                      key=lambda a: a["inicio"])


def estado_tareas(entrada: dict, mis_recs: list, agendas: dict) -> list[dict]:
    """Cada tarea del acta con su estado: hecha | pendiente | ? (no visible desde aqui)."""
    propias = {r.id: r for r in mis_recs}
    out = []
    for t in entrada.get("tareas", []):
        r = propias.get(t["id"]) or next((x for x in agendas.get(t.get("responsable", ""), []) if x.id == t["id"]), None)
        estado = "?" if r is None else ("pendiente" if r.pendiente else "hecha")
        out.append(dict(t, estado=estado, vencida=bool(r and r.vencido)))
    return out
