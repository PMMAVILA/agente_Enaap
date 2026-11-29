"""Resumen semanal de los opcionales (comunicados y correos en copia) con lo importante resaltado."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTextBrowser, QVBoxLayout

from ..resumen_opcionales import de_la_semana, destacados, resaltar
from .estilo import QSS

DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


class DialogoOpcionales(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Resumen de opcionales")
        self.setStyleSheet(QSS)
        self.resize(760, 640)
        self.correos = de_la_semana(nucleo.correos_opcionales())
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"<b style='font-size:24px;font-weight:800;color:#16301F'>Opcionales de la semana · {len(self.correos)}</b><br>"
                           "<span style='color:#4A7560'>Comunicados y correos en copia. Resalto "
                           "<b style='color:#0D5A3C'>montos</b>, <b style='color:#3E7CB1'>fechas</b> y "
                           "<b style='color:#C6821E'>nombres tuyos o de tu equipo</b>.</span>", wordWrap=True))
        self.tb = QTextBrowser(openLinks=False)
        self.tb.anchorClicked.connect(self._abrir)
        v.addWidget(self.tb, 1)
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        b_todos = QPushButton("Marcar todos como vistos")
        b_todos.clicked.connect(self._todos)
        b_cerrar = QPushButton("Cerrar")
        b_cerrar.setProperty("secundario", True)
        b_cerrar.clicked.connect(self.accept)
        abajo.addWidget(b_todos)
        abajo.addWidget(b_cerrar)
        v.addLayout(abajo)
        self._pintar()

    def _nombres(self) -> list[str]:
        nombres = [self.n.cfg.nombre, self.n.cfg.nombre_visible] + [p.get("nombre", "") for p in self.n.personas_delegables()]
        partes = []
        for n in nombres:
            partes += [x for x in (n or "").replace(",", " ").split() if len(x) >= 3]
        return list(dict.fromkeys(partes))

    def _pintar(self):
        nombres = self._nombres()
        bloques = []
        con, sin = [], []
        for i, c in enumerate(self.correos):
            d = destacados(c, nombres)
            (con if d else sin).append((i, c, d))
        for i, c, d in con + sin:
            visto = "✔ " if c.id in self.n.atendidos else ""
            items = "".join(f"<li>{resaltar(x, nombres)}</li>" for x in d)
            bloques.append(f"<div style='margin-bottom:12px'><a href='c:{i}' style='color:#16301F; "
                           f"text-decoration:none'><b>{visto}{resaltar(c.asunto, nombres)}</b></a><br>"
                           f"<span style='color:#6B8577'>{c.remitente.split('<')[0].strip()} · "
                           f"{DIAS[c.recibido.weekday()]} {c.recibido:%d/%m %H:%M}</span>" + (f"<ul style='margin:4px 0'>{items}</ul>" if items else "")
                           + "</div>")
        if not bloques:
            bloques = ["<p style='color:#6B8577'>No hubo comunicados ni correos en copia esta semana.</p>"]
        elif con and sin:
            bloques.insert(len(con), "<hr><p style='color:#6B8577'>Sin nada destacado:</p>")
        self.tb.setHtml("".join(bloques))

    def _abrir(self, url):
        i = int(url.toString().split(":")[1])
        if 0 <= i < len(self.correos):
            self.n.abrir_correo(self.correos[i])

    def _todos(self):
        pend = [c for c in self.correos if c.id not in self.n.atendidos]
        if not pend:
            self.accept()
            return
        if QMessageBox.question(self, "Opcionales", f"¿Marcar los {len(pend)} como vistos (atendidos)?") == QMessageBox.Yes:
            self.n.atender_correos(pend, True)
            self.accept()
