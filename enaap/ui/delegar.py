"""Delegar un correo como tarea a alguien del equipo, y menus de tarea: proyecto, bloqueo, cronometro."""

from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QFormLayout, QHBoxLayout, QInputDialog,
                               QLabel, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout)

from .estilo import QSS


class DialogoDelegar(QDialog):
    def __init__(self, nucleo, correo, personas: list[dict], parent=None):
        super().__init__(parent)
        self.n, self.c = nucleo, correo
        self.setWindowTitle("Delegar correo")
        self.setStyleSheet(QSS)
        self.resize(520, 380)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"<b style='font-size:24px;font-weight:800;color:#16301F'>Delegar como tarea</b><br><span style='color:#4A7560'>"
                           f"«{correo.asunto[:80]}» · {correo.remitente[:50]}</span>", wordWrap=True))
        f = QFormLayout()
        self.c_quien = QComboBox()
        cargas = getattr(nucleo, "agendas_equipo", {}) or {}
        for p in sorted(personas, key=lambda p: (p.get("nombre") or p["usuario"]).lower()):
            pend = sum(1 for r in cargas.get(p["usuario"], []) if r.pendiente)
            self.c_quien.addItem((p.get("nombre") or p["usuario"]) + (f"  · {pend} pendientes" if pend else ""), p)
        f.addRow("¿A quién?", self.c_quien)
        self.e_nota = QPlainTextEdit(placeholderText="Indicaciones (opcional): «Revisa el anexo y responde tú»…")
        self.e_nota.setMaximumHeight(90)
        f.addRow("Nota:", self.e_nota)
        from PySide6.QtCore import QDate
        self.k_fecha = QCheckBox("Para el")
        self.e_fecha = QDateEdit(calendarPopup=True)
        self.e_fecha.setDisplayFormat("dd/MM/yyyy")
        if correo.plazo:
            self.e_fecha.setDate(QDate.fromString(correo.plazo, "yyyy-MM-dd"))
            self.k_fecha.setChecked(True)
        else:
            from ..feriados import sumar_habiles
            from datetime import date
            d = sumar_habiles(date.today(), 2)
            self.e_fecha.setDate(QDate(d.year, d.month, d.day))
            self.e_fecha.setEnabled(False)
        self.k_fecha.toggled.connect(self.e_fecha.setEnabled)
        fila = QHBoxLayout()
        fila.addWidget(self.k_fecha)
        fila.addWidget(self.e_fecha)
        if correo.plazo_frase:
            fila.addWidget(QLabel(f"(el correo pide «{correo.plazo_frase}»)", objectName="sub"))
        fila.addStretch(1)
        f.addRow("Plazo:", fila)
        v.addLayout(f)
        v.addWidget(QLabel("A esa persona le llega como tarea en su agenda. A ti te queda «Seguimiento» como "
                           "bloqueada hasta que la cierre, y el correo pasa a atendido.", objectName="sub",
                           wordWrap=True))
        v.addStretch(1)
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        b_no, b_si = QPushButton("Cancelar"), QPushButton("Delegar")
        b_no.setProperty("secundario", True)
        b_no.clicked.connect(self.reject)
        b_si.clicked.connect(self.accept)
        abajo.addWidget(b_no)
        abajo.addWidget(b_si)
        v.addLayout(abajo)

    def delegar(self):
        p = self.c_quien.currentData()
        fecha = self.e_fecha.date().toString("yyyy-MM-dd") if self.k_fecha.isChecked() else None
        nombre = p.get("nombre") or p["usuario"]
        self.n.delegar_correo(self.c, p["usuario"], nombre, self.e_nota.toPlainText(), fecha)
        return nombre


def delegar(nucleo, correo, parent=None, aviso=None) -> bool:
    personas = nucleo.personas_delegables()
    if not nucleo.cfg.carpeta_red or not personas:
        QMessageBox.information(parent, "Delegar", "Para delegar necesitas la carpeta de red del equipo configurada "
                                "y que la otra persona haya abierto Enaap al menos una vez.")
        return False
    d = DialogoDelegar(nucleo, correo, personas, parent)
    if d.exec():
        nombre = d.delegar()
        if aviso:
            aviso.mostrar(f"Delegado a {nombre}: te aviso cuando lo cierre")
        return True
    return False


def menu_tarea(panel, m, r) -> None:
    """Agrega al menu contextual de una tarea: cronometro, bloqueo y proyecto."""
    from ..tiempos import texto
    from .iconos import icono as icono_svg
    n = panel.n
    if not r.es_reunion:
        if r.cron_inicio:
            m.addAction(icono_svg("recordatorio"), f"⏸ Detener cronómetro ({texto(r.segundos_trabajados)})",
                        lambda: n.detener_cron(r))
        else:
            m.addAction(icono_svg("recordatorio"), "▶ Iniciar cronómetro"
                        + (f" (llevas {texto(r.tiempo_seg)})" if r.tiempo_seg >= 60 else ""), lambda: n.iniciar_cron(r))
        if r.bloqueado_por:
            m.addAction(icono_svg("check"), f"Desbloquear (esperaba a {r.bloqueado_por})", lambda: n.desbloquear(r))
        else:
            m.addAction(icono_svg("equipo"), "Bloqueada: esperando a…", lambda: pedir_bloqueo(panel, r))
    sub = m.addMenu(icono_svg("tablero"), "Proyecto" + (f"  (#{r.proyecto})" if r.proyecto else ""))
    for p, _h, _t in n.proyectos():
        if p != r.proyecto:
            sub.addAction(p, lambda p=p: poner_proyecto(n, r, p))
    sub.addAction("Nuevo proyecto…", lambda: pedir_proyecto(panel, r))
    if r.proyecto:
        sub.addSeparator()
        sub.addAction("Quitar del proyecto", lambda: poner_proyecto(n, r, ""))


def poner_proyecto(n, r, p: str) -> None:
    r.proyecto = p.strip().lstrip("#")[:40]
    n.guardar(r)


def pedir_proyecto(panel, r) -> None:
    t, ok = QInputDialog.getText(panel, "Proyecto", "Nombre del proyecto (p. ej. «Cierre 2026»):", text=r.proyecto)
    if ok:
        poner_proyecto(panel.n, r, t)


def pedir_bloqueo(panel, r) -> None:
    sugerencias = [p.get("nombre") for p in panel.n.personas_delegables() if p.get("nombre")][:20]
    t, ok = QInputDialog.getItem(panel, "Tarea bloqueada", f"«{r.titulo[:50]}» está esperando a…\n"
                                 "(una persona, un área o algo: «firma de gerencia», «Logística»)",
                                 [""] + sugerencias, 0, True)
    if ok and t.strip():
        panel.n.bloquear(r, t.strip())
        if hasattr(panel, "aviso"):
            panel.aviso.mostrar(f"Bloqueada: te recuerdo hacer seguimiento cada {panel.n.cfg.bloqueo_dias} días hábiles")
