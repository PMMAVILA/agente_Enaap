"""
Avisos del supervisor: mensajes cortos que aparecen en el globo de Enaap del equipo (sin correo),
con confirmacion de lectura. Viajan por la carpeta compartida:

  <red>/AgenteEnaap/avisos/<id>.json            el aviso
  <red>/AgenteEnaap/avisos/leidos/<id>__<usuario>.json   quien lo leyo y cuando
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta


def nuevo(de: str, de_nombre: str, texto: str, para: list[str], urgente: bool = False, dias: int = 1) -> dict:
    """para: usuarios destinatarios; ["*"] = todos los que usan Enaap con esta carpeta."""
    ahora = datetime.now().replace(microsecond=0)
    return {"id": f"{ahora:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}", "de": de, "de_nombre": de_nombre,
            "texto": texto.strip()[:1000], "para": list(para) or ["*"], "urgente": bool(urgente),
            "creado": ahora.isoformat(), "expira": (ahora + timedelta(days=max(1, dias))).isoformat()}


def para_mi(avisos: list[dict], usuario: str, vistos) -> list[dict]:
    """Avisos dirigidos a mi que aun no vi (los mios no)."""
    usuario = usuario.lower()
    out = []
    for a in avisos:
        destinos = {str(x).lower() for x in a.get("para", [])}
        if a.get("de", "").lower() == usuario or a["id"] in vistos:
            continue
        if "*" in destinos or usuario in destinos:
            out.append(a)
    return sorted(out, key=lambda a: a.get("creado", ""))


def destinatarios_txt(a: dict, nombres: dict) -> str:
    para = a.get("para", [])
    if "*" in para:
        return "todo el equipo"
    return ", ".join(nombres.get(u, u) for u in para[:4]) + (f" y {len(para) - 4} más" if len(para) > 4 else "")
