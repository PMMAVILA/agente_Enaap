"""Reconocimientos («¡Bien hecho!») entre compañeros, en la carpeta de red: reconocimientos/<id>.json."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

CARPETA = "reconocimientos"
FRASES = ["¡Bien hecho!", "¡Gracias por el apoyo!", "¡Gran trabajo!", "¡Excelente gestión!", "¡Te pasaste!"]


def nuevo(de: str, de_nombre: str, para: str, para_nombre: str, texto: str, tarea: str = "") -> dict:
    return {"id": uuid.uuid4().hex, "de": de, "de_nombre": de_nombre, "para": para, "para_nombre": para_nombre,
            "texto": (texto or FRASES[0]).strip()[:300], "tarea": tarea[:200],
            "fecha": datetime.now().isoformat(timespec="seconds")}


def publicar(raiz: Path, r: dict) -> None:
    d = Path(raiz) / CARPETA
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f"{r['id']}.tmp"
    tmp.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    tmp.replace(d / f"{r['id']}.json")


def leer(raiz: Path, dias: int = 30) -> list[dict]:
    d = Path(raiz) / CARPETA
    if not d.is_dir():
        return []
    limite = (datetime.now() - timedelta(days=dias)).isoformat()
    out = []
    for p in d.glob("*.json"):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(r, dict) and r.get("fecha", "") >= limite:
            out.append(r)
    return sorted(out, key=lambda r: r["fecha"])


def de_la_semana(items: list[dict], hoy: date | None = None) -> dict[str, int]:
    hoy = hoy or date.today()
    lunes = (hoy - timedelta(days=hoy.weekday())).isoformat()
    cuenta: dict[str, int] = {}
    for r in items:
        if r.get("fecha", "") >= lunes:
            cuenta[r["para"]] = cuenta.get(r["para"], 0) + 1
    return cuenta
