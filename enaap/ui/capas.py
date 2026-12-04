"""Capa de las ventanas del avatar: al fondo (sobre el escritorio) o al frente."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt

# Banderas comunes: sin marco, sin boton en la barra de tareas, sin robar el foco
# (si tomara el foco, Windows lo subiria por encima de la ventana en uso).
BANDERAS_FONDO = (Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus |
                  Qt.WindowStaysOnBottomHint)

_HWND_BOTTOM, _HWND_TOPMOST, _HWND_NOTOPMOST = 1, -1, -2
_SWP = 0x0001 | 0x0002 | 0x0010        # NOSIZE | NOMOVE | NOACTIVATE


def fijar_capa(w, arriba: bool) -> None:
    if not w.isVisible():
        return
    if sys.platform == "win32":
        try:
            import ctypes
            hwnd = int(w.winId())
            sw = ctypes.windll.user32.SetWindowPos
            if arriba:
                sw(hwnd, _HWND_TOPMOST, 0, 0, 0, 0, _SWP)
            else:
                sw(hwnd, _HWND_NOTOPMOST, 0, 0, 0, 0, _SWP)
                sw(hwnd, _HWND_BOTTOM, 0, 0, 0, 0, _SWP)
            return
        except Exception:
            pass
    # Otras plataformas: cambiar las banderas de Qt (oculta la ventana; se vuelve a mostrar)
    if bool(w.windowFlags() & Qt.WindowStaysOnTopHint) == arriba:
        if arriba:
            w.raise_()
        return
    w.setWindowFlag(Qt.WindowStaysOnTopHint, arriba)
    w.setWindowFlag(Qt.WindowStaysOnBottomHint, not arriba)
    w.show()
    if arriba:
        w.raise_()
