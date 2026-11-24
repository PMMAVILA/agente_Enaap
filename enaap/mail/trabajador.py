"""
Proceso aparte para leer buzones de Thunderbird.

Analizar miles de correos en Python ocupa el interprete: si se hace en un hilo del mismo
programa, la interfaz y el avatar se traban (el GIL). En un proceso propio, con prioridad
baja, la lectura no afecta a la app aunque los buzones pesen varios GB. Las caches de
lectura incremental viven en ese proceso, que se mantiene abierto entre revisiones.
"""

from __future__ import annotations

import os
import sys
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

_POOL = None
_LOCK = threading.Lock()


def _bajar_prioridad():
    try:
        if sys.platform == "win32":
            import ctypes
            k32 = ctypes.windll.kernel32
            k32.SetPriorityClass(k32.GetCurrentProcess(), 0x00004000)      # BELOW_NORMAL
        else:
            os.nice(10)
    except Exception:
        pass


def _leer(perfil, cuenta, nombre, todas, n, dias, solo_bandeja):
    from .thunderbird import LectorThunderbird
    lector = LectorThunderbird(perfil, cuenta, nombre, todas, en_proceso=False)
    correos = lector.ultimos(n, dias, solo_bandeja=solo_bandeja)
    return correos, lector.estadisticas, lector._ubic


def _leer_outlook(cuentas, nombres, todas, n, dias, solo_bandeja):
    from .outlook import LectorOutlook
    lector = LectorOutlook(cuentas, nombres, todas, en_proceso=False)
    try:
        correos = lector.ultimos(n, dias, solo_bandeja=solo_bandeja)
        return correos, lector.estadisticas
    finally:
        try:
            import pythoncom
            lector._ns = None
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _enviados(perfil, cuenta, nombre, dias):
    from .thunderbird import LectorThunderbird
    lector = LectorThunderbird(perfil, cuenta, nombre, True, en_proceso=False)
    return lector.enviados(dias), lector._ubic


def _enviados_outlook(cuentas, nombres, dias):
    from .outlook import LectorOutlook
    lector = LectorOutlook(cuentas, nombres, True, en_proceso=False)
    try:
        return lector.enviados(dias)
    finally:
        try:
            import pythoncom
            lector._ns = None
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _ejecutar(fn, *args):
    """Ejecuta `fn` en el proceso trabajador; si no se puede, en este mismo."""
    global _POOL
    with _LOCK:
        if _POOL is None:
            import multiprocessing
            _POOL = ProcessPoolExecutor(max_workers=1, initializer=_bajar_prioridad,
                                        mp_context=multiprocessing.get_context("spawn"))
        pool = _POOL
    try:
        return pool.submit(fn, *args).result(timeout=900)
    except (BrokenProcessPool, OSError, RuntimeError):
        with _LOCK:
            _POOL = None
        return fn(*args)


def leer_en_proceso(perfil, cuenta, nombre, todas, n, dias, solo_bandeja):
    return _ejecutar(_leer, perfil, cuenta, nombre, todas, n, dias, solo_bandeja)


def leer_outlook_en_proceso(cuentas, nombres, todas, n, dias, solo_bandeja):
    return _ejecutar(_leer_outlook, list(cuentas), dict(nombres), todas, n, dias, solo_bandeja)


def enviados_en_proceso(perfil, cuenta, nombre, dias):
    return _ejecutar(_enviados, perfil, cuenta, nombre, dias)


def enviados_outlook_en_proceso(cuentas, nombres, dias):
    return _ejecutar(_enviados_outlook, list(cuentas), dict(nombres), dias)


def cerrar():
    global _POOL
    with _LOCK:
        if _POOL is not None:
            _POOL.shutdown(wait=False, cancel_futures=True)
            _POOL = None
