"""
Sonidos opcionales (apagados por defecto): «pop» al tachar, campanita en recordatorios,
alerta con un correo urgente y «yay» al cumplir la meta o dejar la bandeja en cero.

Los sonidos se generan como WAV cortos (sin archivos extra) con el volumen elegido y se
reproducen con winsound en Windows. En otros sistemas no suenan.
"""

from __future__ import annotations

import math
import struct
import sys
import wave
from pathlib import Path

TASA = 22050
# (frecuencias en Hz, duracion s, envolvente)  -- notas cortas y suaves
SONIDOS = {
    "pop": [((880, 1320), 0.07)],
    "campana": [((1046.5,), 0.16), ((1318.5,), 0.28)],
    "alerta": [((740,), 0.12), ((0,), 0.05), ((740,), 0.12)],
    "yay": [((523.3,), 0.10), ((659.3,), 0.10), ((784.0,), 0.10), ((1046.5,), 0.30)],
    # interfaz: muy cortos y bajitos
    "tic": [((1567.98,), 0.05)],                    # cambiar de seccion o pulsar
    "suave": [((659.3, 987.8), 0.06)],               # aparece un aviso
}

INTERFAZ = {"tic": 0.35, "suave": 0.45}             # volumen relativo de los sonidos de interfaz
_ultimo_ui = [0.0]


def _onda(notas, volumen: float) -> bytes:
    muestras = []
    for frecs, dur in notas:
        n = int(TASA * dur)
        for i in range(n):
            t = i / TASA
            ataque = min(1.0, i / (TASA * 0.008))
            caida = math.exp(-4.0 * i / n)
            if len(frecs) == 2:                       # «pop»: barrido hacia arriba
                f = frecs[0] + (frecs[1] - frecs[0]) * i / n
                v = math.sin(2 * math.pi * f * t)
            else:
                v = sum(math.sin(2 * math.pi * f * t) + 0.3 * math.sin(4 * math.pi * f * t) for f in frecs if f)
            muestras.append(int(max(-1, min(1, v * ataque * caida * 0.45 * volumen)) * 32767))
    return struct.pack(f"<{len(muestras)}h", *muestras)


def archivo(nombre: str, volumen: int, carpeta: Path) -> Path:
    """WAV del sonido con ese volumen (0-100), generado una vez y guardado en `carpeta`."""
    volumen = max(0, min(100, int(volumen)))
    ruta = carpeta / f"{nombre}_{volumen}.wav"
    if not ruta.exists():
        carpeta.mkdir(parents=True, exist_ok=True)
        with wave.open(str(ruta), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(TASA)
            w.writeframes(_onda(SONIDOS[nombre], volumen / 100))
    return ruta


def tocar_ui(cfg, nombre: str) -> bool:
    """Sonido de interfaz (clic, aviso): solo si los sonidos y los de interfaz están activos, más bajo
    que los demás y como máximo uno cada 90 ms para que no se amontonen."""
    import time
    if not getattr(cfg, "sonidos_interfaz", True) or nombre not in INTERFAZ:
        return False
    ahora = time.monotonic()
    if ahora - _ultimo_ui[0] < 0.09:
        return False
    _ultimo_ui[0] = ahora
    from types import SimpleNamespace
    vol = max(5, int(getattr(cfg, "sonido_volumen", 40) * INTERFAZ[nombre]))
    return tocar(SimpleNamespace(sonidos=getattr(cfg, "sonidos", False), sonido_volumen=vol), nombre)


def tocar(cfg, nombre: str) -> bool:
    """Reproduce sin bloquear. Devuelve True si sono (o se intento)."""
    if not getattr(cfg, "sonidos", False) or nombre not in SONIDOS or sys.platform != "win32":
        return False
    try:
        import winsound
        from .config import dir_datos
        ruta = archivo(nombre, getattr(cfg, "sonido_volumen", 40), dir_datos() / "sonidos")
        winsound.PlaySound(str(ruta), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except Exception:
        return False
