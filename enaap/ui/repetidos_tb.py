"""Correos repetidos en la Bandeja de entrada de Thunderbird (los que ya estan en una carpeta).

Pasa cuando Thunderbird se cierra a la fuerza y reconstruye el indice de la Bandeja: reaparecen correos
que las reglas ya habian movido. El complemento de Enaap los busca (mismo Message-ID y misma fecha que
uno de otra carpeta) y, solo si la persona confirma, MUEVE esas copias de la Bandeja a la carpeta
«Repetidos (Enaap)» de la misma cuenta. Nunca se borra nada: la persona revisa esa carpeta y decide.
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
        v.addWidget(QLabel(encabezado("Correos repetidos en Thunderbird",
                                      "El mismo correo dos veces: en la Bandeja y en una carpeta, o repetido "
                                      "dentro de una misma carpeta. Siempre se conserva una copia.")))
        self.l_estado = QLabel(wordWrap=True)
        self.l_estado.setTextFormat(Qt.RichText)
        v.addWidget(self.l_estado)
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
        if _version(p.version_complemento) < (1, 4):
            self._poner("⚠️ Thunderbird todavía usa el complemento anterior. <b>Cierra y vuelve a abrir "
                        "Thunderbird</b> para que tome la versión nueva (te pedirá permiso para mover correos y "
                        "crear carpetas: acéptalo).")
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
        n = sum(c["repetidos"] for c in res.get("cuentas", []))
        if QMessageBox.question(
                self, "Mover los repetidos",
                f"Se moverán {n:,} correos repetidos a una carpeta nueva, «Repetidos (Enaap)» (dentro de la "
                "Bandeja de entrada de la misma cuenta).\n\n"
                "• NO se borra ningún correo (tampoco se usa la Papelera).\n"
                "• De cada correo repetido se conserva una copia completa donde estaba (la ya leída, si la hay).\n"
                "• Los correos que no están repetidos no se tocan.\n"
                "• Si alguno no debía moverse, lo arrastras de vuelta.\n"
                "• Recomendado: antes, copia de seguridad del perfil de Thunderbird.\n\n¿Continuar?".replace(",", "."))\
                != QMessageBox.Yes:
            return
        p.pedir_repetidos("limpiar")
        self.b_limpiar.setEnabled(False)
        self.b_revisar.setEnabled(False)
        self._poner("Moviendo a «Repetidos (Enaap)»…")
        self._t.start()

    def _mirar(self):
        p = self._puente()
        if p is None:
            return
        e = p.estado_repetidos()
        estado = e.get("estado")
        if estado in ("pedido", "en_curso"):
            import time
            ahora = time.monotonic()
            prog = e.get("progreso") or "Esperando a Thunderbird…"
            if prog != getattr(self, "_ult_prog", None):
                self._ult_prog, self._desde_prog = prog, ahora
            quieto = int(ahora - getattr(self, "_desde_prog", ahora))
            sin_tb = time.time() - p.ultimo_contacto
            extra = ""
            if sin_tb > 60:
                extra = ("<br>⚠️ Thunderbird no responde hace más de un minuto. Si está congelado, ciérralo, "
                         "vuelve a abrirlo y pulsa «Revisar» otra vez (no se perdió nada: revisar no toca correos).")
            elif quieto >= 10:
                extra = f"<br><span style='color:#4A7560'>Sigue trabajando… {quieto} s en este paso.</span>"
            self._poner(f"⏳ {html.escape(prog)}{extra}")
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
            lista = self._guardar_lista(res)
            self._poner(f"✅ <b>Listo: {res.get('movidos', 0):,} correos movidos a «Repetidos (Enaap)»</b> (dentro "
                        "de la Bandeja de entrada de cada cuenta). No se borró nada.<br>".replace(",", ".")
                        + "Revisa esa carpeta con calma; cuando estés segura, puedes borrarla tú. Luego: clic derecho "
                        "en la Bandeja de entrada → <b>Compactar</b>."
                        + (f"<br>Lista completa de lo movido: {html.escape(str(lista))}" if lista else ""))

    def _mostrar(self, res: dict) -> None:
        lineas, limpiables = [], 0
        for c in res.get("cuentas", []):
            if not c["repetidos"]:
                lineas.append(f"<b>{html.escape(c['nombre'])}</b>: sin repetidos ({c.get('revisados', 0):,} correos "
                              "revisados).".replace(",", "."))
                continue
            carpetas = ", ".join(f"{html.escape(k)} {v:,}".replace(",", ".")
                                 for k, v in sorted(c["por_carpeta"].items(), key=lambda kv: -kv[1])[:8])
            mas = len(c["por_carpeta"]) - 8
            partes = []
            if c.get("dentro"):
                partes.append(f"{c['dentro']:,} repetidos dentro de una misma carpeta")
            if c.get("en_bandeja"):
                partes.append(f"{c['en_bandeja']:,} en la Bandeja que ya están en una carpeta")
            txt = (f"<b>{html.escape(c['nombre'])}</b>: {c['repetidos']:,} repetidos de {c.get('revisados', 0):,} "
                   f"correos revisados — {' y '.join(partes)}.<br>Dónde: {carpetas}"
                   + (f" y {mas} carpetas más" if mas > 0 else "") + ".").replace(",", ".")
            if c.get("gmail"):
                txt += " <i>(Gmail: mover solo cambia la etiqueta; el correo sigue en «Todos»).</i>"
            limpiables += c["repetidos"]
            lineas.append(txt)
        if not lineas:
            lineas = ["No encontré cuentas con Bandeja de entrada."]
        self._poner("<br>".join(lineas) + ("<br><br>Mira la lista: si son los que ya tenías encarpetados, puedes "
                                            "moverlos a «Repetidos (Enaap)». <b>No se borra nada.</b>"
                                            if limpiables else ""))
        muestra = res.get("muestra", [])
        self.t.setRowCount(len(muestra))
        for i, m in enumerate(muestra):
            try:
                fecha = datetime.fromisoformat(m["fecha"].replace("Z", "+00:00")).astimezone().strftime("%d/%m/%Y %H:%M")
            except (ValueError, KeyError):
                fecha = ""
            for j, val in enumerate((m.get("asunto", ""), m.get("de", ""), fecha, m.get("en", "Bandeja"),
                                     f"{m.get('carpeta', '')} · {m.get('cuenta', '')}")):
                self.t.setItem(i, j, QTableWidgetItem(val))
        self.t.setVisible(bool(muestra))
        self.b_limpiar.setText(f"Mover los {limpiables:,} repetidos a «Repetidos (Enaap)»".replace(",", "."))
        self.b_limpiar.setVisible(limpiables > 0)
        self.b_limpiar.setEnabled(True)

    @staticmethod
    def _guardar_lista(res: dict):
        """Lista completa de lo movido (CSV), por si hay que ubicar un correo."""
        import csv
        from ..config import dir_datos
        filas = res.get("lista") or []
        if not filas:
            return None
        ruta = dir_datos() / f"repetidos_movidos_{datetime.now():%Y%m%d_%H%M}.csv"
        try:
            with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh, delimiter=";")
                w.writerow(["Cuenta", "Asunto", "De", "Fecha", "Estaba repetido en", "Copia que se conserva en",
                            "Message-ID"])
                for x in filas:
                    w.writerow([x.get("cuenta", ""), x.get("asunto", ""), x.get("de", ""), x.get("fecha", ""),
                                x.get("en", ""), x.get("carpeta", ""), x.get("mid", "")])
        except OSError:
            return None
        return ruta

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
