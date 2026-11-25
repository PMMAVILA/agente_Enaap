"""
Alerta en el icono de la bandeja de Windows: un punto de color y un tooltip con el estado.

  * Supervisor / ejecutivo (ve agendas del equipo): rojo si alguien tiene carga alta o tareas
    vencidas; ambar si alguien tiene carga media.
  * Cualquier perfil: rojo si tengo vencidos o criticos propios; ambar si tengo correos criticos.
"""

from __future__ import annotations

ROJO, AMBAR = "rojo", "ambar"
COLOR = {ROJO: "#D93838", AMBAR: "#F0A020"}


def estado(mis_recs: list, correos: list, equipo: list | None = None, agendas: dict | None = None) -> tuple[str, str]:
    """Devuelve (nivel, tooltip). nivel: "" | "ambar" | "rojo"."""
    lineas, nivel = [], ""
    pend = [r for r in mis_recs if r.pendiente and not r.es_reunion]
    venc = sum(1 for r in pend if r.vencido)
    crit = sum(1 for r in pend if r.prioridad == "critica" and not r.vencido)
    c_crit = sum(1 for c in correos if c.prioridad == "critica")
    if venc or crit:
        nivel = ROJO
        lineas.append("Tú: " + " · ".join(x for x in (f"{venc} vencido(s)" if venc else "",
                                                     f"{crit} crítico(s)" if crit else "") if x))
    elif c_crit:
        nivel = AMBAR
        lineas.append(f"Tú: {c_crit} correo(s) crítico(s)")
    if equipo:
        from . import tablero as T
        filas = [f for f in T.filas(equipo, agendas or {}) if not f.ausente]
        altos = [f for f in filas if f.nivel == "alta" or f.vencidos]
        medios = [f for f in filas if f.nivel == "media" and f not in altos]
        if altos:
            nivel = ROJO
            lineas.append("Equipo: " + ", ".join(f"{f.nombre.split(' ')[0]}"
                                                 + (f" ({f.vencidos} venc.)" if f.vencidos else " (carga alta)")
                                                 for f in altos[:4]))
        elif medios:
            nivel = nivel or AMBAR
            lineas.append("Equipo: carga media en " + ", ".join(f.nombre.split(" ")[0] for f in medios[:4]))
    tip = "Agente Enaap" + ("\n" + "\n".join(lineas) if lineas else "\nTodo en orden")
    return nivel, tip


def icono_con_punto(base, nivel: str):
    """QIcon base con un punto de color abajo a la derecha (o el mismo icono si no hay alerta)."""
    if not nivel:
        return base
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QIcon, QPainter, QPen
    pm = base.pixmap(64, 64)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#FFFFFF"), 4))
    p.setBrush(QColor(COLOR[nivel]))
    p.drawEllipse(QRectF(36, 36, 26, 26))
    p.setPen(Qt.NoPen)
    p.end()
    return QIcon(pm)
