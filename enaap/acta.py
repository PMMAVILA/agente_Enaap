"""
Acta de reunion: al terminar una reunion Enaap ofrece anotar acuerdos y tareas. Las tareas se
crean solas (las mias en mi agenda; las de otra persona del equipo, asignadas en la red) y el
acta se guarda como texto en <datos>/actas y, si hay carpeta de red, en <red>/AgenteEnaap/actas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta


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
