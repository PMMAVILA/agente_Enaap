"""Correos repetidos en Thunderbird.

Pasa cuando Thunderbird se cierra a la fuerza y reconstruye sus indices: reaparecen correos que las reglas ya
habian movido y, si las reglas vuelven a correr, quedan dos veces en la misma carpeta. El complemento de Enaap
los busca y, solo si la persona confirma, MUEVE los ejemplares sobrantes a «Repetidos (Enaap)» de la misma
cuenta. Nunca se borra nada. La tarea sobrevive a cerrar esta ventana o reiniciar Enaap; si Thunderbird se
cierra a la mitad, se avisa (lo movido queda en «Repetidos (Enaap)»).
"""

from __future__ import annotations

import html
import time
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from .estilo import QSS, encabezado

VERSION_MIN = (1, 5)


def _n(x: int) -> str:
    return f"{x:,}".replace(",", ".")


class DialogoRepetidos(QDialog):
    def __init__(self, padre=None):
        super().__init__(padre, Qt.Window)
        self.setModal(False)                       # se puede seguir usando Enaap mientras revisa
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setStyleSheet(QSS)
        self.setWindowTitle("Correos repetidos en Thunderbird")
        self.resize(860, 640)
        v = self._v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(12)
        v.addWidget(QLabel(encabezado("Correos repetidos en Thunderbird",
                                      "El mismo correo dos veces: dentro de una misma carpeta, o en la Bandeja y en "
                                      "una carpeta. Siempre se conserva una copia y nunca se borra nada.")))
        self.l_estado = QLabel(wordWrap=True)
        self.l_estado.setTextFormat(Qt.RichText)
        self.l_estado.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.l_estado.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        from PySide6.QtWidgets import QSizePolicy
        self.l_estado.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        v.addWidget(self.l_estado, 0)
        self.t = QTableWidget(0, 5)
        self.t.setHorizontalHeaderLabels(["Asunto", "De", "Fecha", "Repetido en", "Se conserva en"])
        h = self.t.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3, 4):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.t.verticalHeader().hide()
        self.t.setEditTriggers(QTableWidget.NoEditTriggers)
        self.t.hide()
        v.addWidget(self.t, 1)
        self._relleno = v.count()
        v.addStretch(1)                            # sin tabla, el texto queda arriba (no flotando al medio)
        opciones = QHBoxLayout()
        self.k_dentro = QCheckBox("Repetidos dentro de una misma carpeta")
        self.k_bandeja = QCheckBox("Correos de la Bandeja que ya están en una carpeta")
        for k in (self.k_dentro, self.k_bandeja):
            k.setChecked(True)
            k.toggled.connect(self._contar)
            k.hide()
            opciones.addWidget(k)
        opciones.addStretch(1)
        v.addLayout(opciones)
        fila = QHBoxLayout()
        self.b_revisar = QPushButton("Revisar (no toca nada)")
        self.b_revisar.clicked.connect(self._revisar)
        self.b_limpiar = QPushButton("Mover los repetidos a «Repetidos (Enaap)»")
        self.b_limpiar.clicked.connect(self._limpiar)
        self.b_limpiar.hide()
        b_cerrar = QPushButton("Cerrar")
        b_cerrar.setProperty("secundario", True)
        b_cerrar.clicked.connect(self.reject)
        fila.addWidget(self.b_revisar)
        fila.addWidget(self.b_limpiar)
        fila.addStretch(1)
        fila.addWidget(b_cerrar)
        v.addLayout(fila)
        self._t = QTimer(self, interval=800, timeout=self._mirar)
        self._res: dict = {}
        self._retomar()

    # ------------------------------------------------------------------ estado
    def _puente(self):
        from .. import puente_tb
        return puente_tb.puente()

    def _retomar(self) -> None:
        """Al abrir: si hay una tarea en curso o un resultado, se muestra (cerrar la ventana no corta nada)."""
        p = self._puente()
        e = p.estado_repetidos() if p is not None else {}
        if e.get("estado") in ("pedido", "en_curso"):
            self._ocupado(True)
            self._t.start()
            self._mirar()
        elif e.get("estado") in ("listo", "hecho", "error"):
            self._mirar()
        else:
            self._comprobar()

    def _comprobar(self) -> bool:
        p = self._puente()
        if p is None or not p.conectado:
            self._poner("⚠️ <b>Abre Thunderbird</b> (con el complemento de Enaap activo) y vuelve a pulsar «Revisar». "
                        "Si no lo tienes, instálalo con «Instalar en Thunderbird».")
            return False
        if _version(p.version_complemento) < VERSION_MIN:
            self._poner("⚠️ Thunderbird todavía usa el complemento anterior "
                        f"({html.escape(p.version_complemento or '?')}). <b>Cierra Thunderbird y vuelve a abrirlo</b> "
                        "para que tome la versión nueva (te pedirá permiso para mover correos y crear carpetas: "
                        "acéptalo). Si no la toma, usa «Instalar en Thunderbird» con Thunderbird cerrado.")
            return False
        self._poner("Se revisan todas tus carpetas. <b>No se toca nada</b> hasta que confirmes. Con muchos correos "
                    "puede tardar unos minutos; Thunderbird sigue usable y puedes cerrar esta ventana (la revisión "
                    "sigue y el resultado te espera aquí).")
        return True

    def _poner(self, texto: str) -> None:
        self.l_estado.setText(texto)

    def _ocupado(self, si: bool) -> None:
        self.b_revisar.setEnabled(not si)
        self.b_limpiar.setEnabled(not si)
        for k in (self.k_dentro, self.k_bandeja):
            k.setEnabled(not si)

    def _revisar(self):
        if not self._comprobar():
            return
        self._puente().pedir_repetidos("analizar")
        self._ult_prog = None
        self.b_limpiar.hide()
        self.t.hide()
        for k in (self.k_dentro, self.k_bandeja):
            k.hide()
        self._ocupado(True)
        self._poner("Pidiendo la revisión a Thunderbird…")
        self._t.start()

    def _elegidos(self) -> int:
        n = 0
        for c in self._res.get("cuentas", []):
            n += (c.get("dentro", 0) if self.k_dentro.isChecked() else 0) + \
                 (c.get("en_bandeja", 0) if self.k_bandeja.isChecked() else 0)
        return n

    def _contar(self, *_):
        n = self._elegidos()
        self.b_limpiar.setText(f"Mover {_n(n)} repetidos a «Repetidos (Enaap)»")
        self.b_limpiar.setEnabled(n > 0)

    def _limpiar(self):
        if not self._comprobar():
            return
        n = self._elegidos()
        if not n:
            return
        if QMessageBox.question(
                self, "Mover los repetidos",
                f"Se moverán {_n(n)} correos repetidos a la carpeta «Repetidos (Enaap)» de la misma cuenta.\n\n"
                "• NO se borra ningún correo (tampoco se usa la Papelera).\n"
                "• De cada correo se conserva un ejemplar completo donde estaba (el ya leído, si lo hay).\n"
                "• Los correos que no están repetidos no se tocan.\n"
                "• Si alguno no debía moverse, lo arrastras de vuelta.\n"
                "• Recomendado: antes, copia de seguridad del perfil de Thunderbird.\n\n¿Continuar?") != QMessageBox.Yes:
            return
        self._puente().pedir_repetidos("limpiar", {"dentro": self.k_dentro.isChecked(),
                                                   "bandeja": self.k_bandeja.isChecked()})
        self._ult_prog = None
        self._ocupado(True)
        self._poner("Moviendo a «Repetidos (Enaap)»…")
        self._t.start()

    def _mirar(self):
        p = self._puente()
        if p is None:
            return
        e = p.estado_repetidos()
        estado = e.get("estado")
        if estado in ("pedido", "en_curso"):
            ahora = time.monotonic()
            prog = e.get("progreso") or "Esperando a Thunderbird…"
            if prog != getattr(self, "_ult_prog", None):
                self._ult_prog, self._desde_prog = prog, ahora
            quieto = int(ahora - getattr(self, "_desde_prog", ahora))
            extra = ""
            if estado == "pedido" and time.time() - (e.get("pedido") or time.time()) > 20:
                extra = ("<br>⚠️ Thunderbird no tomó el pedido. ¿Está abierto y con el complemento de Enaap activo? "
                         "Ábrelo y espera unos segundos.") if not p.conectado else (
                         "<br>⚠️ Thunderbird no tomó el pedido: puede que siga con el complemento anterior. Ciérralo "
                         "y vuelve a abrirlo.")
            elif quieto >= 10:
                extra = (f"<br><span style='color:#4A7560'>Sigue trabajando… {quieto} s en este paso. Puedes cerrar "
                         "esta ventana: el resultado te espera aquí.</span>")
            self._poner(f"⏳ {html.escape(prog)}{extra}")
            return
        self._t.stop()
        self._ocupado(False)
        if estado == "error":
            self._poner(f"⚠️ {html.escape(str(e.get('error') or 'Algo falló en Thunderbird.'))[:400]}")
            return
        res = e.get("resultado") or {}
        csv = e.get("csv")
        if estado == "listo":
            self._mostrar(res, csv)
        elif estado == "hecho":
            self.b_limpiar.hide()
            for k in (self.k_dentro, self.k_bandeja):
                k.hide()
            faltan = res.get("no_movidos", 0)
            self._poner(f"✅ <b>Listo: {_n(res.get('movidos', 0))} correos movidos a «Repetidos (Enaap)»</b>. "
                        "No se borró nada.<br>"
                        + (f"{_n(faltan)} no se movieron porque ya no estaban donde se encontraron (una regla los "
                           "movió entretanto): se quedaron donde estaban.<br>" if faltan else "")
                        + "Revisa esa carpeta con calma; cuando estés segura, puedes borrarla tú. Luego: clic derecho "
                        "en la Bandeja de entrada → <b>Compactar</b>."
                        + (f"<br>Lista de lo movido: {html.escape(csv)}" if csv else ""))

    def _mostrar(self, res: dict, csv: str | None = None) -> None:
        self._res = res
        lineas, hay_dentro, hay_bandeja = [], False, False
        for c in res.get("cuentas", []):
            if not c.get("repetidos"):
                lineas.append(f"<b>{html.escape(c['nombre'])}</b>: sin repetidos "
                              f"({_n(c.get('revisados', 0))} correos revisados).")
                continue
            hay_dentro |= bool(c.get("dentro"))
            hay_bandeja |= bool(c.get("en_bandeja"))
            orden = sorted(c.get("por_carpeta", {}).items(), key=lambda kv: -kv[1])
            carpetas = ", ".join(f"{html.escape(k)} {_n(v)}" for k, v in orden[:8])
            mas = len(orden) - 8
            partes = []
            if c.get("dentro"):
                partes.append(f"{_n(c['dentro'])} repetidos dentro de una misma carpeta")
            if c.get("en_bandeja"):
                partes.append(f"{_n(c['en_bandeja'])} en la Bandeja que ya están en una carpeta")
            txt = (f"<b>{html.escape(c['nombre'])}</b>: {_n(c['repetidos'])} repetidos de "
                   f"{_n(c.get('revisados', 0))} correos revisados — {' y '.join(partes)}.<br>Dónde: {carpetas}"
                   + (f" y {mas} carpetas más" if mas > 0 else "") + ".")
            if c.get("gmail"):
                txt += (" <i>(Gmail: estar en la Bandeja y en una etiqueta es normal, así que ahí solo se buscan "
                        "repetidos dentro de una misma etiqueta; moverlos solo les cambia la etiqueta).</i>")
            lineas.append(txt)
        if not lineas:
            lineas = ["No encontré cuentas con Bandeja de entrada."]
        self._poner("<br>".join(lineas)
                    + ("<br><br>Mira la lista: si son correos que ya tenías, puedes moverlos a «Repetidos (Enaap)». "
                       "<b>No se borra nada.</b>" if (hay_dentro or hay_bandeja) else "")
                    + (f"<br>Lista completa: {html.escape(csv)}" if csv else ""))
        muestra = res.get("muestra", [])
        self.t.setRowCount(len(muestra))
        for i, m in enumerate(muestra):
            try:
                fecha = datetime.fromisoformat(m["fecha"].replace("Z", "+00:00")).astimezone().strftime("%d/%m/%Y %H:%M")
            except (ValueError, KeyError, AttributeError):
                fecha = ""
            for j, val in enumerate((m.get("asunto", ""), m.get("de", ""), fecha, m.get("en", ""),
                                     f"{m.get('carpeta', '')} · {m.get('cuenta', '')}")):
                self.t.setItem(i, j, QTableWidgetItem(str(val)))
        self.t.setVisible(bool(muestra))
        self._v.setStretch(self._relleno, 0 if muestra else 1)
        self.k_dentro.setVisible(hay_dentro and hay_bandeja)
        self.k_bandeja.setVisible(hay_dentro and hay_bandeja)
        self.k_dentro.setChecked(True)
        self.k_bandeja.setChecked(True)
        self.b_limpiar.setVisible(hay_dentro or hay_bandeja)
        self._contar()

    def reject(self):
        p = self._puente()
        if p is not None:
            e = p.estado_repetidos()
            if e.get("estado") in ("pedido", "en_curso") and e.get("modo") == "analizar" and e.get("estado") == "pedido":
                p.cancelar_repetidos()            # un pedido que Thunderbird no tomo se descarta; lo demas sigue
        super().reject()


def _version(v: str) -> tuple:
    try:
        return tuple(int(x) for x in (v or "0").split(".")[:2])
    except ValueError:
        return (0,)
