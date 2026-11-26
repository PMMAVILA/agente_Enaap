"""Pausas activas: cuenta el tiempo de trabajo continuo (teclado/mouse) y sugiere una pausa."""

from __future__ import annotations

import sys
from datetime import datetime

INACTIVO_REINICIA = 5 * 60          # 5 min sin tocar nada ya fue una pausa


def segundos_inactivo() -> float:
    """Segundos desde la ultima tecla o movimiento del mouse (Windows). En otros sistemas, 0."""
    if sys.platform != "win32":
        return 0.0
    try:
        import ctypes
        from ctypes import wintypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
        li = LASTINPUTINFO()
        li.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return 0.0
        return max(0.0, (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0)
    except Exception:
        return 0.0


class Contador:
    def __init__(self):
        self.desde: datetime | None = None          # inicio del tramo continuo de trabajo
        self.posponer_hasta: datetime | None = None

    def tick(self, ahora: datetime, inactivo: float) -> float:
        """Actualiza y devuelve los minutos de trabajo continuo."""
        if inactivo >= INACTIVO_REINICIA or self.desde is None:
            self.desde = ahora
            return 0.0
        return (ahora - self.desde).total_seconds() / 60

    def reiniciar(self, ahora: datetime) -> None:
        self.desde = ahora

    def toca(self, ahora: datetime, inactivo: float, minutos: int) -> bool:
        trabajo = self.tick(ahora, inactivo)
        if self.posponer_hasta and ahora < self.posponer_hasta:
            return False
        return trabajo >= minutos


IDEAS = ["Párate, estira los brazos hacia arriba y gira los hombros 10 veces.",
         "Mira algo lejano (por la ventana) 20 segundos: tus ojos lo agradecen.",
         "Toma un vaso de agua y camina un minuto.",
         "Estira el cuello: inclina la cabeza a cada lado 15 segundos.",
         "Abre y cierra las manos y estira las muñecas: llevas rato con el teclado."]
