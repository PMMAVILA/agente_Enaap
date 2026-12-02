"""Correos repetidos en la Bandeja de entrada de Thunderbird (los que ya estan en una carpeta).

Pasa cuando Thunderbird se cierra a la fuerza y reconstruye el indice de la Bandeja: reaparecen correos
que las reglas ya habian movido. El complemento de Enaap los busca (mismo Message-ID y misma fecha que
uno de otra carpeta) y, solo si la persona confirma, mueve esas copias de la Bandeja a la Papelera.
"""

from __future__ import annotations

import html
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from .estilo import QSS, encabezado


class DialogoRepetidos(QDialog):
    def __init__(self, padre=None):
        super().__init__(padre)
        self.setStyleSheet(QSS)
        self.setWindowTitle("Correos repetidos en Thunderbird")
        self.resize(820, 600)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(12)
        v.addWidget(QLabel(encabezado("Correos repetidos en la Bandeja de entrada",
                                      "Los que ya están en una de tus carpetas (mismo correo, misma fecha)")))
        self.l_estado = QLabel(wordWrap=True)
        self.l_estado.setTextFormat(Qt.RichText)
        v.addWidget(self.l_estado)
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels(["Asunto", "De", "Fecha", "Ya está en"])
        h = self.t.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.t.verticalHeader().hide()
        self.t.setEditTriggers(QTableWidget.NoEditTriggers)
        self.t.hide()
        v.addWidget(self.t, 1)
        fila = QHBoxLayout()
        self.b_revisar = QPushButton("Revisar (no toca nada)")
        self.b_revisar.clicked.connect(self._revisar)
        self.b_limpiar = QPushButton("Mover los repetidos a la Papelera")
        self.b_limpiar.setProperty("peligro", True)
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
        self._listo_mostrado = False
        self._comprobar()

    # ------------------------------------------------------------------ estado
    def _puente(self):
        from .. import puente_tb
        return puente_tb.puente()

    def _comprobar(self) -> bool:
        p = self._puente()
        if p is None or not p.conectado:
            self._poner("⚠️ <b>Abre Thunderbird</b> (con el complemento de Enaap activo) y vuelve a intentarlo. "
                        "Si no lo tienes, instálalo con «Instalar en Thunderbird».")
            self.b_revisar.setEnabled(p is not None)
            return False
        if _version(p.version_complemento) < (1, 2):
            self._poner("⚠️ Thunderbird todavía usa el complemento anterior. <b>Cierra y vuelve a abrir "
                        "Thunderbird</b> para que tome la versión nueva (te pedirá permiso para mover correos a la "
                        "Papelera: acéptalo).")
            return False
        self._poner("Se revisa la Bandeja de entrada de cada cuenta y se compara con tus carpetas. <b>No se toca "
                    "nada</b> hasta que confirmes. Puede tardar unos minutos si tienes muchos correos; Thunderbird "
                    "sigue usable mientras tanto.")
        return True

    def _poner(self, texto: str) -> None:
        self.l_estado.setText(texto)

    def _revisar(self):
        if not self._comprobar():
            return
        p = self._puente()
        p.pedir_repetidos("analizar")
        self._listo_mostrado = False
        self.b_revisar.setEnabled(False)
        self.b_limpiar.hide()
        self._poner("Pidiendo la revisión a Thunderbird…")
        self._t.start()

    def _limpiar(self):
        p = self._puente()
        res = p.estado_repetidos().get("resultado") or {}
        n = sum(c["repetidos"] for c in res.get("cuentas", []) if not c.get("gmail"))
        if QMessageBox.question(
                self, "Mover a la Papelera",
                f"Se moverán {n:,} correos de la Bandeja de entrada a la Papelera.\n\n"
                "• Las copias que están en tus carpetas NO se tocan.\n"
                "• Puedes recuperarlos desde la Papelera mientras no la vacíes.\n"
                "• Recomendado: antes, copia de seguridad del perfil de Thunderbird.\n\n¿Continuar?".replace(",", "."))\
                != QMessageBox.Yes:
            return
        p.pedir_repetidos("limpiar")
        self.b_limpiar.setEnabled(False)
        self.b_revisar.setEnabled(False)
        self._poner("Moviendo a la Papelera…")
        self._t.start()

    def _mirar(self):
        p = self._puente()
        if p is None:
            return
        e = p.estado_repetidos()
        estado = e.get("estado")
        if estado in ("pedido", "en_curso"):
            self._poner(f"⏳ {html.escape(e.get('progreso') or 'Esperando a Thunderbird…')}")
            return
        self._t.stop()
        self.b_revisar.setEnabled(True)
        if estado == "error":
            self._poner(f"⚠️ Thunderbird respondió con un error: {html.escape(str(e.get('error', ''))[:200])}")
            return
        res = e.get("resultado") or {}
        if estado == "listo":
            self._mostrar(res)
        elif estado == "hecho":
            self.b_limpiar.hide()
            self._poner(f"✅ <b>Listo: {res.get('movidos', 0):,} correos movidos a la Papelera.</b><br>".replace(",", ".")
                        + "Ahora en Thunderbird: clic derecho en la Bandeja de entrada → <b>Compactar</b>, para que "
                        "no vuelvan a aparecer. Revisa la Papelera antes de vaciarla.")

    def _mostrar(self, res: dict) -> None:
        lineas, limpiables = [], 0
        for c in res.get("cuentas", []):
            if not c["repetidos"]:
                lineas.append(f"<b>{html.escape(c['nombre'])}</b>: sin repetidos ({c['bandeja']:,} en la Bandeja)."
                              .replace(",", "."))
                continue
            carpetas = ", ".join(f"{html.escape(k)} {v:,}".replace(",", ".")
                                 for k, v in sorted(c["por_carpeta"].items(), key=lambda kv: -kv[1])[:6])
            txt = (f"<b>{html.escape(c['nombre'])}</b>: {c['repetidos']:,} de {c['bandeja']:,} correos de la Bandeja "
                   f"ya están en tus carpetas ({carpetas}).").replace(",", ".")
            if c.get("gmail"):
                txt += (" <i>Es Gmail: no se mueven desde aquí (en Gmail borrar desde la Bandeja los quita de todas "
                        "sus etiquetas). En Gmail web: selecciónalos en Recibidos y usa «Archivar».</i>")
            else:
                limpiables += c["repetidos"]
            lineas.append(txt)
        if not lineas:
            lineas = ["No encontré cuentas con Bandeja de entrada."]
        self._poner("<br>".join(lineas) + ("<br><br>Mira la lista: si son los que ya tenías encarpetados, puedes "
                                            "moverlos a la Papelera." if limpiables else ""))
        muestra = res.get("muestra", [])
        self.t.setRowCount(len(muestra))
        for i, m in enumerate(muestra):
            try:
                fecha = datetime.fromisoformat(m["fecha"].replace("Z", "+00:00")).astimezone().strftime("%d/%m/%Y %H:%M")
            except (ValueError, KeyError):
                fecha = ""
            for j, val in enumerate((m.get("asunto", ""), m.get("de", ""), fecha,
                                     f"{m.get('carpeta', '')} · {m.get('cuenta', '')}")):
                self.t.setItem(i, j, QTableWidgetItem(val))
        self.t.setVisible(bool(muestra))
        self.b_limpiar.setText(f"Mover los {limpiables:,} repetidos a la Papelera".replace(",", "."))
        self.b_limpiar.setVisible(limpiables > 0)
        self.b_limpiar.setEnabled(True)

    def reject(self):
        p = self._puente()
        if p is not None and p.estado_repetidos().get("estado") in ("pedido", "en_curso") \
                and p.estado_repetidos().get("modo") == "analizar":
            p.cancelar_repetidos()                 # una revision se puede cortar; una limpieza sigue hasta el final
        super().reject()


def _version(v: str) -> tuple:
    try:
        return tuple(int(x) for x in (v or "0").split(".")[:2])
    except ValueError:
        return (0,)
