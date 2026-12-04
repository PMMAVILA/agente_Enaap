"""
Estado de Enaap: que funciona y que no, en un solo lugar.

Antes, cuando una lectura fallaba (Google, Thunderbird, la carpeta de red…), el error quedaba en el registro
y nadie lo veia: «las agendas no se actualizan» costaba horas de adivinar. Ahora cada componente informa aqui
si su ultima vuelta salio bien o mal, con el detalle. Se ve en Configuracion → Estado de Enaap, el avatar avisa
si algo falla varias veces seguidas, y «Exportar diagnostico» arma un ZIP para soporte (sin correos ni
recordatorios ni credenciales).
"""

from __future__ import annotations

import json
import logging
import threading
import time
import traceback
import zipfile
from collections import deque
from datetime import datetime
from pathlib import Path

COMPONENTES = ["Correo", "Google Calendar", "Outlook", "Agenda de Thunderbird", "Carpeta de red",
               "Sincronizar agendas", "Complemento de Thunderbird", "Actualizaciones"]
AVISAR_TRAS = 3                    # fallos seguidos antes de que el avatar avise (una vez)

_lock = threading.Lock()
_estado: dict[str, dict] = {}
_errores: deque = deque(maxlen=60)


def _ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def registrar(componente: str, ok: bool, detalle: str = "") -> bool:
    """Anota la ultima vuelta de un componente. Devuelve True si JUSTO ahora llego a AVISAR_TRAS fallos seguidos
    (para avisar una sola vez)."""
    with _lock:
        e = _estado.setdefault(componente, {"fallos": 0})
        e["ok"] = bool(ok)
        e["cuando"] = _ahora()
        e["detalle"] = (detalle or "")[:300]
        if ok:
            e["ultima_ok"] = e["cuando"]
            e["fallos"] = 0
            return False
        e["fallos"] = e.get("fallos", 0) + 1
        _errores.append({"cuando": e["cuando"], "componente": componente, "detalle": e["detalle"]})
        return e["fallos"] == AVISAR_TRAS


def error(componente: str, exc: BaseException) -> bool:
    """Como registrar(..., False) a partir de una excepcion (y deja el detalle completo en el registro)."""
    logging.getLogger("enaap." + componente).error("%s", exc, exc_info=(type(exc), exc, exc.__traceback__))
    return registrar(componente, False, f"{type(exc).__name__}: {exc}")


def estado() -> dict[str, dict]:
    with _lock:
        return {k: dict(v) for k, v in _estado.items()}


def errores_recientes() -> list[dict]:
    with _lock:
        return list(reversed(_errores))


def limpiar() -> None:                                    # pruebas
    with _lock:
        _estado.clear()
        _errores.clear()


class _Capturar(logging.Handler):
    """Los errores que van al registro (logging) tambien se ven en el panel."""

    def emit(self, record):
        if record.levelno < logging.ERROR or record.name.startswith("enaap.") and record.name[6:] in COMPONENTES:
            return                                        # los de componentes ya estan anotados
        try:
            texto = record.getMessage()
            if record.exc_info:
                texto += " — " + "".join(traceback.format_exception_only(*record.exc_info[:2])).strip()
            with _lock:
                _errores.append({"cuando": _ahora(), "componente": record.name, "detalle": texto[:300]})
        except Exception:
            pass


def instalar() -> None:
    if not any(isinstance(h, _Capturar) for h in logging.getLogger().handlers):
        logging.getLogger().addHandler(_Capturar())


# --------------------------------------------------------------------------- exportar para soporte
SENSIBLES = {"token_actualizaciones", "cuentas_correo", "mis_correos", "asuntos", "contactos_vip", "firma",
             "pulso_valor", "cumpleanos"}


def exportar(destino: Path, cfg=None, extra: dict | None = None) -> Path:
    """ZIP para soporte: registro, estado de componentes, version, configuracion SIN datos sensibles.
    No incluye correos, recordatorios, casos ni credenciales."""
    from . import actualizar
    from .config import dir_datos
    datos = dir_datos()
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("estado.json", json.dumps({"componentes": estado(), "errores": errores_recientes(),
                                              "version": actualizar.version_actual(),
                                              "actualizacion": actualizar.estado(),
                                              "generado": _ahora(), **(extra or {})},
                                             ensure_ascii=False, indent=2, default=str))
        log = datos / "enaap.log"
        if log.exists():
            texto = log.read_bytes()[-2_000_000:]           # lo ultimo (2 MB)
            z.writestr("enaap.log", texto)
        if cfg is not None:
            from dataclasses import asdict
            c = {k: ("(oculto)" if k in SENSIBLES and v else v) for k, v in asdict(cfg).items()}
            z.writestr("config_sin_datos_sensibles.json", json.dumps(c, ensure_ascii=False, indent=2, default=str))
    return destino


def nombre_exportacion() -> str:
    return f"Enaap_diagnostico_{time.strftime('%Y%m%d_%H%M')}.zip"
