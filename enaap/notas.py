"""Notas rapidas: Ctrl+K → «nota: llamar a TI por la impresora». Se guardan en <datos>/notas.json."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path


class Notas:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        try:
            self.items: list[dict] = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.items = []

    def guardar(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")

    def agregar(self, texto: str) -> dict:
        n = {"id": uuid.uuid4().hex[:10], "texto": texto.strip()[:4000],
             "fecha": datetime.now().isoformat(timespec="minutes")}
        self.items.insert(0, n)
        self.guardar()
        return n

    def borrar(self, nid: str) -> None:
        self.items = [n for n in self.items if n["id"] != nid]
        self.guardar()

    def editar(self, nid: str, texto: str) -> None:
        for n in self.items:
            if n["id"] == nid:
                n["texto"] = texto.strip()[:4000]
        self.guardar()


def es_nota(texto: str) -> str | None:
    """«nota: comprar toner» / «anotar …» -> el texto de la nota."""
    t = texto.strip()
    for pref in ("nota:", "nota ", "anotar:", "anotar ", "apunte:"):
        if t.lower().startswith(pref):
            return t[len(pref):].strip() or None
    return None
