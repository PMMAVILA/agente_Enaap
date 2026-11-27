"""Casos con plazo: registrar (tipo, titulo, plantilla), cerrar, editar tipos y el pop-up de alerta."""

from __future__ import annotations

import html
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from .. import casos as CA
from .estilo import QSS


class DialogoCaso(QDialog):
    def __init__(self, nucleo, parent=None, correo=None):
        super().__init__(parent)
        self.n, self.correo = nucleo, correo
        self.setWindowTitle("Nuevo caso")
        self.setStyleSheet(QSS)
        self.resize(620, 640)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:17px'>Nuevo caso</b><br><span style='color:#4A7560'>Elige el tipo: "
                           "el plazo se calcula solo y tu líder recibe la alerta.</span>", wordWrap=True))
        f = QFormLayout()
        self.tipos = nucleo.tipos_caso()
        self.c_tipo = QComboBox()
        for t in self.tipos:
            self.c_tipo.addItem(f"{t['nombre']}  ·  {CA.plazo_texto(t)}", t)
        self.e_titulo = QLineEdit(placeholderText="Resumen corto: «Cliente solicita baja del servicio»")
        self.e_numero = QLineEdit(placeholderText="N° de caso / ticket (opcional)")
        self.e_cliente = QLineEdit(placeholderText="Nombre o código del cliente (opcional)")
        self.c_lider = QComboBox()
        lideres = nucleo.lideres()
        for u in lideres:
            self.c_lider.addItem(f"Derivar a {u.get('nombre') or u['usuario']} (líder)", u)
        self.c_lider.addItem("Lo atiendo yo", None)
        i = next((k for k, u in enumerate(lideres) if u["usuario"] == nucleo.cfg.caso_lider), 0)
        self.c_lider.setCurrentIndex(i if lideres else self.c_lider.count() - 1)
        self.l_vence = QLabel()
        f.addRow("Tipo de caso:", self.c_tipo)
        f.addRow("Título:", self.e_titulo)
        f.addRow("N° de caso:", self.e_numero)
        f.addRow("Cliente:", self.e_cliente)
        f.addRow("Responsable:", self.c_lider)
        f.addRow("Plazo:", self.l_vence)
        v.addLayout(f)
        v.addWidget(QLabel("<b>Detalle</b> <span style='color:#6B8577'>(plantilla del tipo; complétala)</span>"))
        self.e_texto = QPlainTextEdit()
        v.addWidget(self.e_texto, 1)
        if not nucleo.cfg.carpeta_red or not lideres:
            v.addWidget(QLabel("Sin carpeta de red o sin supervisores registrados: el caso queda en tu agenda.",
                               objectName="sub", wordWrap=True))
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        b_no, b_si = QPushButton("Cancelar"), QPushButton("Registrar caso")
        b_no.setProperty("secundario", True)
        b_no.clicked.connect(self.reject)
        b_si.clicked.connect(self._registrar)
        abajo.addWidget(b_no)
        abajo.addWidget(b_si)
        v.addLayout(abajo)
        self._editado = False
        self.e_texto.textChanged.connect(lambda: setattr(self, "_editado", self._editado or self.e_texto.hasFocus()))
        self.c_tipo.currentIndexChanged.connect(lambda *_: self._cambio_tipo())
        for e in (self.e_numero, self.e_cliente):
            e.textChanged.connect(lambda *_: self._cambio_tipo(solo_si_no_editado=True))
        if correo is not None:
            self.e_titulo.setText(correo.asunto[:120])
            self.e_numero.setText(CA.detectar_numero(f"{correo.asunto} {correo.cuerpo[:2000]}"))
            self.e_cliente.setText(correo.remitente.split("<")[0].strip().strip('"'))
        self._cambio_tipo()
        self.t = QTimer(self, interval=30_000, timeout=self._pintar_vence)
        self.t.start()

    def _cambio_tipo(self, solo_si_no_editado: bool = False):
        if solo_si_no_editado and self._editado:
            self._pintar_vence()
            return
        t = self.c_tipo.currentData()
        texto = CA.completar_plantilla(t.get("plantilla", ""), self.e_cliente.text().strip(), self.e_numero.text().strip())
        if self.correo is not None and self.correo.cuerpo:
            texto += "\n\n— Correo —\n" + self.correo.cuerpo.strip()[:1500]
        self.e_texto.blockSignals(True)
        self.e_texto.setPlainText(texto)
        self.e_texto.blockSignals(False)
        self._editado = False
        self._pintar_vence()

    def _pintar_vence(self):
        t = self.c_tipo.currentData()
        vence = CA.vencimiento(t, datetime.now(), self.n.cfg.jornada_fin)
        hoy = vence.date() == datetime.now().date()
        self.l_vence.setText(f"<b>{CA.plazo_texto(t)}</b> · vence {'hoy' if hoy else vence.strftime('%a %d/%m')} "
                             f"a las {vence:%H:%M}")

    def _registrar(self):
        if not self.e_titulo.text().strip():
            QMessageBox.information(self, "Caso", "Ponle un título al caso.")
            self.e_titulo.setFocus()
            return
        self.rec = self.n.crear_caso(self.c_tipo.currentData(), self.e_titulo.text(), self.e_texto.toPlainText(),
                                     self.e_numero.text(), self.e_cliente.text(), self.c_lider.currentData(),
                                     self.correo)
        self.accept()


def cerrar(nucleo, rec, parent=None) -> bool:
    from PySide6.QtWidgets import QButtonGroup, QRadioButton
    d = QDialog(parent)
    d.setWindowTitle("Cerrar caso")
    d.setStyleSheet(QSS)
    d.resize(500, 360)
    v = QVBoxLayout(d)
    v.addWidget(QLabel(f"<b>{html.escape(rec.titulo)}</b>", wordWrap=True))
    nombre_tipo = rec.caso.get("tipo", "")
    tipo = next((t for t in nucleo.tipos_caso() if t["nombre"] == nombre_tipo), None)
    opciones = CA.resultados(tipo, nombre_tipo)
    v.addWidget(QLabel(f"<b>Resultado</b> <span style='color:#6B8577'>({html.escape(nombre_tipo)})</span>"))
    fila_r = QHBoxLayout()
    grupo = QButtonGroup(d)
    for i, op in enumerate(opciones):
        rb = QRadioButton(op)
        rb.setStyleSheet("QRadioButton { font-size: 14px; font-weight: 600; padding: 6px 10px; }")
        grupo.addButton(rb, i)
        fila_r.addWidget(rb)
    fila_r.addStretch(1)
    v.addLayout(fila_r)
    k = QCheckBox("Se informó al cliente la solución")
    nota = QPlainTextEdit(placeholderText="Cómo se resolvió (opcional)")
    v.addWidget(k)
    v.addWidget(nota, 1)
    fila = QHBoxLayout()
    fila.addStretch(1)
    b_no, b_si = QPushButton("Cancelar"), QPushButton("Cerrar caso")
    b_no.setProperty("secundario", True)
    b_no.clicked.connect(d.reject)

    def ok():
        if grupo.checkedId() < 0:
            QMessageBox.information(d, "Cerrar caso", "Elige el resultado: " + " o ".join(opciones) + ".")
            return
        if not k.isChecked() and QMessageBox.question(
                d, "Cerrar caso", "No marcaste que se informó al cliente. ¿Cerrar igual?") != QMessageBox.Yes:
            return
        d.accept()
    b_si.clicked.connect(ok)
    fila.addWidget(b_no)
    fila.addWidget(b_si)
    v.addLayout(fila)
    if d.exec():
        nucleo.cerrar_caso(rec, k.isChecked(), nota.toPlainText(), opciones[grupo.checkedId()])
        return True
    return False


class PopupCaso(QFrame):
    """Alerta siempre visible (abajo a la derecha) para el lider o el ejecutivo."""
    accion = Signal(str, object)          # ("tomar" | "abrir" | "cerrar" | "luego", rec o aviso)

    COLORES = {"nuevo": ("#3E7CB1", "#E6EEF7", "📋 Nuevo caso derivado"),
               "por_vencer": ("#C6821E", "#FBF0DA", "⏰ Caso por vencer"),
               "vencido": ("#C0433C", "#FBE7E5", "⛔ Caso vencido"),
               "ejecutivo": ("#C0433C", "#FBE7E5", "⛔ Caso vencido en tu equipo"),
               "reincidente": ("#7A1F1A", "#F6D9D6", "🔁 Caso reincidente"),
               "reincidente_aviso": ("#7A1F1A", "#F6D9D6", "🔁 Reincidencia en tu equipo")}

    def __init__(self, nivel: str, titulo: str, lineas: list[str], dato, tomado: bool = True):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.dato = dato
        borde, fondo, cab = self.COLORES.get(nivel, self.COLORES["nuevo"])
        self.setStyleSheet(QSS + f"QFrame#pop {{ background: {fondo}; border: 2px solid {borde}; border-radius: 14px; }}")
        self.setObjectName("pop")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(QLabel(f"<b style='color:{borde}; font-size:15px'>{cab}</b>"))
        v.addWidget(QLabel(f"<b style='font-size:14px'>{html.escape(titulo)}</b>", wordWrap=True))
        for x in lineas:
            v.addWidget(QLabel(html.escape(x), wordWrap=True))
        fila = QHBoxLayout()
        botones = []
        if nivel not in ("ejecutivo", "reincidente_aviso"):
            if not tomado:
                botones.append(("tomar", "✋ Lo tomo", False))
            botones += [("abrir", "Ver", True), ("cerrar", "Cerrar caso", True)]
        else:
            botones.append(("abrir", "Ver tablero", True))
        botones.append(("luego", "En 10 min" if nivel not in ("ejecutivo", "reincidente_aviso") else "Entendido", True))
        for clave, texto, sec in botones:
            b = QPushButton(texto)
            b.setProperty("secundario", sec)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, c=clave: (self.accion.emit(c, self.dato), self.close()))
            fila.addWidget(b)
        v.addLayout(fila)
        self.setFixedWidth(460)
        self.adjustSize()

    def mostrar(self, apilado: int = 0):
        pant = QGuiApplication.primaryScreen().availableGeometry()
        self.move(pant.right() - self.width() - 20, pant.bottom() - self.height() - 20 - apilado)
        self.show()
        self.raise_()


class DialogoTiposCaso(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Tipos de caso")
        self.setStyleSheet(QSS)
        self.resize(820, 520)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:17px'>Tipos de caso</b><br><span style='color:#4A7560'>Plazo en "
                           "horas (por ejemplo 2, 48, 0.5) o «fin_dia» para «dentro del mismo día». En la plantilla "
                           "puedes usar {cliente}, {numero} y {fecha}.</span>", wordWrap=True))
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels(["Tipo", "Plazo", "Respuestas al cerrar", "Plantilla"])
        self.t.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.t.setColumnWidth(2, 170)
        self.t.setColumnWidth(0, 200)
        self.t.setColumnWidth(1, 90)
        self.t.verticalHeader().setDefaultSectionSize(70)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.cellDoubleClicked.connect(self._editar_plantilla)
        for tp in nucleo.tipos_caso():
            self._fila(tp)
        v.addWidget(self.t, 1)
        fila = QHBoxLayout()
        b_mas, b_menos = QPushButton("Agregar tipo"), QPushButton("Quitar")
        for b in (b_mas, b_menos):
            b.setProperty("secundario", True)
        b_mas.clicked.connect(lambda: self._fila({"nombre": "", "plazo": "24", "resultados": ["Atendido", "Rechazado"],
                                                  "plantilla": "Cliente: {cliente}\n"
                                                                                       "N° de caso: {numero}\n"}))
        b_menos.clicked.connect(lambda: self.t.currentRow() >= 0 and self.t.removeRow(self.t.currentRow()))
        fila.addWidget(b_mas)
        fila.addWidget(b_menos)
        fila.addStretch(1)
        self.k_equipo = QCheckBox("Usar estos tipos para todo el equipo (carpeta de red)")
        self.k_equipo.setVisible(bool(nucleo.cfg.carpeta_red) and nucleo.cfg.perfil in ("supervisor", "ejecutivo"))
        fila.addWidget(self.k_equipo)
        b_g = QPushButton("Guardar")
        b_g.clicked.connect(self._guardar)
        fila.addWidget(b_g)
        v.addLayout(fila)

    def _fila(self, tp: dict):
        i = self.t.rowCount()
        self.t.insertRow(i)
        self.t.setItem(i, 0, QTableWidgetItem(tp.get("nombre", "")))
        self.t.setItem(i, 1, QTableWidgetItem(str(tp.get("plazo", ""))))
        res = QTableWidgetItem(", ".join(CA.resultados(tp, tp.get("nombre", ""))))
        res.setToolTip("Separadas por coma, p. ej. «Ingresado, Retenido»")
        self.t.setItem(i, 2, res)
        it = QTableWidgetItem(tp.get("plantilla", "").replace("\n", " ⏎ "))
        it.setData(Qt.UserRole, tp.get("plantilla", ""))
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        it.setToolTip("Doble clic para editar la plantilla")
        self.t.setItem(i, 3, it)

    def _editar_plantilla(self, fila: int, col: int):
        if col != 3:
            return
        from PySide6.QtWidgets import QInputDialog
        it = self.t.item(fila, 3)
        texto, ok = QInputDialog.getMultiLineText(self, "Plantilla", "Texto que se precarga al elegir este tipo:",
                                                  it.data(Qt.UserRole) or "")
        if ok:
            it.setData(Qt.UserRole, texto)
            it.setText(texto.replace("\n", " ⏎ "))

    def _guardar(self):
        tipos = []
        for i in range(self.t.rowCount()):
            nombre = (self.t.item(i, 0).text() if self.t.item(i, 0) else "").strip()
            plazo = (self.t.item(i, 1).text() if self.t.item(i, 1) else "").strip() or "24"
            if nombre:
                res = [x.strip() for x in (self.t.item(i, 2).text() if self.t.item(i, 2) else "").split(",") if x.strip()]
                tipos.append({"nombre": nombre, "plazo": plazo, "resultados": res or ["Atendido", "Rechazado"],
                              "plantilla": (self.t.item(i, 3).data(Qt.UserRole) or "") if self.t.item(i, 3) else ""})
        if not tipos:
            QMessageBox.information(self, "Tipos de caso", "Deja al menos un tipo.")
            return
        self.n.guardar_tipos_caso(tipos, self.k_equipo.isChecked())
        self.accept()


class DialogoCasosEquipo(QDialog):
    """Todos los casos del equipo (solo lideres autorizados), con filtros y exportacion PDF / Excel."""

    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        from PySide6.QtCore import QDate
        from PySide6.QtWidgets import QDateEdit
        self.n = nucleo
        self.setWindowTitle("Casos del equipo")
        self.setStyleSheet(QSS)
        self.resize(1180, 680)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:17px'>Casos del equipo</b> <span style='color:#4A7560'>· todos los "
                           "líderes ven todos los casos · doble clic: detalle y bitácora</span>"))
        fila = QHBoxLayout()
        self.c_estado = QComboBox()
        for k, t in (("abiertos", "Abiertos"), ("vencidos", "Vencidos (o cerrados fuera de plazo)"),
                     ("cerrados", "Cerrados"), ("", "Todos")):
            self.c_estado.addItem(t, k)
        self.c_tipo = QComboBox()
        self.c_tipo.addItem("Todos los tipos", "")
        for t in nucleo.tipos_caso():
            self.c_tipo.addItem(t["nombre"], t["nombre"])
        hoy = QDate.currentDate()
        self.e_desde = QDateEdit(hoy.addDays(-30), calendarPopup=True)
        self.e_hasta = QDateEdit(hoy, calendarPopup=True)
        for e in (self.e_desde, self.e_hasta):
            e.setDisplayFormat("dd/MM/yyyy")
        self.e_buscar = QLineEdit(placeholderText="Buscar cliente, N°, título, agente o líder…")
        for w in (self.c_estado, self.c_tipo):
            w.currentIndexChanged.connect(lambda *_: self.refrescar())
        for e in (self.e_desde, self.e_hasta):
            e.dateChanged.connect(lambda *_: self.refrescar())
        self.e_buscar.textChanged.connect(lambda *_: self.refrescar())
        fila.addWidget(self.c_estado)
        fila.addWidget(self.c_tipo)
        fila.addWidget(QLabel("del"))
        fila.addWidget(self.e_desde)
        fila.addWidget(QLabel("al"))
        fila.addWidget(self.e_hasta)
        fila.addWidget(self.e_buscar, 1)
        v.addLayout(fila)
        self.l_res = QLabel()
        v.addWidget(self.l_res)
        self.t = QTableWidget(0, 9)
        self.t.setHorizontalHeaderLabels(["", "Tipo", "N°", "Cliente", "Título", "Agente", "Líder", "Plazo", "Estado"])
        self.t.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        for c, w in ((0, 34), (1, 150), (2, 80), (3, 140), (5, 120), (6, 120), (7, 150), (8, 130)):
            self.t.setColumnWidth(c, w)
        self.t.verticalHeader().hide()
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.cellDoubleClicked.connect(self._detalle)
        v.addWidget(self.t, 1)
        abajo = QHBoxLayout()
        abajo.addWidget(QLabel("El reporte respeta los filtros. El Excel trae además la bitácora completa "
                               "(comentarios, alertas y escalamientos).", objectName="sub"))
        abajo.addStretch(1)
        self.b_pdf, self.b_xls = QPushButton("Exportar PDF"), QPushButton("Exportar Excel")
        for b in (self.b_pdf, self.b_xls):
            b.setProperty("secundario", True)
            b.setVisible(nucleo.soy_lider())
            abajo.addWidget(b)
        self.b_pdf.clicked.connect(lambda: self._exportar("pdf"))
        self.b_xls.clicked.connect(lambda: self._exportar("xlsx"))
        b = QPushButton("Cerrar")
        b.clicked.connect(self.accept)
        abajo.addWidget(b)
        v.addLayout(abajo)
        self.refrescar()

    def todos(self) -> list:
        por_id = {r.id: r for r in getattr(self.n, "casos_equipo", [])}
        for r in self.n.casos(incluir_cerrados=True):          # mi copia local es la mas reciente
            if not r.caso.get("seguimiento"):
                por_id[r.id] = r
        return list(por_id.values())

    def filtrados(self) -> list:
        from datetime import datetime as _dt, time as _t
        from ..bitacora_casos import filtrar
        from ..priority import normalizar
        desde = _dt.combine(self.e_desde.date().toPython(), _t.min)
        hasta = _dt.combine(self.e_hasta.date().toPython(), _t.max)
        recs = filtrar(self.todos(), desde, hasta, self.c_tipo.currentData(), self.c_estado.currentData())
        q = normalizar(self.e_buscar.text().strip())
        if q:
            recs = [r for r in recs if all(p in normalizar(" ".join(str(r.caso.get(k, "")) for k in
                                                                     ("cliente", "numero", "creado_por_nombre", "lider_nombre"))
                                                            + " " + r.titulo) for p in q.split())]
        return recs

    def refrescar(self):
        from PySide6.QtGui import QColor
        recs = self.filtrados()
        res = CA.resumen({"x": recs})
        pct = f"{res['pct_a_tiempo']}%" if res["pct_a_tiempo"] is not None else "—"
        self.l_res.setText(f"<b>{len(recs)}</b> caso(s) · {res['abiertos']} abiertos · <b style='color:#C0433C'>"
                           f"{res['vencidos']} vencidos</b> · {res['sin_tomar']} sin tomar · {res['cerrados']} cerrados "
                           f"· <b>{pct}</b> dentro del plazo")
        self._recs = recs
        self.t.setRowCount(len(recs))
        for i, r in enumerate(recs):
            c = r.caso
            e, resta = CA.estado(c)
            if e == "cerrado":
                plazo = "a tiempo" if c.get("a_tiempo") else "fuera de plazo"
                est = (c.get("resultado") or "cerrado") + (" · informó" if c.get("informado") else "")
            else:
                plazo = CA.texto_restante(resta)
                est = "tomado" if c.get("tomado") else "⚠ sin tomar"
            if c.get("rellamada_de"):
                est = "🔁 " + est
            if c.get("dias_seguidos", 0) >= 2:
                est += f" · {c['dias_seguidos']} días"
            vals = [CA.EMOJI.get(e, ""), c.get("tipo", ""), c.get("numero", ""), c.get("cliente", ""), r.titulo,
                    c.get("creado_por_nombre", ""), c.get("lider_nombre", ""), plazo, est]
            for j, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if j == 7 and (e == "vencido" or (e == "cerrado" and not c.get("a_tiempo"))):
                    it.setForeground(QColor("#C0433C"))
                self.t.setItem(i, j, it)

    def _detalle(self, fila: int, _col: int = 0):
        if 0 <= fila < len(self._recs):
            from .detalle import DialogoDetalle
            r = self._recs[fila]
            DialogoDetalle(self.n, r, "", self, ajena=r.asignado_a != self.n.cfg.usuario).exec()

    def _exportar(self, fmt: str):
        if not self.n.soy_lider():
            QMessageBox.warning(self, "Casos", "Solo los líderes autorizados pueden exportar la bitácora de casos.")
            return
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog
        from .. import bitacora_casos as BC
        recs = self.filtrados()
        if not recs:
            QMessageBox.information(self, "Casos", "No hay casos con esos filtros.")
            return
        d, h = self.e_desde.date().toPython(), self.e_hasta.date().toPython()
        titulo = f"Bitácora de casos · {d:%d/%m/%Y} al {h:%d/%m/%Y} · {self.c_estado.currentText().lower()}"
        docs = Path.home() / "Documents"
        nombre = f"Enaap_casos_{d:%Y%m%d}_{h:%Y%m%d}.{fmt}"
        filtro = "PDF (*.pdf)" if fmt == "pdf" else "Libro de Excel (*.xlsx)"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar casos", str((docs if docs.is_dir() else Path.home()) / nombre),
                                              filtro)
        if not ruta:
            return
        try:
            final = (BC.exportar_pdf if fmt == "pdf" else BC.exportar_excel)(recs, ruta, titulo)
        except PermissionError:
            QMessageBox.warning(self, "Casos", "No pude guardar: ¿el archivo está abierto?")
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(final))
