"""Vista por expediente / documento: correos, tareas, actas y atendidos de un mismo número."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QSplitter, QVBoxLayout, QWidget)

from ..priority import normalizar
from .estilo import QSS

ROL = Qt.UserRole + 9


class DialogoExpedientes(QDialog):
    def __init__(self, nucleo, parent=None, elegir: str = ""):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Expedientes y documentos")
        self.setStyleSheet(QSS)
        self.resize(980, 620)
        self.datos = nucleo.expedientes()
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Expedientes y documentos</b><br><span style='color:#4A7560'>"
                           "Todo lo que menciona el mismo número (Exp., Oficio, Memo, Informe, HR, Resolución…), "
                           "aunque venga de correos distintos.</span>", wordWrap=True))
        self.e_buscar = QLineEdit(placeholderText="Buscar número o tipo: 2481, oficio 123…")
        self.e_buscar.setClearButtonEnabled(True)
        self.e_buscar.textChanged.connect(lambda *_: self._llenar())
        v.addWidget(self.e_buscar)
        sp = QSplitter()
        self.lista = QListWidget()
        self.lista.currentItemChanged.connect(lambda *_: self._mostrar())
        sp.addWidget(self.lista)
        der = QWidget()
        dv = QVBoxLayout(der)
        dv.setContentsMargins(0, 0, 0, 0)
        self.l_tit = QLabel()
        dv.addWidget(self.l_tit)
        self.det = QListWidget()
        self.det.setWordWrap(True)
        self.det.setTextElideMode(Qt.ElideNone)
        self.det.itemDoubleClicked.connect(self._abrir)
        dv.addWidget(self.det, 1)
        dv.addWidget(QLabel("Doble clic: abre el correo o el detalle de la tarea.", objectName="sub"))
        sp.addWidget(der)
        sp.setSizes([300, 680])
        v.addWidget(sp, 1)
        b = QPushButton("Cerrar")
        b.setProperty("secundario", True)
        b.clicked.connect(self.accept)
        v.addWidget(b, alignment=Qt.AlignRight)
        if elegir:
            self.e_buscar.setText(elegir)
        self._llenar()

    def _llenar(self):
        q = normalizar(self.e_buscar.text().strip())
        self.lista.clear()
        claves = sorted(self.datos, key=lambda k: self.datos[k]["ultimo"], reverse=True)
        for k in claves:
            if q and not all(p in normalizar(k) for p in q.split()):
                continue
            g = self.datos[k]
            pend = sum(1 for r in g["tareas"] if r.pendiente)
            partes = [f"{len(g['correos']) + len(g['atendidos'])} correo(s)"] + ([f"{len(g['tareas'])} tarea(s)"] if g["tareas"] else []) \
                + ([f"{len(g['actas'])} acta(s)"] if g["actas"] else [])
            it = QListWidgetItem(f"{k}\n{' · '.join(partes)}" + (f" · {pend} pendiente(s)" if pend else ""))
            it.setData(ROL, k)
            self.lista.addItem(it)
        if self.lista.count():
            self.lista.setCurrentRow(0)
        else:
            self.det.clear()
            self.l_tit.setText("<span style='color:#6B8577'>No encontré expedientes con ese número.</span>")

    def _mostrar(self):
        it = self.lista.currentItem()
        self.det.clear()
        if not it:
            return
        k = it.data(ROL)
        g = self.datos[k]
        self.l_tit.setText(f"<b style='font-size:15px'>{k}</b>")
        eventos = []
        for c in g["correos"]:
            estado = "atendido" if c.id in self.n.atendidos else "pendiente"
            eventos.append((c.recibido, f"✉ {c.asunto}\n{c.remitente.split('<')[0].strip()} · {estado}", ("c", c)))
        for d in g["atendidos"]:
            try:
                f = datetime.fromisoformat(d.get("recibido") or d.get("fecha"))
            except (TypeError, ValueError):
                f = datetime.min
            eventos.append((f, f"✉ {d.get('asunto', '')}\n{d.get('remitente', '').split('<')[0].strip()} · atendido "
                               "(ya no está entre los correos leídos)", None))
        from ..models import parse_iso
        for r in g["tareas"]:
            f = parse_iso(r.creado) or datetime.min
            estado = "hecha" if not r.pendiente else ("bloqueada" if r.bloqueado_por else "pendiente")
            eventos.append((f, f"✔ {r.titulo}\nTarea · {estado}" + (f" · #{r.proyecto}" if r.proyecto else ""), ("r", r)))
        for a in g["actas"]:
            f = parse_iso(a.get("inicio")) or datetime.min
            eventos.append((f, f"📝 Acta: {a.get('titulo', '')}\n{len(a.get('tareas', []))} acuerdo(s)", None))
        for f, texto, dato in sorted(eventos, key=lambda e: e[0], reverse=True):
            x = QListWidgetItem(f"{f:%d/%m/%Y %H:%M}  " + texto if f != datetime.min else texto)
            x.setData(ROL, dato)
            self.det.addItem(x)

    def _abrir(self, it):
        dato = it.data(ROL)
        if not dato:
            return
        tipo, obj = dato
        if tipo == "c":
            self.n.abrir_correo(obj)
        else:
            from .detalle import DialogoDetalle
            DialogoDetalle(self.n, obj, "", self).exec()
