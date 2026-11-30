"""Escritura segura de archivos en Windows (sin dependencias del resto de Enaap)."""

from __future__ import annotations

import os
import threading
import time
import uuid
from pathlib import Path


def escribir_texto(destino: Path, texto: str, intentos: int = 12) -> None:
    """Escribe en un temporal unico (proceso + hilo + escritura) y lo pone en lugar del destino.
    En Windows el reemplazo falla con «Acceso denegado» (WinError 5) si en ese instante el antivirus,
    OneDrive, el indexador u otro hilo tienen abierto el archivo: se reintenta unos segundos."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(f".{destino.name}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(texto, encoding="utf-8")
    try:
        for k in range(intentos):
            try:
                os.replace(tmp, destino)
                return
            except PermissionError:
                if k == intentos - 1:
                    raise
                time.sleep(min(0.05 * (k + 1), 0.4))       # ~2,5 s en total
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
