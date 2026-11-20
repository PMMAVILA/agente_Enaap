"""Descubrimiento de carpetas compartidas en el servidor de red (por defecto 10.10.100.12)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .config import SHARE_HOST_DEFAULT


def ruta_unc(host: str = SHARE_HOST_DEFAULT, recurso: str = "") -> str:
    host = host.strip().strip("\\/").replace("/", "")
    base = f"\\\\{host}"
    return f"{base}\\{recurso.strip(chr(92) + '/')}" if recurso else base + "\\"


def listar_recursos(host: str = SHARE_HOST_DEFAULT, timeout: float = 8.0) -> list[str]:
    """Nombres de recursos compartidos de disco del host (usa `net view`, solo Windows)."""
    if sys.platform != "win32":
        return []
    try:
        salida = subprocess.run(["net", "view", f"\\\\{host}", "/all"], capture_output=True,
                                text=True, timeout=timeout,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return parsear_net_view(salida)


def parsear_net_view(salida: str) -> list[str]:
    recursos, en_tabla = [], False
    for ln in salida.splitlines():
        if ln.startswith("----"):
            en_tabla = True
            continue
        if not en_tabla or not ln.strip():
            continue
        partes = ln.split()
        if len(partes) >= 2 and partes[1].lower() in ("disk", "disco"):
            recursos.append(partes[0])
        elif ln.lower().startswith(("the command", "se ha completado", "el comando")):
            break
    return [r for r in recursos if not r.endswith("$")]


def accesible(ruta: str) -> tuple[bool, str]:
    try:
        p = Path(ruta)
        if not p.is_dir():
            return False, "No se encuentra la carpeta"
        prueba = p / f".enaap_prueba_{os.getpid()}"
        prueba.write_text("ok", encoding="utf-8")
        prueba.unlink()
        return True, "Carpeta accesible con permiso de escritura"
    except PermissionError:
        return False, "Sin permiso de escritura"
    except OSError as e:
        return False, str(e)
