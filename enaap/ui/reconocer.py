"""Enviar un reconocimiento («¡Bien hecho!») a alguien del equipo."""

from __future__ import annotations

from PySide6.QtWidgets import QInputDialog, QMessageBox

from ..reconocimientos import FRASES


def pedir_reconocimiento(nucleo, usuario: str, nombre: str, tarea: str = "", parent=None) -> bool:
    if not nucleo.cfg.carpeta_red:
        QMessageBox.information(parent, "Reconocer", "Los reconocimientos usan la carpeta de red del equipo.")
        return False
    if usuario == nucleo.cfg.usuario:
        return False
    texto, ok = QInputDialog.getItem(parent, "👏 Reconocer", f"Mensaje para {nombre}"
                                     + (f"\n(por «{tarea[:60]}»)" if tarea else "") + ":", FRASES, 0, True)
    if not ok or not texto.strip():
        return False
    nucleo.reconocer(usuario, nombre, texto.strip(), tarea)
    return True
