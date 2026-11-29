"""Dialogo de retos semanales: el reto actual, tu avance, el del equipo y (supervisor) proponer uno."""

from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout

from .. import retos as RT
from .estilo import QSS


def ranking(nucleo) -> list[tuple[str, dict]]:
    """[(nombre, progreso)] del equipo para el reto de esta semana (el mio incluido)."""
    actual = nucleo.reto_actual
    if not actual:
        return []
    out = []
    for u in nucleo.equipo:
        r = (u.get("avance") or {}).get("reto")
        if r and r.get("semana") == actual["semana"]:
            out.append((u.get("nombre") or u["usuario"], r))
    out.append((f"{nucleo.cfg.nombre_visible} (tú)", RT.progreso(actual["tipo"], nucleo)))
    return sorted(out, key=lambda x: (not x[1].get("cumplido"), x[0]))


class DialogoRetos(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Reto de la semana")
        self.setStyleSheet(QSS)
        self.resize(520, 480)
        v = QVBoxLayout(self)
        actual = nucleo.reto_actual
        if actual:
            p = RT.progreso(actual["tipo"], nucleo)
            estado = {True: "<b style='color:#188A5C'>¡cumplido!</b>", False: "<b style='color:#C0433C'>no se logró</b>",
                      None: "en curso"}[p["cumplido"]]
            v.addWidget(QLabel(f"<b style='font-size:24px;font-weight:800;color:#16301F'>🏆 {html.escape(actual['titulo'])}</b><br>"
                               f"<span style='color:#4A7560'>{html.escape(RT.RETOS[actual['tipo']][1])} · propuesto por "
                               f"{html.escape(actual.get('creado_por', ''))}</span><br><br>Tu avance: "
                               f"<b>{html.escape(p['texto'])}</b> · {estado}", wordWrap=True))
        else:
            v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>No hay reto esta semana</b><br><span style='color:#4A7560'>"
                               + ("Propón uno para tu equipo abajo." if nucleo.puede_enviar_avisos()
                                  else "Tu supervisor puede proponer uno.") + "</span>", wordWrap=True))
        if nucleo.cfg.retos_ganados:
            v.addWidget(QLabel(f"Retos ganados: <b>{len(nucleo.cfg.retos_ganados)}</b>"
                               + (" · disfraz Campeón desbloqueado 👑" if RT.PREMIO in nucleo.cfg.disfraces_ganados else "")))
        filas = ranking(nucleo)
        if filas:
            v.addWidget(QLabel("<b>Equipo</b>"))
            lista = QListWidget()
            for nombre, r in filas:
                marca = "🏆" if r.get("cumplido") else ("✖" if r.get("cumplido") is False else "…")
                lista.addItem(f"{marca}  {nombre} — {r.get('texto', '')}")
            v.addWidget(lista, 1)
        else:
            v.addStretch(1)
        if nucleo.puede_enviar_avisos():
            fila = QHBoxLayout()
            self.c = QComboBox()
            for k, (titulo, desc) in RT.RETOS.items():
                self.c.addItem(f"{titulo} — {desc}", k)
            b = QPushButton("Proponer reto")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(self._proponer)
            fila.addWidget(self.c, 1)
            fila.addWidget(b)
            v.addLayout(fila)
        b_cerrar = QPushButton("Cerrar")
        b_cerrar.setProperty("secundario", True)
        b_cerrar.clicked.connect(self.accept)
        v.addWidget(b_cerrar, 0, Qt.AlignRight)

    def _proponer(self):
        self.n.proponer_reto(self.c.currentData())
        self.accept()
