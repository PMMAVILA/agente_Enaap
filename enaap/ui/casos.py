"""Casos con plazo: registrar (tipo, titulo, plantilla), cerrar, editar tipos y el pop-up de alerta."""

from __future__ import annotations

import html
from datetime import datetime

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from .. import casos as CA
from .estilo import QSS


class DialogoCaso(QDialog):
    def __init__(self, nucleo, parent=None, correo=None, texto: str = ""):
        super().__init__(parent)
        self.n, self.correo, self.texto_inicial = nucleo, correo, (texto or "").strip()
        self.setWindowTitle("Nuevo caso")
        self.setStyleSheet(QSS)
        self.resize(620, 640)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Nuevo caso</b><br><span style='color:#4A7560'>Elige el tipo: "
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
        sug, motivo = nucleo.lider_sugerido()
        i = next((k for k, u in enumerate(lideres) if sug and u["usuario"] == sug["usuario"]), 0)
        self.c_lider.setCurrentIndex(i if lideres else self.c_lider.count() - 1)
        self.l_sug = QLabel(f"↪ {motivo}" if motivo else "", objectName="sub", wordWrap=True)
        self.l_sug.setVisible(bool(motivo))
        self.l_vence = QLabel()
        from PySide6.QtCore import QDateTime
        from PySide6.QtWidgets import QDateTimeEdit
        self.k_prom = QCheckBox("Le prometí respuesta al cliente para el")
        self.e_prom = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600), calendarPopup=True)
        self.e_prom.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.e_prom.setEnabled(False)
        self.k_prom.toggled.connect(self.e_prom.setEnabled)
        f.addRow("Tipo de caso:", self.c_tipo)
        f.addRow("Título:", self.e_titulo)
        f.addRow("N° de caso:", self.e_numero)
        f.addRow("Cliente:", self.e_cliente)
        f.addRow("Responsable:", self.c_lider)
        f.addRow("", self.l_sug)
        f.addRow("Plazo:", self.l_vence)
        fila_p = QHBoxLayout()
        fila_p.addWidget(self.k_prom)
        fila_p.addWidget(self.e_prom)
        fila_p.addStretch(1)
        f.addRow("Promesa:", fila_p)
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
        if self.texto_inicial:
            primera = next((x.strip() for x in self.texto_inicial.splitlines() if x.strip()), "")
            self.e_titulo.setText(primera[:120])
            self.e_numero.setText(CA.detectar_numero(self.texto_inicial))
            self.c_tipo.setCurrentIndex(CA.adivinar_tipo(self.texto_inicial, self.tipos))
            from ..plazos import detectar
            p = detectar(self.texto_inicial)
            if p:
                from PySide6.QtCore import QDateTime
                self.k_prom.setChecked(True)
                self.e_prom.setDateTime(QDateTime(p[0], self.e_prom.dateTime().time()))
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
        if self.texto_inicial:
            texto += "\n\n— Texto copiado —\n" + self.texto_inicial[:3000]
        self.e_texto.blockSignals(True)
        self.e_texto.setPlainText(texto)
        self.e_texto.blockSignals(False)
        self._editado = False
        self._pintar_vence()

    def _pintar_vence(self):
        t = self.c_tipo.currentData()
        vence = CA.vencimiento(t, datetime.now(), self.n.cfg.jornada_fin, self.n.cfg.jornada_inicio)
        hoy = vence.date() == datetime.now().date()
        self.l_vence.setText(f"<b>{CA.plazo_texto(t)}</b> · vence {'hoy' if hoy else vence.strftime('%a %d/%m')} "
                             f"a las {vence:%H:%M}")

    def _registrar(self):
        if not self.e_titulo.text().strip():
            QMessageBox.information(self, "Caso", "Ponle un título al caso.")
            self.e_titulo.setFocus()
            return
        promesa = self.e_prom.dateTime().toPython() if self.k_prom.isChecked() else None
        self.rec = self.n.crear_caso(self.c_tipo.currentData(), self.e_titulo.text(), self.e_texto.toPlainText(),
                                     self.e_numero.text(), self.e_cliente.text(), self.c_lider.currentData(),
                                     self.correo, promesa)
        self.accept()


def cerrar(nucleo, rec, parent=None) -> bool:
    from PySide6.QtWidgets import QApplication, QButtonGroup, QRadioButton
    d = QDialog(parent)
    d.setWindowTitle("Cerrar caso")
    d.setStyleSheet(QSS)
    d.resize(620, 640)
    v = QVBoxLayout(d)
    from .estilo import encabezado
    v.addWidget(QLabel(encabezado("Cerrar caso", html.escape(rec.titulo)), wordWrap=True))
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
    fila_m = QHBoxLayout()
    l_mot = QLabel("<b>Motivo</b>")
    c_mot = QComboBox()
    c_mot.setMinimumWidth(260)
    fila_m.addWidget(l_mot)
    fila_m.addWidget(c_mot)
    fila_m.addStretch(1)
    v.addLayout(fila_m)
    k = QCheckBox("Se informó al cliente la solución")
    nota = QPlainTextEdit(placeholderText="Cómo se resolvió (opcional)")
    nota.setMaximumHeight(80)
    v.addWidget(k)
    v.addWidget(nota)
    v.addWidget(QLabel("<b>Respuesta para el cliente</b> <span style='color:#6B8577'>(se arma sola; edítala si "
                       "quieres)</span>"))
    resp = QPlainTextEdit()
    v.addWidget(resp, 1)
    estado = {"editada": False}
    resp.textChanged.connect(lambda: estado.__setitem__("editada", estado["editada"] or resp.hasFocus()))

    def resultado():
        return opciones[grupo.checkedId()] if grupo.checkedId() >= 0 else ""

    def armar():
        r = resultado()
        lista = CA.motivos(tipo, r) if r else []
        actual = c_mot.currentText()
        c_mot.blockSignals(True)
        c_mot.clear()
        c_mot.addItem("— elige el motivo —", "")
        for m in lista:
            c_mot.addItem(m, m)
        c_mot.setCurrentIndex(max(0, c_mot.findText(actual)))
        c_mot.blockSignals(False)
        l_mot.setVisible(bool(lista))
        c_mot.setVisible(bool(lista))
        if r and not estado["editada"]:
            resp.blockSignals(True)
            resp.setPlainText(CA.respuesta_cliente(tipo, rec.caso, r, c_mot.currentData() or "", nota.toPlainText(),
                                                   nucleo.cfg.nombre_visible))
            resp.blockSignals(False)
    grupo.idClicked.connect(lambda _i: armar())
    c_mot.currentIndexChanged.connect(lambda _i: armar())
    nota.textChanged.connect(armar)
    armar()
    fila = QHBoxLayout()
    b_copiar, b_mail = QPushButton("Copiar respuesta"), QPushButton("Enviar por correo…")
    for b in (b_copiar, b_mail):
        b.setProperty("secundario", True)
    b_copiar.clicked.connect(lambda: QApplication.clipboard().setText(resp.toPlainText()))

    def correo():
        import re as _re
        para = ""
        if rec.correo_id:
            c = next((x for x in nucleo.correos if x.id == rec.correo_id), None)
            para = c.remitente if c else ""
        m = _re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", para)
        nucleo.redactar(m.group(0) if m else "", f"Respuesta a su solicitud {rec.caso.get('tipo', '')}"
                        + (f" N° {rec.caso['numero']}" if rec.caso.get("numero") else ""), resp.toPlainText())
    b_mail.clicked.connect(correo)
    fila.addWidget(b_copiar)
    fila.addWidget(b_mail)
    fila.addStretch(1)
    b_no, b_si = QPushButton("Cancelar"), QPushButton("Cerrar caso")
    b_no.setProperty("secundario", True)
    b_no.clicked.connect(d.reject)

    def ok():
        if grupo.checkedId() < 0:
            QMessageBox.information(d, "Cerrar caso", "Elige el resultado: " + " o ".join(opciones) + ".")
            return
        if c_mot.isVisible() and not c_mot.currentData():
            QMessageBox.information(d, "Cerrar caso", f"Elige el motivo del resultado «{resultado()}».")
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
        nucleo.cerrar_caso(rec, k.isChecked(), nota.toPlainText(), resultado(), c_mot.currentData() or "",
                           resp.toPlainText())
        return True
    return False


def pedir_promesa(nucleo, rec, parent=None) -> bool:
    from PySide6.QtCore import QDateTime
    from PySide6.QtWidgets import QDateTimeEdit
    d = QDialog(parent)
    d.setWindowTitle("Promesa al cliente")
    d.setStyleSheet(QSS)
    v = QVBoxLayout(d)
    from .estilo import encabezado
    v.addWidget(QLabel(encabezado("Promesa al cliente", html.escape(rec.titulo)) +
                       "<br><br>¿Para cuándo le prometiste respuesta al cliente?<br>"
                       "<span style='color:#6B8577'>Te aviso 30 min antes y a la hora; si no se cumple, alerto al "
                       "líder.</span>", wordWrap=True))
    previo = rec.caso.get("promesa")
    e = QDateTimeEdit(QDateTime.fromString(previo, "yyyy-MM-ddTHH:mm") if previo
                      else QDateTime.currentDateTime().addSecs(3600), calendarPopup=True)
    e.setDisplayFormat("dd/MM/yyyy HH:mm")
    v.addWidget(e)
    fila = QHBoxLayout()
    fila.addStretch(1)
    b_q, b_no, b_si = QPushButton("Quitar promesa"), QPushButton("Cancelar"), QPushButton("Guardar")
    for b in (b_q, b_no):
        b.setProperty("secundario", True)
    b_q.setVisible(bool(previo))
    resultado = {"quitar": False}
    b_q.clicked.connect(lambda: (resultado.__setitem__("quitar", True), d.accept()))
    b_no.clicked.connect(d.reject)
    b_si.clicked.connect(d.accept)
    for b in (b_q, b_no, b_si):
        fila.addWidget(b)
    v.addLayout(fila)
    if d.exec():
        nucleo.poner_promesa(rec, None if resultado["quitar"] else e.dateTime().toPython())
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
               "reincidente_aviso": ("#7A1F1A", "#F6D9D6", "🔁 Reincidencia en tu equipo"),
               "sin_lider": ("#C0433C", "#FBE7E5", "⚠ Caso sin líder disponible"),
               "promesa": ("#3E7CB1", "#E6EEF7", "📞 Promesa al cliente"),
               "promesa_incumplida": ("#C0433C", "#FBE7E5", "📞 Promesa al cliente incumplida")}

    def __init__(self, nivel: str, titulo: str, lineas: list[str], dato, tomado: bool = True):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.dato = dato
        borde, fondo, cab = self.COLORES.get(nivel, self.COLORES["nuevo"])
        self.setAttribute(Qt.WA_TranslucentBackground)          # esquinas redondeadas de verdad
        self.setStyleSheet(QSS + f"QFrame#pop {{ background: #FFFFFF; border: 2px solid {borde}; border-radius: 22px; }}"
                           f"QLabel#chip {{ background: {fondo}; color: {borde}; border-radius: 11px; padding: 3px 10px;"
                           " font-size: 12px; font-weight: 800; }")
        afuera = QVBoxLayout(self)
        afuera.setContentsMargins(0, 0, 0, 0)
        caja = QFrame(objectName="pop")
        afuera.addWidget(caja)
        v = QVBoxLayout(caja)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(6)
        chip = QLabel(cab)
        chip.setStyleSheet(f"background: {fondo}; color: {borde}; border: none; border-radius: 11px;"
                           " padding: 0 10px; font-size: 12px; font-weight: 800;")
        chip.setFixedHeight(24)
        fila_chip = QHBoxLayout()
        fila_chip.addWidget(chip)
        fila_chip.addStretch(1)
        v.addLayout(fila_chip)
        v.addWidget(QLabel(f"<b style='font-size:16px;font-weight:800;color:#16301F'>{html.escape(titulo)}</b>",
                           wordWrap=True))
        for x in lineas:
            v.addWidget(QLabel(html.escape(x), wordWrap=True))
        fila = QHBoxLayout()
        botones = []
        if nivel == "sin_lider":
            botones += [("reasignar", "↪ Reasignar…", False), ("abrir", "Ver tablero", True)]
        elif nivel in ("promesa", "promesa_incumplida"):
            botones += [("abrir", "Ver", True), ("cumplida", "✔ Ya le respondí", False)]
        elif nivel not in ("ejecutivo", "reincidente_aviso", "sin_lider"):
            if not tomado:
                botones.append(("tomar", "✋ Lo tomo", False))
            botones += [("abrir", "Ver", True), ("cerrar", "Cerrar caso", True)]
        else:
            botones.append(("abrir", "Ver tablero", True))
        if nivel != "sin_lider":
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
        fin = QPoint(pant.right() - self.width() - 20, pant.bottom() - self.height() - 20 - apilado)
        from .modernos import deslizar_entrada
        deslizar_entrada(self, fin)
        self.raise_()


class DialogoTiposCaso(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Tipos de caso")
        self.setStyleSheet(QSS)
        self.resize(820, 520)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Tipos de caso</b><br><span style='color:#4A7560'>Plazo en "
                           "horas (por ejemplo 2, 48, 0.5) o «fin_dia» para «dentro del mismo día». En la plantilla "
                           "puedes usar {cliente}, {numero} y {fecha}.</span>", wordWrap=True))
        self.t = QTableWidget(0, 5)
        self.t.setHorizontalHeaderLabels(["Tipo", "Plazo", "Respuestas al cerrar", "Plantilla", "Horario laboral"])
        self.t.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.t.setColumnWidth(2, 170)
        self.t.setColumnWidth(4, 110)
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
        b_av = QPushButton("Motivos y respuestas…")
        b_av.setProperty("secundario", True)
        b_av.setToolTip("Motivos a elegir y texto de respuesta al cliente para cada resultado")
        b_av.clicked.connect(self._avanzado)
        fila.addWidget(b_mas)
        fila.addWidget(b_menos)
        fila.addWidget(b_av)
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
        hab = QTableWidgetItem("Sí" if CA.habiles(tp) else "No")
        hab.setFlags(hab.flags() & ~Qt.ItemIsEditable)
        hab.setCheckState(Qt.Checked if CA.habiles(tp) else Qt.Unchecked)
        hab.setToolTip("Marcado: el plazo cuenta solo en tu jornada y días hábiles (sin feriados)")
        self.t.setItem(i, 4, hab)
        self.t.item(i, 0).setData(Qt.UserRole, {"motivos": tp.get("motivos") or {}, "respuestas": tp.get("respuestas") or {}})

    def _avanzado(self):
        fila = self.t.currentRow()
        if fila < 0:
            QMessageBox.information(self, "Tipos de caso", "Elige un tipo de la lista.")
            return
        nombre = self.t.item(fila, 0).text()
        res = [x.strip() for x in self.t.item(fila, 2).text().split(",") if x.strip()]
        extra = self.t.item(fila, 0).data(Qt.UserRole) or {"motivos": {}, "respuestas": {}}
        tp = {"nombre": nombre, **extra}
        d = QDialog(self)
        d.setWindowTitle(f"Motivos y respuestas · {nombre}")
        d.setStyleSheet(QSS)
        d.resize(640, 120 + 230 * max(1, len(res)))
        v = QVBoxLayout(d)
        from .estilo import encabezado
        v.addWidget(QLabel(encabezado(f"Motivos y respuestas · {html.escape(nombre)}")))
        v.addWidget(QLabel("Motivos separados por «;» (vacío = no se pide motivo). En la respuesta puedes usar "
                           "{cliente}, {numero}, {tipo}, {motivo}, {nota} y {mi_nombre}.", wordWrap=True,
                           objectName="sub"))
        campos = {}
        for r in res:
            v.addWidget(QLabel(f"<b>{html.escape(r)}</b>"))
            e_m = QLineEdit("; ".join(CA.motivos(tp, r)))
            e_r = QPlainTextEdit(((tp.get("respuestas") or {}).get(r)) or CA.RESPUESTAS_DEFECTO.get(r, ""))
            e_r.setMaximumHeight(140)
            v.addWidget(e_m)
            v.addWidget(e_r)
            campos[r] = (e_m, e_r)
        fila_b = QHBoxLayout()
        fila_b.addStretch(1)
        b_ok = QPushButton("Aceptar")
        b_ok.clicked.connect(d.accept)
        fila_b.addWidget(b_ok)
        v.addLayout(fila_b)
        if d.exec():
            mot = {r: [x.strip() for x in e_m.text().split(";") if x.strip()] for r, (e_m, _e) in campos.items()}
            rsp = {r: e_r.toPlainText() for r, (_e, e_r) in campos.items()}
            self.t.item(fila, 0).setData(Qt.UserRole, {"motivos": mot, "respuestas": rsp})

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
                extra = self.t.item(i, 0).data(Qt.UserRole) or {}
                tipos.append({"nombre": nombre, "plazo": plazo, "resultados": res or ["Atendido", "Rechazado"],
                              "plantilla": (self.t.item(i, 3).data(Qt.UserRole) or "") if self.t.item(i, 3) else "",
                              "habiles": bool(self.t.item(i, 4) and self.t.item(i, 4).checkState() == Qt.Checked),
                              **({"motivos": extra["motivos"]} if extra.get("motivos") else {}),
                              **({"respuestas": extra["respuestas"]} if extra.get("respuestas") else {})})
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
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Casos del equipo</b> <span style='color:#4A7560'>· todos los "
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
        self.l_met = QLabel(objectName="sub", wordWrap=True)
        v.addWidget(self.l_met)
        self.t = QTableWidget(0, 9)
        self.t.setHorizontalHeaderLabels(["", "Tipo", "N°", "Cliente", "Título", "Agente", "Líder", "Plazo", "Estado"])
        self.t.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        for c, w in ((0, 34), (1, 140), (2, 70), (3, 120), (5, 115), (6, 110), (7, 130), (8, 230)):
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
        self.b_linea = QPushButton("Línea de tiempo")
        self.b_linea.setProperty("secundario", True)
        self.b_linea.setToolTip("Los casos de hoy por líder, con su plazo; arrastra uno a otro líder para reasignarlo")
        self.b_linea.clicked.connect(self._linea)
        abajo.addWidget(self.b_linea)
        self.b_reasig = QPushButton("↪ Reasignar a otro líder…")
        self.b_reasig.setProperty("secundario", True)
        self.b_reasig.setVisible(nucleo.soy_lider())
        self.b_reasig.clicked.connect(self._reasignar)
        abajo.addWidget(self.b_reasig)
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

    def _linea(self):
        from .estilo import encabezado
        from .linea_tiempo import VistaLinea
        d = QDialog(self)
        d.setWindowTitle("Casos por líder")
        d.resize(1180, 640)
        v = QVBoxLayout(d)
        v.addWidget(QLabel(encabezado("Casos por líder", "Cada caso va de su registro a su vencimiento; "
                                      "arrastra uno a otro líder para reasignarlo")))
        vista = VistaLinea(self.n, None, "casos", d)
        v.addWidget(vista, 1)
        b = QPushButton("Cerrar")
        b.setProperty("secundario", True)
        b.clicked.connect(d.accept)
        fila = QHBoxLayout()
        fila.addStretch(1)
        fila.addWidget(b)
        v.addLayout(fila)
        d.exec()
        self.refrescar()

    def todos(self) -> list:
        """(tambien lo usa la app para el reporte automatico, con `self.n`)."""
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
        m = CA.metricas(recs)
        partes = []
        ret = m["retencion"]
        if ret["pct"] is not None:
            partes.append(f"Retención de cancelaciones: <b>{ret['pct']}%</b> ({ret['retenidos']} retenidas / "
                          f"{ret['ingresados']} ingresadas)")
        toma = [f"{html.escape(k)}: {v['mediana_tomar']} min" for k, v in sorted(m["lideres"].items())
                if v.get("mediana_tomar") is not None]
        if toma:
            partes.append("Tiempo hasta tomar (mediana): " + " · ".join(toma))
        top = sorted(((n_, mo, k) for k, d in m["motivos"].items() for mo, n_ in d.items()), reverse=True)[:3]
        if top:
            partes.append("Motivos más frecuentes: " + " · ".join(f"{html.escape(mo)} ({html.escape(k[1])}, {n_})"
                                                                for n_, mo, k in top))
        self.l_met.setText("<br>".join(partes))
        self._recs = recs
        self.t.setRowCount(len(recs))
        for i, r in enumerate(recs):
            c = r.caso
            e, resta = CA.estado(c)
            if e == "cerrado":
                plazo = "a tiempo" if c.get("a_tiempo") else "fuera de plazo"
                est = (c.get("resultado") or "cerrado") + (f" · {c['motivo']}" if c.get("motivo") else "") \
                    + (" · informó" if c.get("informado") else "")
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

    def _reasignar(self):
        fila = self.t.currentRow()
        if not (0 <= fila < len(self._recs)):
            QMessageBox.information(self, "Reasignar", "Elige un caso de la lista.")
            return
        r = self._recs[fila]
        if not r.pendiente or r.caso.get("cerrado"):
            QMessageBox.information(self, "Reasignar", "Ese caso ya está cerrado.")
            return
        u = elegir_lider(self.n, self, excluir=r.asignado_a)
        if u:
            from PySide6.QtWidgets import QInputDialog
            motivo, _ = QInputDialog.getText(self, "Reasignar", "Motivo (queda en el reporte):",
                                             text="El líder no está disponible")
            self.n.reasignar_caso(r.id, r.asignado_a, u, motivo.strip())
            QMessageBox.information(self, "Reasignar", f"Listo: «{r.titulo[:50]}» pasa a {u.get('nombre', '')}.")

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


class DialogoTurnos(QDialog):
    """Lider de turno (guardia): a quien van los casos cuando el lider habitual no esta en su horario."""
    DIAS = ["L", "M", "X", "J", "V", "S", "D"]

    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Líder de turno")
        self.setStyleSheet(QSS)
        self.resize(720, 460)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Líder de turno</b><br><span style='color:#4A7560'>Si el líder "
                           "habitual está fuera de su horario (almuerzo, salida), ausente o desconectado, el caso va al "
                           "líder de turno de esa franja. Días como «L-V» o «L,M,X».</span>", wordWrap=True))
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels(["Líder", "Días", "Desde", "Hasta"])
        self.t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.t.verticalHeader().hide()
        self.t.verticalHeader().setDefaultSectionSize(38)
        v.addWidget(self.t, 1)
        self.lideres = nucleo.lideres() + ([{"usuario": nucleo.cfg.usuario, "nombre": nucleo.cfg.nombre_visible}]
                                           if nucleo.cfg.perfil == "supervisor" else [])
        for t in nucleo.turnos():
            self._fila(t)
        fila = QHBoxLayout()
        b_mas, b_menos = QPushButton("Agregar turno"), QPushButton("Quitar")
        for b in (b_mas, b_menos):
            b.setProperty("secundario", True)
        b_mas.clicked.connect(lambda: self._fila({"dias": [0, 1, 2, 3, 4], "desde": "13:00", "hasta": "14:00"}))
        b_menos.clicked.connect(lambda: self.t.currentRow() >= 0 and self.t.removeRow(self.t.currentRow()))
        fila.addWidget(b_mas)
        fila.addWidget(b_menos)
        fila.addStretch(1)
        b_g = QPushButton("Guardar para el equipo")
        b_g.clicked.connect(self._guardar)
        b_g.setEnabled(nucleo.soy_lider() and bool(nucleo.cfg.carpeta_red))
        fila.addWidget(b_g)
        v.addLayout(fila)

    def _dias_txt(self, dias) -> str:
        if dias is None:
            return "L-D"
        if sorted(dias) == [0, 1, 2, 3, 4]:
            return "L-V"
        return ",".join(self.DIAS[d] for d in sorted(dias))

    @classmethod
    def _dias(cls, txt: str):
        txt = txt.upper().replace(" ", "")
        if not txt or txt == "L-D":
            return None
        out = set()
        for parte in txt.split(","):
            if "-" in parte:
                a, b = parte.split("-", 1)
                if a in cls.DIAS and b in cls.DIAS:
                    out |= set(range(cls.DIAS.index(a), cls.DIAS.index(b) + 1))
            elif parte in cls.DIAS:
                out.add(cls.DIAS.index(parte))
        return sorted(out)

    def _fila(self, t: dict):
        i = self.t.rowCount()
        self.t.insertRow(i)
        c = QComboBox()
        for u in self.lideres:
            c.addItem(u.get("nombre") or u["usuario"], u)
        c.setCurrentIndex(max(0, next((k for k, u in enumerate(self.lideres) if u["usuario"] == t.get("usuario")), 0)))
        self.t.setCellWidget(i, 0, c)
        self.t.setItem(i, 1, QTableWidgetItem(self._dias_txt(t.get("dias"))))
        self.t.setItem(i, 2, QTableWidgetItem(t.get("desde", "")))
        self.t.setItem(i, 3, QTableWidgetItem(t.get("hasta", "")))

    def _guardar(self):
        turnos = []
        for i in range(self.t.rowCount()):
            u = self.t.cellWidget(i, 0).currentData()
            if u:
                turnos.append({"usuario": u["usuario"], "nombre": u.get("nombre", ""),
                               "dias": self._dias(self.t.item(i, 1).text() if self.t.item(i, 1) else ""),
                               "desde": (self.t.item(i, 2).text() if self.t.item(i, 2) else "").strip() or "00:00",
                               "hasta": (self.t.item(i, 3).text() if self.t.item(i, 3) else "").strip() or "23:59"})
        try:
            self.n.guardar_turnos(turnos)
        except OSError as e:
            QMessageBox.warning(self, "Líder de turno", f"No pude guardar en la carpeta de red: {e}")
            return
        self.accept()


class PantallaVivo(QDialog):
    """Pantalla en vivo para un monitor de la sala: contadores grandes y cuenta regresiva,
    con el mismo estilo claro del resto de Enaap (letras grandes para verse de lejos)."""

    TARJETAS = (("abiertos", "Abiertos", "hoy", None), ("por_vencer", "Por vencer", "recordatorio", "#C6821E"),
                ("vencidos", "Vencidos", "alerta", "#C0433C"), ("sin_tomar", "Sin tomar", "equipo", "#A8650F"))

    def __init__(self, nucleo, parent=None):
        super().__init__(parent, Qt.Window)
        self.n = nucleo
        self.setWindowTitle("Casos en vivo · Agente Enaap")
        self.setStyleSheet(QSS + "QFrame#vivo { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 24px; }"
                           "QFrame#vivo_dest { border: none; border-radius: 24px; background: qlineargradient("
                           "x1:0, y1:0, x2:1, y2:1, stop:0 #13704B, stop:1 #0D5A3C); } QLabel { background: transparent; }")
        self.resize(1280, 760)
        v = QVBoxLayout(self)
        v.setContentsMargins(32, 24, 32, 24)
        v.setSpacing(18)
        cab = QHBoxLayout()
        from .estilo import encabezado
        tit = QLabel(encabezado("Casos en vivo", "Se actualiza solo cada 5 segundos · ordenados por lo que vence primero")
                     .replace("font-size:24px", "font-size:34px").replace("font-size:13px", "font-size:17px"))
        cab.addWidget(tit)
        cab.addStretch(1)
        self.l_hora = QLabel()
        self.l_hora.setStyleSheet("background: #0D5A3C; color: #FFFFFF; border-radius: 22px; padding: 0 18px;"
                                  " font-size: 26px; font-weight: 800;")
        self.l_hora.setFixedHeight(46)
        cab.addWidget(self.l_hora)
        b_full = QPushButton("Pantalla completa (F11)")
        b_full.setProperty("secundario", True)
        b_full.clicked.connect(self._alternar)
        cab.addWidget(b_full)
        v.addLayout(cab)
        fila = QHBoxLayout()
        fila.setSpacing(16)
        self.cuentas = {}
        from .iconos import pixmap
        for clave, titulo, ic, color in self.TARJETAS:
            caja = QFrame(objectName="vivo" if color else "vivo_dest")
            caja.setMinimumHeight(150)
            cv = QVBoxLayout(caja)
            cv.setContentsMargins(24, 18, 24, 18)
            arriba = QHBoxLayout()
            l_ic = QLabel()
            l_ic.setPixmap(pixmap(ic, color or "#7FE0B0", 22, 2.4))
            l_tit = QLabel(titulo)
            l_tit.setStyleSheet(f"font-size: 20px; font-weight: 700; color: {'#4A7560' if color else '#BFE3CF'};")
            arriba.addWidget(l_ic)
            arriba.addWidget(l_tit, 1)
            cv.addLayout(arriba)
            l_num = QLabel("0")
            l_num.setStyleSheet(f"font-size: 72px; font-weight: 800; color: {color or '#FFFFFF'};")
            cv.addWidget(l_num)
            self.cuentas[clave] = l_num
            fila.addWidget(caja)
        v.addLayout(fila)
        self.lista = QTableWidget(0, 6)
        self.lista.setHorizontalHeaderLabels(["", "Caso", "Tipo", "Líder", "Agente", "Plazo"])
        self.lista.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for c, w in ((0, 56), (2, 220), (3, 200), (4, 200), (5, 280)):
            self.lista.setColumnWidth(c, w)
        self.lista.verticalHeader().hide()
        self.lista.verticalHeader().setDefaultSectionSize(54)
        self.lista.setShowGrid(False)
        self.lista.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.lista.setStyleSheet("QTableWidget { font-size: 20px; } QHeaderView::section { font-size: 15px; }")
        v.addWidget(self.lista, 1)
        self._previo = {}
        self.t = QTimer(self, interval=5_000, timeout=self.refrescar)
        self.t.start()
        self.t_red = QTimer(self, interval=60_000, timeout=self.n.refrescar_equipo)
        self.t_red.start()
        self.refrescar()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_F11:
            self._alternar()
        else:
            super().keyPressEvent(e)

    def _alternar(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def refrescar(self):
        from PySide6.QtGui import QColor
        self.l_hora.setText(datetime.now().strftime("%H:%M"))
        por_id = {r.id: r for r in getattr(self.n, "casos_equipo", [])}
        for r in self.n.casos():
            if not r.caso.get("seguimiento"):
                por_id[r.id] = r
        abiertos = [r for r in por_id.values() if r.pendiente and not r.caso.get("cerrado")]
        res = CA.resumen({"x": abiertos})
        from .modernos import contar
        for k, l in self.cuentas.items():
            contar(l, self._previo.get(k, 0), int(res[k]))
            self._previo[k] = int(res[k])
        orden = sorted(abiertos, key=lambda r: r.caso.get("vence", ""))
        self.lista.setRowCount(len(orden))
        color = {"vencido": "#C0433C", "rojo": "#C6821E", "ambar": "#A8780F", "verde": "#188A5C"}
        for i, r in enumerate(orden):
            c = r.caso
            e, resta = CA.estado(c)
            vals = [CA.EMOJI.get(e, ""), r.titulo, c.get("tipo", ""), c.get("lider_nombre", ""),
                    c.get("creado_por_nombre", ""), CA.texto_restante(resta) + ("" if c.get("tomado") else " · sin tomar")]
            for j, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if j == 5:
                    it.setForeground(QColor(color.get(e, "#16301F")))
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.lista.setItem(i, j, it)


def elegir_lider(nucleo, parent=None, excluir: str = "") -> dict | None:
    """Lista de lideres con su disponibilidad, para reasignar un caso."""
    from PySide6.QtWidgets import QInputDialog
    ahora = datetime.now()
    lideres = [u for u in nucleo.lideres() if u["usuario"] != excluir]
    if nucleo.cfg.perfil == "supervisor" and nucleo.cfg.usuario != excluir:
        lideres.append({"usuario": nucleo.cfg.usuario, "nombre": nucleo.cfg.nombre_visible + " (yo)",
                        "ultima_conexion": ahora.isoformat()})
    if not lideres:
        QMessageBox.information(parent, "Reasignar", "No hay otros líderes registrados en Enaap.")
        return None
    etiquetas = [f"{u.get('nombre') or u['usuario']} — {'disponible' if CA.disponible(u, ahora) else 'no disponible'}"
                 for u in lideres]
    elec, ok = QInputDialog.getItem(parent, "Reasignar caso", "¿A qué líder se lo paso?", etiquetas, 0, False)
    return lideres[etiquetas.index(elec)] if ok else None
