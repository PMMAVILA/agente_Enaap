"""Ventana que acompaña el permiso de Google: abre la pagina y espera la respuesta."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .estilo import QSS


class EsperaGoogle(QDialog):
    def __init__(self, icono=None):
        super().__init__(None, Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Conectar Google Calendar")
        if icono is not None:
            self.setWindowIcon(icono)
        self.setStyleSheet(QSS)
        self.setMinimumWidth(460)
        self.url = ""
        v = QVBoxLayout(self)
        self.titulo = QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Abriendo Google en tu navegador…</b>")
        self.texto = QLabel(
            "1. Elige tu cuenta de Google.<br>"
            "2. Si aparece <i>«Google no verificó esta app»</i>, pulsa <b>Configuración avanzada → "
            "Ir a Agente Enaap</b>.<br>"
            "3. Pulsa <b>Continuar</b> para permitir el acceso a tu calendario.<br><br>"
            "<span style='color:#5C8B71'>Esta ventana se cerrará sola cuando termines.</span>",
            wordWrap=True)
        v.addWidget(self.titulo)
        v.addWidget(self.texto)
        fila = QHBoxLayout()
        self.b_abrir = QPushButton("Abrir de nuevo")
        self.b_copiar = QPushButton("Copiar enlace")
        self.b_copiar.setProperty("secundario", True)
        self.b_cancelar = QPushButton("Cerrar")
        self.b_cancelar.setProperty("secundario", True)
        for b in (self.b_abrir, self.b_copiar):
            b.setEnabled(False)
        fila.addWidget(self.b_abrir)
        fila.addWidget(self.b_copiar)
        fila.addStretch(1)
        fila.addWidget(self.b_cancelar)
        v.addLayout(fila)
        self.b_abrir.clicked.connect(self.abrir)
        self.b_copiar.clicked.connect(self._copiar)
        self.b_cancelar.clicked.connect(self.hide)

    def mostrar_url(self, url: str) -> None:
        self.url = url
        self.b_abrir.setEnabled(True)
        self.b_copiar.setEnabled(True)
        self.titulo.setText("<b style='font-size:24px;font-weight:800;color:#16301F'>Completa el permiso en tu navegador</b>")
        self.show()
        self.raise_()
        self.abrir()

    def abrir(self) -> None:
        if self.url and not QDesktopServices.openUrl(QUrl(self.url)):
            self.titulo.setText("<b style='color:#C0433C'>No pude abrir el navegador.</b> "
                                "Pulsa «Copiar enlace» y pégalo en tu navegador.")

    def _copiar(self) -> None:
        QGuiApplication.clipboard().setText(self.url)
        self.b_copiar.setText("¡Copiado!")
