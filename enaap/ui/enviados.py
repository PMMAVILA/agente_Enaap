"""Correos → Esperando respuesta: tus enviados, cuanto llevan esperando y cuanto suele tardar cada uno."""

from __future__ import annotations

import html
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import seguimiento as SG
from .iconos import icono as icono_svg

ESTADO = {"reciente": ("Enviado hace poco", "#188A5C"), "esperando": ("Esperando", "#A8780F"),
          "atrasado": ("Atrasado", "#C0433C"), "respondido": ("Respondido", "#4A7560"),
          "descartado": ("Ya no lo sigo", "#6B8A78")}


def _tarjeta() -> QFrame:
    f = QFrame(objectName="tarjeta")
    f.setStyleSheet("QFrame#tarjeta { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 20px; }")
    return f


def _boton(texto, icono, principal=False):
    b = QPushButton(f" {texto}")
    b.setIcon(icono_svg(icono, "#FFFFFF" if principal else "#0D5A3C", 16))
    b.setProperty("secundario", not principal)
    b.setCursor(Qt.PointingHandCursor)
    return b


class PanelEnviados(QWidget):
    def __init__(self, nucleo, aviso=None):
        super().__init__()
        from .modernos import Mosaico, Segmentos
        self.n, self.aviso = nucleo, aviso
        self._items: list[SG.Enviado] = []
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)

        fila = QHBoxLayout()
        fila.setSpacing(14)
        self.m_esp = Mosaico("enviado", "#E3F1E8", "#188A5C", "Esperando respuesta", oscuro=True)
        self.m_larga = Mosaico("recordatorio", "#FBE7E5", "#C0433C", "Espera más larga")
        self.m_tardan = Mosaico("avance", "#E6EEF7", "#3E7CB1", "Te responden en")
        self.m_habitual = Mosaico("alerta", "#FDF1E4", "#C6821E", "Más de lo habitual")
        for m in (self.m_esp, self.m_larga, self.m_tardan, self.m_habitual):
            fila.addWidget(m)
        v.addLayout(fila)

        controles = QHBoxLayout()
        self.seg = Segmentos([("esperando", "Esperando", ""), ("atrasados", "Atrasados", ""),
                              ("respondidos", "Respondidos", ""), ("todos", "Todos", "")])
        self.seg.elegido.connect(lambda _k: self._pintar())
        self.e_filtro = QLineEdit(placeholderText="Filtrar por asunto o destinatario…")
        self.e_filtro.setClearButtonEnabled(True)
        self.e_filtro.setMinimumWidth(240)
        self.e_filtro.textChanged.connect(lambda _t: self._pintar())
        controles.addWidget(self.seg)
        controles.addStretch(1)
        controles.addWidget(self.e_filtro)
        v.addLayout(controles)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(14)
        izq = QVBoxLayout()
        izq.setSpacing(10)
        self.t = QTableWidget(0, 6)
        self.t.setHorizontalHeaderLabels(["Para", "Asunto", "Enviado", "Espera", "Suele responder en", "Estado"])
        self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for c, w in ((0, 180), (2, 110), (3, 110), (4, 140), (5, 130)):
            self.t.setColumnWidth(c, w)
        self.t.verticalHeader().hide()
        self.t.verticalHeader().setDefaultSectionSize(40)
        self.t.setShowGrid(False)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.setContextMenuPolicy(Qt.CustomContextMenu)
        self.t.customContextMenuRequested.connect(self._menu)
        self.t.cellDoubleClicked.connect(lambda *_: self._abrir())
        izq.addWidget(self.t, 1)
        self.b_ins = _boton("Insistir", "enviado", True)
        self.b_ins.setToolTip("Abre un correo de seguimiento ya redactado (responder a todos)")
        self.b_ins.clicked.connect(self._insistir)
        self.b_resp = _boton("Ya respondieron", "check")
        self.b_resp.setToolTip("Deja de seguirlo (por ejemplo, te respondieron por teléfono)")
        self.b_resp.clicked.connect(lambda: self._descartar(True))
        self.b_pos = _boton("En 2 días", "recordatorio")
        self.b_pos.setToolTip("No me lo recuerdes hasta dentro de 2 días")
        self.b_pos.clicked.connect(self._posponer)
        self.b_abr = _boton("Abrir", "abrir")
        self.b_abr.clicked.connect(self._abrir)
        self.b_xls = _boton("Excel", "avance")
        self.b_xls.clicked.connect(self._exportar)
        fb = QHBoxLayout()
        for b in (self.b_ins, self.b_resp, self.b_pos, self.b_abr):
            fb.addWidget(b)
        fb.addStretch(1)
        fb.addWidget(self.b_xls)
        izq.addLayout(fb)
        self.l_est = QLabel(objectName="sub", wordWrap=True)
        izq.addWidget(self.l_est)
        cuerpo.addLayout(izq, 1)

        card = _tarjeta()
        card.setFixedWidth(340)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(18, 16, 18, 16)
        cv.addWidget(QLabel("<b style='font-size:15px'>Quién tarda en responderte</b><br>"
                            "<span style='color:#4A7560'>Lo habitual de cada destinatario (mediana)</span>"))
        self.t_c = QTableWidget(0, 3)
        self.t_c.setHorizontalHeaderLabels(["Persona", "Suele tardar", "Esperan"])
        self.t_c.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t_c.setColumnWidth(1, 96)
        self.t_c.setColumnWidth(2, 64)
        self.t_c.verticalHeader().hide()
        self.t_c.setShowGrid(False)
        self.t_c.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t_c.setStyleSheet("QTableWidget { border: none; }")
        cv.addWidget(self.t_c, 1)
        cuerpo.addWidget(card)
        v.addLayout(cuerpo, 1)

    # ------------------------------------------------------------------ datos
    def refrescar(self):
        self._items = list(getattr(self.n, "bandeja_enviados", []) or [])
        abiertos = [x for x in self._items if x.estado in ("reciente", "esperando", "atrasado")]
        atrasados = [x for x in abiertos if x.estado == "atrasado"]
        self.m_esp.poner(str(len(abiertos)), f"{len(atrasados)} atrasado{'s' if len(atrasados) != 1 else ''} "
                         f"(más de {self.n.cfg.seguimiento_dias} días hábiles)")
        if abiertos:
            x = max(abiertos, key=lambda e: e.espera)
            self.m_larga.poner(SG.texto_espera(x.espera), f"{x.destino} · {x.asunto[:28]}")
        else:
            self.m_larga.poner("—", "Nada esperando")
        resp = sorted(x.espera for x in self._items if x.estado == "respondido")
        self.m_tardan.poner(SG.texto_espera(resp[len(resp) // 2]) if resp else "—",
                            f"Mediana de {len(resp)} respuesta{'s' if len(resp) != 1 else ''}" if resp
                            else "Aún sin respuestas en el periodo")
        mas = [x for x in abiertos if x.mas_de_lo_habitual]
        self.m_habitual.poner(str(len(mas)), "Esperan más que su tiempo habitual" if mas else "Todo dentro de lo normal")
        cuentas = {"esperando": len(abiertos), "atrasados": len(atrasados),
                   "respondidos": sum(1 for x in self._items if x.estado == "respondido"), "todos": len(self._items)}
        self.seg.poner_cuentas(cuentas)
        self._pintar()
        self._contactos()

    def _visibles(self) -> list[SG.Enviado]:
        k = self.seg.actual
        xs = self._items
        if k == "esperando":
            xs = [x for x in xs if x.estado in ("reciente", "esperando", "atrasado")]
        elif k == "atrasados":
            xs = [x for x in xs if x.estado == "atrasado"]
        elif k == "respondidos":
            xs = [x for x in xs if x.estado == "respondido"]
        f = self.e_filtro.text().strip().lower()
        if f:
            xs = [x for x in xs if f in x.asunto.lower() or f in x.para.lower()]
        return sorted(xs, key=lambda x: (x.estado == "respondido", -x.espera.total_seconds()))

    def _pintar(self):
        xs = self._visibles()
        self._filas = xs
        self.t.setRowCount(len(xs))
        ahora = datetime.now()
        for i, x in enumerate(xs):
            nombre, color = ESTADO.get(x.estado, ("", "#16301F"))
            if x.pospuesto and x.estado != "respondido":
                nombre += " · pospuesto"
            enviado = f"{x.enviado:%H:%M}" if x.enviado.date() == ahora.date() else f"{x.enviado:%d/%m %H:%M}"
            espera = SG.texto_espera(x.espera) + (" (tardó)" if x.estado == "respondido" else "")
            habitual = SG.texto_espera(x.habitual) if x.habitual else "—"
            vals = [x.destino, x.asunto, enviado, espera, habitual, nombre]
            for j, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if j == 1:
                    it.setToolTip(f"Para: {x.para}" + (f"\nRespondió {x.respondio} el {x.respondido_en:%d/%m %H:%M}"
                                                       if x.respondido_en else ""))
                if j == 3:
                    it.setForeground(QColor(color))
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                    if x.mas_de_lo_habitual:
                        it.setText(espera + "  ⚠")
                        it.setToolTip(f"Suele responder en {habitual}; ya va {SG.texto_espera(x.espera)}")
                if j == 5:
                    it.setForeground(QColor(color))
                self.t.setItem(i, j, it)
        abiertos = sum(1 for x in xs if x.estado != "respondido")
        self.l_est.setText(f"{len(xs)} enviado(s) en la vista · {abiertos} sin respuesta · últimos "
                           f"{self.n.cfg.seguimiento_ventana} días. Tus respuestas («RE:») no cuentan: ahí la pelota "
                           "está en la otra cancha.")
        hay = bool(xs)
        for b in (self.b_ins, self.b_resp, self.b_pos, self.b_abr):
            b.setEnabled(hay)

    def _contactos(self):
        datos = SG.tiempos_por_contacto(self._items)
        filas = sorted(datos.values(), key=lambda d: (-(d["mediana"].total_seconds() if d["mediana"] else -1),
                                                      -d["esperando"]))
        filas = [d for d in filas if d["respondidos"] or d["esperando"]][:30]
        self.t_c.setRowCount(len(filas))
        for i, d in enumerate(filas):
            for j, val in enumerate([d["nombre"], SG.texto_espera(d["mediana"]) if d["mediana"] else "—",
                                     str(d["esperando"]) if d["esperando"] else ""]):
                it = QTableWidgetItem(val)
                if j == 0:
                    it.setToolTip(f"{d['respondidos']} respuesta(s) en el periodo")
                if j == 2 and d["esperando"]:
                    it.setForeground(QColor("#A8780F"))
                self.t_c.setItem(i, j, it)

    # ------------------------------------------------------------------ acciones
    def _sel(self) -> SG.Enviado | None:
        f = self.t.currentRow()
        return self._filas[f] if 0 <= f < len(getattr(self, "_filas", [])) else None

    def _insistir(self):
        x = self._sel()
        if x:
            self.n.insistir(x.id)

    def _descartar(self, si: bool):
        x = self._sel()
        if not x:
            return
        self.n.descartar_seguimiento(x.id, si)
        if self.aviso and si:
            self.aviso.mostrar("Listo, ya no lo sigo", lambda: self.n.descartar_seguimiento(x.id, False))
        self.refrescar()

    def _posponer(self):
        x = self._sel()
        if x:
            self.n.posponer_seguimiento(x.id, 2)
            if self.aviso:
                self.aviso.mostrar("Te lo recuerdo en 2 días")
            self.refrescar()

    def _abrir(self):
        x = self._sel()
        if x:
            self.n.abrir_enviado(x.id)

    def _menu(self, pos):
        x = self._sel()
        if not x:
            return
        m = QMenu(self)
        m.addAction(icono_svg("enviado"), "Insistir (correo de seguimiento)", self._insistir)
        if x.estado == "descartado":
            m.addAction(icono_svg("refrescar"), "Volver a seguirlo", lambda: self._descartar(False))
        elif x.estado != "respondido":
            m.addAction(icono_svg("check"), "Ya respondieron / no hace falta", lambda: self._descartar(True))
            m.addAction(icono_svg("recordatorio"), "Recordármelo en 2 días", self._posponer)
        m.addAction(icono_svg("abrir"), "Abrir el enviado", self._abrir)
        m.exec(self.t.viewport().mapToGlobal(pos))

    def _exportar(self):
        import os
        import sys
        from pathlib import Path

        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        docs = Path.home() / "Documents"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar enviados", str((docs if docs.is_dir() else Path.home())
                                              / f"Enaap_enviados_{datetime.now():%Y%m%d}.xlsx"), "Excel (*.xlsx)")
        if not ruta:
            return
        wb = Workbook()
        ws = wb.active
        ws.title = "Enviados"
        ws.append(["Para", "Asunto", "Enviado", "Estado", "Espera / tardó (horas)", "Días hábiles", "Respondió",
                   "Respondido", "Suele responder en (horas)"])
        for x in self._visibles():
            ws.append([x.para, x.asunto, x.enviado, ESTADO.get(x.estado, ("",))[0], round(x.espera.total_seconds() / 3600, 1),
                       x.dias or None, x.respondio, x.respondido_en,
                       round(x.habitual.total_seconds() / 3600, 1) if x.habitual else None])
        wc = wb.create_sheet("Por persona")
        wc.append(["Persona", "Correo", "Suele tardar (horas)", "Respuestas", "Esperando ahora"])
        for k, d in SG.tiempos_por_contacto(self._items).items():
            wc.append([d["nombre"], k, round(d["mediana"].total_seconds() / 3600, 1) if d["mediana"] else None,
                       d["respondidos"], d["esperando"]])
        for hoja in wb.worksheets:
            for c in hoja[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="0D5A3C")
            hoja.freeze_panes = "A2"
            for col in hoja.columns:
                hoja.column_dimensions[col[0].column_letter].width = 18
        try:
            wb.save(ruta)
        except PermissionError:
            QMessageBox.warning(self, "Exportar", "No pude guardar: ¿el archivo está abierto en Excel?")
            return
        if QMessageBox.question(self, "Exportar", f"Exportado a:\n{ruta}\n\n¿Abrirlo ahora?") == QMessageBox.Yes \
                and sys.platform == "win32":
            os.startfile(ruta)              # noqa: S606
