"""Descubrimiento de carpetas compartidas en el servidor de red (por defecto 10.10.100.12)."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from .config import SHARE_HOST_DEFAULT


def ruta_unc(host: str = SHARE_HOST_DEFAULT, recurso: str = "") -> str:
    host = host.strip().strip("\\/").replace("/", "")
    base = f"\\\\{host}"
    return f"{base}\\{recurso.strip(chr(92) + '/')}" if recurso else base + "\\"


_cache_hosts: dict[str, tuple[float, bool]] = {}
_cache_lock = threading.Lock()


def host_de(ruta: str) -> str:
    """Servidor de una ruta UNC (\\\\host\\recurso o //host/recurso); '' si es local."""
    r = (ruta or "").strip().replace("/", "\\")
    if not r.startswith("\\\\"):
        return ""
    return r[2:].split("\\", 1)[0]


def alcanzable(ruta: str, timeout: float = 1.5, ttl_ok: float = 30.0, ttl_mal: float = 60.0) -> bool:
    """Comprueba rapido (SMB, puerto 445) que el servidor de una ruta UNC responde.
    Windows puede tardar 20-60 s en fallar al tocar un \\\\servidor caido; esta prueba
    lo acota a `timeout` y recuerda el resultado para no repetirla en cada acceso."""
    host = host_de(ruta)
    if not host:
        return True                 # carpeta local o unidad mapeada
    ahora = time.time()
    with _cache_lock:
        previo = _cache_hosts.get(host.lower())
        if previo and ahora - previo[0] < (ttl_ok if previo[1] else ttl_mal):
            return previo[1]
    ok = False
    for puerto in (445, 139):
        try:
            with socket.create_connection((host, puerto), timeout=timeout):
                ok = True
                break
        except OSError:
            continue
    with _cache_lock:
        _cache_hosts[host.lower()] = (time.time(), ok)
    return ok


def olvidar_cache() -> None:
    with _cache_lock:
        _cache_hosts.clear()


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
    olvidar_cache()
    if not alcanzable(ruta):
        return False, f"El servidor {host_de(ruta)} no responde"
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
