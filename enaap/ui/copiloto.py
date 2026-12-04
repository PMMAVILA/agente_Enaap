"""Copiloto de llamada (Ctrl+Alt+L): tarjeta flotante para anotar durante la llamada y registrar el caso al colgar."""

from __future__ import annotations

import html
from datetime import datetime

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from .. import casos as CA
from .. import copiloto as CP
from .estilo import QSS


class Copiloto(QFrame):
    terminado = Signal(str)                 # "caso" | "tarea" | "descartado"

    def __init__(self, nucleo):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.n = nucleo
        self.setAttribute(Qt.WA_TranslucentBackground)          # esquinas redondeadas de verdad
        self.setStyleSheet(QSS + """
            QFrame#copiloto { background: #FFFFFF; border: 2px solid #188A5C; border-radius: 22px; }
            QPushButton { padding: 8px 12px; }
            QLabel#cab { color: #0D5A3C; font-size: 15px; font-weight: 800; }
            QLabel#reloj { color: #FFFFFF; background: #0D5A3C; border-radius: 12px; padding: 3px 12px;
                           font-weight: 800; font-size: 14px; }
            QFrame#vivo { background: #F4F8F5; border-radius: 12px; }
            QLabel#alerta { background: #FBF0DA; color: #7A5010; border-radius: 10px; padding: 6px 10px; }
        """)
        self.inicio = datetime.now()
        self.tipos = nucleo.tipos_caso()
        self._arrastre: QPoint | None = None
        self._editado = {"numero": False, "cliente": False, "tipo": False}
        afuera = QVBoxLayout(self)
        afuera.setContentsMargins(0, 0, 0, 0)
        self.caja = QFrame(objectName="copiloto")
        afuera.addWidget(self.caja)
        v = QVBoxLayout(self.caja)
        v.setContentsMargins(16, 12, 16, 14)
        v.setSpacing(8)
        cab = QHBoxLayout()
        cab.addWidget(QLabel("🎧 Llamada en curso", objectName="cab"))
        cab.addStretch(1)
        self.l_reloj = QLabel("00:00")
        self.l_reloj.setStyleSheet("color: #FFFFFF; background: #0D5A3C; border: none; border-radius: 12px;"
                                   " padding: 0 12px; font-weight: 800; font-size: 14px;")
        self.l_reloj.setFixedHeight(28)
        cab.addWidget(self.l_reloj)
        b_min = QPushButton("▾")
        b_min.setFixedSize(34, 30)
        b_min.setStyleSheet("QPushButton { background: #EDF3EE; color: #0D5A3C; border: none; border-radius: 10px; "
                            "font-size: 15px; font-weight: 800; padding: 0; } QPushButton:hover { background: #E3F1E8; }")
        b_min.setToolTip("Minimizar (sigue contando)")
        b_min.clicked.connect(self._minimizar)
        cab.addWidget(b_min)
        v.addLayout(cab)
        self.cuerpo = QFrame()
        cv = QVBoxLayout(self.cuerpo)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(8)
        v.addWidget(self.cuerpo, 1)
        fila = QHBoxLayout()
        self.e_cliente = QLineEdit(placeholderText="Cliente")
        self.e_numero = QLineEdit(placeholderText="N° caso / ticket")
        self.e_numero.setMaximumWidth(150)
        self.e_cliente.textEdited.connect(lambda *_: self._marcar("cliente"))
        self.e_numero.textEdited.connect(lambda *_: self._marcar("numero"))
        fila.addWidget(self.e_cliente, 1)
        fila.addWidget(self.e_numero)
        cv.addLayout(fila)
        self.e_notas = QPlainTextEdit(placeholderText="Escribe mientras hablas: qué pide, datos, qué le prometiste…\n"
                                                      "p. ej. «quiere dar de baja por precio, lo llamo el jueves a las 10»")
        self.e_notas.setMinimumHeight(130)
        self.e_notas.textChanged.connect(lambda: self.t_analisis.start())
        cv.addWidget(self.e_notas, 1)
        vivo = QFrame(objectName="vivo")
        vv = QVBoxLayout(vivo)
        vv.setContentsMargins(10, 8, 10, 8)
        vv.setSpacing(6)
        ft = QHBoxLayout()
        ft.addWidget(QLabel("<b>Tipo</b>"))
        self.c_tipo = QComboBox()
        for t in self.tipos:
            self.c_tipo.addItem(f"{t['nombre']} · {CA.plazo_texto(t)}", t)
        self.c_tipo.activated.connect(lambda *_: self._marcar("tipo"))
        ft.addWidget(self.c_tipo, 1)
        self.l_tipo = QLabel(objectName="sub")
        ft.addWidget(self.l_tipo)
        vv.addLayout(ft)
        self.k_prom = QCheckBox("Promesa al cliente: —")
        self.k_prom.setEnabled(False)
        vv.addWidget(self.k_prom)
        self.l_hist = QLabel(objectName="alerta", wordWrap=True)
        self.l_hist.setTextFormat(Qt.RichText)
        self.l_hist.hide()
        vv.addWidget(self.l_hist)
        cv.addWidget(vivo)
        bot = QHBoxLayout()
        self.b_caso = QPushButton("✔ Registrar caso")
        self.b_caso.setToolTip("Lo registra ya: tipo, plazo, líder sugerido y promesa")
        b_rev = QPushButton("Revisar…")
        b_tarea = QPushButton("Solo tarea")
        b_desc = QPushButton("Descartar")
        for b in (b_rev, b_tarea, b_desc):
            b.setProperty("secundario", True)
        self.b_caso.clicked.connect(self._registrar)
        b_rev.clicked.connect(self._revisar)
        b_tarea.clicked.connect(self._tarea)
        b_desc.clicked.connect(self._descartar)
        for b in (self.b_caso, b_rev, b_tarea, b_desc):
            bot.addWidget(b)
        cv.addLayout(bot)
        self._promesa = None
        self.t_reloj = QTimer(self, interval=1000, timeout=self._tic)
        self.t_reloj.start()
        self.t_analisis = QTimer(self, singleShot=True, interval=450, timeout=self._analizar)
        self.setFixedWidth(500)
        self.adjustSize()

    # ------------------------------------------------------------------ ventana
    def mostrar(self):
        pant = QGuiApplication.primaryScreen().availableGeometry()
        self.adjustSize()
        from PySide6.QtCore import QPoint
        from .modernos import deslizar_entrada
        deslizar_entrada(self, QPoint(pant.right() - self.width() - 24, pant.bottom() - self.height() - 24))
        self.raise_()
        self.activateWindow()
        self.e_notas.setFocus()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._arrastre = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._arrastre is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._arrastre)

    def mouseReleaseEvent(self, _e):
        self._arrastre = None

    def _minimizar(self):
        """Pliega la tarjeta a solo el encabezado (el cronometro sigue)."""
        plegar = self.cuerpo.isVisible()
        self.cuerpo.setVisible(not plegar)
        self.sender().setText("▴" if plegar else "▾")
        self.sender().setToolTip("Mostrar notas" if plegar else "Minimizar (sigue contando)")
        self.adjustSize()

    def _tic(self):
        self.l_reloj.setText(CP.texto_duracion(int((datetime.now() - self.inicio).total_seconds())))

    def _marcar(self, campo: str):
        self._editado[campo] = True
        self.t_analisis.start()

    # ------------------------------------------------------------------ analisis en vivo
    def _analizar(self):
        texto = self.e_notas.toPlainText()
        r = CP.analizar(texto, self.tipos, self.e_cliente.text().strip())
        if not self._editado["tipo"] and r["seguro"]:
            self.c_tipo.setCurrentIndex(r["tipo"])
        self.l_tipo.setText("detectado" if r["seguro"] and not self._editado["tipo"] else "")
        if not self._editado["numero"] and r["numero"] and not self.e_numero.text().strip():
            self.e_numero.setText(r["numero"])
        if not self._editado["cliente"] and r["cliente"] and not self.e_cliente.text().strip():
            self.e_cliente.setText(r["cliente"])
        self._promesa = r["promesa"]
        if self._promesa:
            cuando, frase = self._promesa
            self.k_prom.setEnabled(True)
            dia = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"][cuando.weekday()]
            nuevo = f"Promesa al cliente: {dia} {cuando:%d/%m %H:%M} · «{frase[:40]}»"
            if not self.k_prom.isEnabled() or not self.k_prom.text().startswith(nuevo[:32]):
                self.k_prom.setChecked(True)
            self.k_prom.setText(nuevo)
        else:
            self.k_prom.setEnabled(False)
            self.k_prom.setChecked(False)
            self.k_prom.setText("Promesa al cliente: —")
        self._historial()

    def _historial(self):
        cliente, numero = self.e_cliente.text().strip(), self.e_numero.text().strip()
        recs = list(getattr(self.n, "casos_equipo", [])) + self.n.casos(incluir_cerrados=True)
        hist = CP.historial_cliente(cliente, numero, recs)
        if not hist:
            self.l_hist.hide()
            self.l_hist.setText("")
            self.adjustSize()
            return
        abiertos = [r for r in hist if r.pendiente and not r.caso.get("cerrado")]
        lineas = "".join(f"<br>• {html.escape(r.titulo[:55])} — "
                         f"{'abierto' if r in abiertos else html.escape(r.caso.get('resultado') or 'cerrado')}"
                         f" ({r.caso.get('creado', '')[8:10]}/{r.caso.get('creado', '')[5:7]})" for r in hist[:3])
        self.l_hist.setText(f"⚠ <b>{html.escape(cliente or numero)}</b> ya tiene {len(hist)} caso(s) en 30 días"
                            + (f", <b>{len(abiertos)} abierto(s)</b>" if abiertos else "") + lineas)
        self.l_hist.show()
        self.adjustSize()

    # ------------------------------------------------------------------ cerrar la llamada
    def _segundos(self) -> int:
        return int((datetime.now() - self.inicio).total_seconds())

    def _titulo(self) -> str:
        primera = next((x.strip() for x in self.e_notas.toPlainText().splitlines() if x.strip()), "")
        cliente = self.e_cliente.text().strip()
        return (primera[:100] or f"Llamada de {cliente or 'cliente'}")

    def _registrar(self):
        if not self.e_notas.toPlainText().strip():
            QMessageBox.information(self, "Copiloto", "Anota al menos qué pidió el cliente.")
            return
        tipo = self.c_tipo.currentData()
        lider, _motivo = self.n.lider_sugerido()
        texto = CA.completar_plantilla(tipo.get("plantilla", ""), self.e_cliente.text().strip(),
                                       self.e_numero.text().strip())
        texto += f"\n\n— Notas de la llamada ({CP.texto_duracion(self._segundos())}) —\n" + self.e_notas.toPlainText().strip()
        promesa = self._promesa[0] if (self._promesa and self.k_prom.isChecked()) else None
        rec = self.n.crear_caso(tipo, self._titulo(), texto, self.e_numero.text(), self.e_cliente.text(), lider,
                                promesa=promesa)
        rec.caso = dict(rec.caso, llamada_seg=self._segundos(), origen="llamada")
        self.n.agenda.guardar_local(rec)
        self.n._cambio()
        self._fin("caso", rec)

    def _revisar(self):
        from .casos import DialogoCaso
        d = DialogoCaso(self.n, None, texto=self.e_notas.toPlainText())
        d.c_tipo.setCurrentIndex(self.c_tipo.currentIndex())
        if self.e_cliente.text().strip():
            d.e_cliente.setText(self.e_cliente.text().strip())
        if self.e_numero.text().strip():
            d.e_numero.setText(self.e_numero.text().strip())
        if self._promesa and self.k_prom.isChecked():
            from PySide6.QtCore import QDateTime
            d.k_prom.setChecked(True)
            d.e_prom.setDateTime(QDateTime(self._promesa[0]))
        self.hide()
        if d.exec():
            d.rec.caso = dict(d.rec.caso, llamada_seg=self._segundos(), origen="llamada")
            self.n.agenda.guardar_local(d.rec)
            self._fin("caso", d.rec)
        else:
            self.show()

    def _tarea(self):
        if not self.e_notas.toPlainText().strip():
            return
        destinos = ["local"] + (["red"] if self.n.cfg.carpeta_red else [])
        fecha = self._promesa[0].isoformat() if (self._promesa and self.k_prom.isChecked()) else None
        rec = self.n.crear(self._titulo(), destinos, detalle=self.e_notas.toPlainText().strip(), fecha=fecha,
                           origen="llamada")
        self._fin("tarea", rec)

    def _descartar(self):
        if self.e_notas.toPlainText().strip() and QMessageBox.question(
                self, "Copiloto", "¿Descartar las notas de esta llamada?") != QMessageBox.Yes:
            return
        self._fin("descartado", None)

    def _fin(self, como: str, rec):
        self.t_reloj.stop()
        self.resultado = rec
        self.terminado.emit(como)
        self.close()
