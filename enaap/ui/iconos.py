"""Iconos de linea (trazo 2 px, estilo Lucide/Tabler) dibujados desde SVG, en cualquier color."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_P = {
    "hoy": '<circle cx="12" cy="12" r="9"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
    "agenda": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
    "avance": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    "correo": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    "resumen": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "recordatorio": '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2.5M5 3 2 6M22 6l-3-3"/>',
    "equipo": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6"/>',
    "ajustes": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/>',
    "buscar": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "mas": '<path d="M12 5v14M5 12h14"/>',
    "check": '<path d="m5 12 4.5 4.5L19 7"/>',
    "cerrar": '<path d="M6 6l12 12M18 6 6 18"/>',
    "reunion": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 14h3"/>',
    "panel": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
    "ocultar": '<path d="M3 3l18 18M10.6 6.1A10 10 0 0 1 12 6c5 0 9 6 9 6a17 17 0 0 1-2.7 3.3M6.6 6.6C4 8.3 3 12 3 12s4 6 9 6a9 9 0 0 0 4.2-1"/>',
    "refrescar": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
    "salir": '<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3"/>',
    "abrir": '<path d="M14 4h6v6M20 4l-9 9M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    "disfraz": '<path d="M12 3 4 17h16L12 3Z"/><circle cx="12" cy="3" r="1.5"/><path d="M3 20h18M8.5 12h7"/>',
    "foco": '<path d="M3 14v-2a9 9 0 0 1 18 0v2"/><rect x="2" y="14" width="5" height="7" rx="2"/><rect x="17" y="14" width="5" height="7" rx="2"/>',
    "enviado": '<path d="M22 2 11 13M22 2l-7 20-4-9-9-4 20-7Z"/>',
    "tablero": '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
    "alerta": '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4M12 17h.01"/>',
    "ayuda": '<circle cx="12" cy="12" r="9"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01"/>',
    "lugar": '<path d="M12 21s7-6 7-11a7 7 0 0 0-14 0c0 5 7 11 7 11Z"/><circle cx="12" cy="10" r="2.5"/>',
}
_LLAMA = ('<path d="M12 2c1 3.5 5 5.5 5 10a5 5 0 0 1-10 0c0-2.3 1.2-3.7 2.3-4.8C10 9 10.5 10.5 11 11c.6-2.7.2-6.3 1-9Z" '
          'fill="#F2994A" stroke="#C6821E" stroke-width="1.2" stroke-linejoin="round"/>')


def _color_tema(color: str) -> str:
    """En los temas de vidrio, el color del icono sigue la misma traduccion que el texto (y el acento del tema)."""
    from . import tema
    if not tema.es_cristal() or not color.startswith("#"):
        return color
    return tema.variante(tema.TEXTO.get(color.upper(), color))


def _svg(nombre: str, color: str, grosor: float) -> bytes:
    color = _color_tema(color)
    if nombre == "llama":
        cuerpo = _LLAMA
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{cuerpo}</svg>'.encode()
    cuerpo = _P.get(nombre, _P["hoy"])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{grosor}" stroke-linecap="round" stroke-linejoin="round">{cuerpo}</svg>').encode()


@lru_cache(maxsize=256)
def pixmap(nombre: str, color: str = "#3D5F4C", tam: int = 18, grosor: float = 2.0, escala: float = 2.0) -> QPixmap:
    px = QPixmap(int(tam * escala), int(tam * escala))
    px.fill(Qt.transparent)
    r = QSvgRenderer(QByteArray(_svg(nombre, color, grosor)))
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, px.width(), px.height()))
    p.end()
    px.setDevicePixelRatio(escala)
    return px


def icono(nombre: str, color: str = "#3D5F4C", tam: int = 18, color_activo: str | None = None) -> QIcon:
    ic = QIcon(pixmap(nombre, color, tam))
    if color_activo:
        ic.addPixmap(pixmap(nombre, color_activo, tam), QIcon.Selected)
        ic.addPixmap(pixmap(nombre, color_activo, tam), QIcon.Active)
    return ic
