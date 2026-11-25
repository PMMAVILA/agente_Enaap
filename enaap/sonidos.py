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
}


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
