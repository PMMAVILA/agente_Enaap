"""
Lideres autorizados: lideres_autorizados.json en la carpeta de red.

  {"usuario": {"perfil": "supervisor" | "ejecutivo", "nombre": "...", "autorizado_por": "...", "fecha": "..."}}

  * Solo quien figura en la lista puede usar el perfil Supervisor o Ejecutivo (un ejecutivo
    autorizado tambien puede actuar como supervisor). Si alguien no autorizado se pone uno de esos
    perfiles, Enaap rechaza el cambio y vuelve a su perfil establecido.
  * Si la lista todavia no existe, rige lo anterior (roles.json o el perfil elegido) hasta que un
    ejecutivo la cree desde «Líderes autorizados».
  * Solo un ejecutivo autorizado la edita desde Enaap.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

ARCHIVO = "lideres_autorizados.json"
NIVEL = {"agente": 0, "supervisor": 1, "ejecutivo": 2}


def leer(raiz: Path | None) -> dict | None:
    """El listado, o None si no existe (todavia no se definio)."""
    from .storage import _leer_json
    if not raiz:
        return None
    p = Path(raiz) / ARCHIVO
    if not p.exists():
        return None
    d = _leer_json(p, None)
    if not isinstance(d, dict):
        return {}
    return {str(k).lower(): v for k, v in d.items() if isinstance(v, dict) and v.get("perfil") in NIVEL}


def guardar(raiz: Path, lista: dict, por: str) -> None:
    from .storage import _escribir_json
    ahora = datetime.now().isoformat(timespec="seconds")
    limpio = {}
    for u, d in lista.items():
        u = str(u).strip().lower()
        if u and d.get("perfil") in ("supervisor", "ejecutivo"):
            limpio[u] = {"perfil": d["perfil"], "nombre": d.get("nombre", ""), "autorizado_por": d.get("autorizado_por") or por,
                         "fecha": d.get("fecha") or ahora}
    _escribir_json(Path(raiz) / ARCHIVO, limpio)


def autorizado(lista: dict | None, usuario: str, perfil: str) -> bool:
    if perfil not in ("supervisor", "ejecutivo"):
        return True
    if lista is None:                     # sin lista definida: rige lo anterior
        return True
    d = lista.get((usuario or "").lower())
    return bool(d) and NIVEL.get(d.get("perfil"), 0) >= NIVEL[perfil]


def perfil_valido(lista: dict | None, usuario: str, solicitado: str, establecido: str = "agente") -> str:
    """El perfil que realmente puede usar: el solicitado si esta autorizado; si no, el establecido."""
    if autorizado(lista, usuario, solicitado):
        return solicitado
    if autorizado(lista, usuario, establecido):
        return establecido
    d = (lista or {}).get((usuario or "").lower())
    return d["perfil"] if d else "agente"


def puede_editar(lista: dict | None, usuario: str, perfil: str) -> bool:
    if lista is None:                     # la crea el primer ejecutivo
        return perfil == "ejecutivo"
    return autorizado(lista, usuario, "ejecutivo") and perfil == "ejecutivo"
