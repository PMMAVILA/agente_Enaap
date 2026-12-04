"""Tablero del equipo: carga por persona, alertas y reasignacion con un clic."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QPushButton, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from .. import tablero as T
from ..config import NOMBRE_PERFIL
from .estilo import COLORS, QSS
from .iconos import icono
from .modernos import Mosaico

ROL = Qt.UserRole + 3


def _hoy() -> str:
    from datetime import date
    return date.today().isoformat()
NIVEL = {"ligera": ("#188A5C", "Ligera"), "media": ("#C6821E", "Media"), "alta": ("#C0433C", "Alta")}
COLUMNAS = ["Persona", "Carga", "Pend.", "Venc.", "Crít.", "Correos", "Sin resp.", "Racha", "Hoy", "7 días",
            "Estado"]
AYUDA = ["", "Pendientes + vencidos y críticos (doble) + correos y enviados sin respuesta (mitad)",
         "Tareas pendientes", "Tareas vencidas", "Tareas críticas", "Correos por atender",
         "Correos enviados que esperan respuesta", "Días seguidos cumpliendo la meta", "Logros de hoy / meta",
         "Días con meta cumplida en la última semana", "Última conexión"]


def _boton(texto, ic, sec=True):
    b = QPushButton(f" {texto}")
    b.setProperty("secundario", sec)
    b.setCursor(Qt.PointingHandCursor)
    b.setIcon(icono(ic, "#12704A" if sec else "#FFFFFF", 16))
    return b


class _BarraCarga(QStyledItemDelegate):
    """Barra de carga coloreada por nivel (verde / ambar / rojo)."""

    def paint(self, p: QPainter, opt, idx):
        f: T.Fila = idx.data(ROL)
        if f is None:
            return super().paint(p, opt, idx)
        maximo = idx.model().property("maximo") or 1
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(opt.rect).adjusted(8, opt.rect.height() / 2 - 5, -42, -(opt.rect.height() / 2 - 5))
        fondo = QPainterPath()
        fondo.addRoundedRect(r, 5, 5)
        p.fillPath(fondo, QColor("#EDF3EE"))
        color, nombre = NIVEL[f.nivel]
        lleno = QRectF(r.left(), r.top(), max(6.0, r.width() * min(1.0, f.carga / maximo)), r.height())
        barra = QPainterPath()
        barra.addRoundedRect(lleno, 5, 5)
        p.fillPath(barra, QColor(color))
        fuente = QFont("Archivo")
        fuente.setPixelSize(11)
        fuente.setWeight(QFont.DemiBold)
        p.setFont(fuente)
        p.setPen(QColor(color))
        p.drawText(QRectF(r.right() + 6, opt.rect.top(), 40, opt.rect.height()), Qt.AlignVCenter | Qt.AlignLeft, nombre)
        p.restore()


class TableroEquipo(QWidget):
    ver_agenda = Signal(str)            # usuario: abrir su agenda en «Agenda del equipo»
    pedir_reporte = Signal()
    pedir_retos = Signal()

    def __init__(self, nucleo):
        super().__init__()
        self.n = nucleo
        self._filas: list[T.Fila] = []
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.m_personas = Mosaico("equipo", "#E3F1E8", "#188A5C", "Personas")
        self.m_pend = Mosaico("hoy", "#E6EEF7", "#3E7CB1", "Pendientes")
        self.m_venc = Mosaico("recordatorio", "#FBE7E5", "#C0433C", "Vencidos")
        self.m_seg = Mosaico("enviado", "#FDF1E4", "#C6821E", "Sin respuesta")
        self.m_cumpl = Mosaico("avance", "#E3F1E8", "#188A5C", "Meta 7 días")
        for m in (self.m_personas, self.m_pend, self.m_venc, self.m_seg, self.m_cumpl):
            tiles.addWidget(m)
        v.addLayout(tiles)

        self.l_alerta = QLabel(wordWrap=True)
        self.l_alerta.setStyleSheet("background: #FBF0DA; color: #7A5010; border-radius: 12px; padding: 10px 14px;"
                                    " font-weight: 600;")
        self.caja_alerta = QWidget()
        ha = QHBoxLayout(self.caja_alerta)
        ha.setContentsMargins(0, 0, 0, 0)
        ha.addWidget(self.l_alerta, 1)
        self.b_reparto = _boton("Ver reparto sugerido", "equipo", False)
        self.b_reparto.clicked.connect(self.reparto_sugerido)
        ha.addWidget(self.b_reparto)
        self.l_aprob_box = ha
        self.caja_alerta.hide()
        v.addWidget(self.caja_alerta)
        self.l_reto = QLabel(wordWrap=True)
        self.l_reto.setStyleSheet("background: #EFE8FB; color: #4B2E8C; border-radius: 12px; padding: 10px 14px;"
                                  " font-weight: 600;")
        self.l_reto.hide()
        v.addWidget(self.l_reto)

        self.t = QTableWidget(0, len(COLUMNAS))
        self.t.setHorizontalHeaderLabels(COLUMNAS)
        for c, ayuda in enumerate(AYUDA):
            if ayuda:
                self.t.horizontalHeaderItem(c).setToolTip(ayuda)
        h = self.t.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setSectionResizeMode(1, QHeaderView.Fixed)
        self.t.setColumnWidth(1, 130)
        for c in range(2, len(COLUMNAS)):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.t.setItemDelegateForColumn(1, _BarraCarga(self.t))
        self.t.verticalHeader().hide()
        self.t.verticalHeader().setDefaultSectionSize(46)
        self.t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.t.setShowGrid(False)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.setSelectionMode(QAbstractItemView.SingleSelection)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.doubleClicked.connect(lambda *_: self._ver_agenda())
        # dos vistas: tarjetas (una por persona, con su avance en anillo) o la tabla detallada
        from PySide6.QtWidgets import QScrollArea, QStackedWidget
        from . import tema
        from .cristal import VistaTarjetas
        vistas = QHBoxLayout()
        vistas.setSpacing(6)
        self.b_tarjetas = QPushButton("Tarjetas")
        self.b_tabla = QPushButton("Tabla")
        for b in (self.b_tarjetas, self.b_tabla):
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setProperty("secundario", True)
            vistas.addWidget(b)
        vistas.addStretch(1)
        v.addLayout(vistas)
        self.tarjetas = VistaTarjetas()
        self.tarjetas.avisar.connect(lambda f: (self._elegir(f), self._aviso()))
        self.tarjetas.agenda.connect(lambda f: (self._elegir(f), self._ver_agenda()))
        caja = QScrollArea()
        caja.setWidgetResizable(True)
        caja.setFrameShape(QScrollArea.NoFrame)
        caja.setWidget(self.tarjetas)
        self.pila = QStackedWidget()
        self.pila.addWidget(caja)
        self.pila.addWidget(self.t)
        self.b_tarjetas.clicked.connect(lambda: self._vista(0))
        self.b_tabla.clicked.connect(lambda: self._vista(1))
        self._vista(0 if tema.es_cristal() else 1)
        if not tema.es_cristal():                 # las tarjetas son parte del tema cristal
            self.b_tarjetas.hide()
            self.b_tabla.hide()
        v.addWidget(self.pila, 1)

        fila = QHBoxLayout()
        b_agenda = _boton("Ver su agenda", "agenda")
        b_tarea = _boton("Asignar tarea", "mas")
        b_bal = _boton("Balancear", "equipo", False)
        b_aviso = _boton("Enviar aviso", "enviado")
        b_aviso.clicked.connect(self._aviso)
        b_reto = _boton("Reto", "avance")
        b_reto.setToolTip("Reto de la semana para el equipo")
        b_reto.clicked.connect(self.pedir_retos.emit)
        b_rep = _boton("Reporte semanal", "avance")
        b_rep.setToolTip("Excel con el equipo, las actas y los avisos de la semana")
        b_rep.clicked.connect(self.pedir_reporte.emit)
        b_tend = _boton("Tendencias", "avance")
        b_tend.setToolTip("Últimas 8 semanas por persona: completadas, correos, vencidos y cumplimiento")
        b_tend.clicked.connect(self._tendencias)
        b_act = _boton("", "refrescar")
        b_act.setToolTip("Actualizar")
        b_agenda.clicked.connect(self._ver_agenda)
        b_tarea.clicked.connect(self._asignar)
        b_bal.clicked.connect(self._balancear)
        b_act.clicked.connect(self.n.refrescar_equipo)
        self.l_est = QLabel(objectName="sub")
        from PySide6.QtWidgets import QMenu
        from .iconos import icono as icono_svg
        b_mas = _boton("Más", "mas")
        menu = QMenu(b_mas)
        menu.addAction(icono_svg("check"), "👏 Reconocer a la persona elegida…", self._reconocer)
        menu.addAction(icono_svg("resumen"), "Indicadores para gerencia (PDF)", self._indicadores)
        menu.addSeparator()
        menu.addAction(icono_svg("avance"), "Tendencias (8 semanas)", self._tendencias)
        menu.addAction(icono_svg("avance"), "Reporte semanal (Excel)", self.pedir_reporte.emit)
        menu.addAction(icono_svg("avance"), "Reto de la semana", self.pedir_retos.emit)
        b_mas.setMenu(menu)
        self.b_aprob = _boton("Por aprobar", "check", False)
        self.b_aprob.setToolTip("Tareas de tu equipo que esperan tu visto bueno")
        self.b_aprob.clicked.connect(self._aprobaciones)
        self.b_aprob.hide()
        menu.addAction(icono_svg("check"), "Por aprobar (visto bueno)…", self._aprobaciones)
        menu.addAction(icono_svg("tablero"), "📋 Casos del equipo (y exportar bitácora)…", self._casos_equipo)
        menu.addAction(icono_svg("ajustes"), "Líderes autorizados…", self._autorizados)
        menu.addAction(icono_svg("agenda"), "Líder de turno…", self._turnos)
        menu.addAction(icono_svg("tablero"), "📺 Pantalla en vivo de casos", self._vivo)
        menu.addAction(icono_svg("avance"), "🗺 Mapa de calor de la operación", self._mapa)
        self.l_aprob_box.addWidget(self.b_aprob)
        for w in (b_agenda, b_tarea, b_aviso, b_mas, b_bal):
            fila.addWidget(w)
        fila.addStretch(1)
        fila.addWidget(self.l_est)
        fila.addWidget(b_act)
        v.addLayout(fila)

    # ------------------------------------------------------------------ datos
    def _yo(self) -> dict:
        cfg = self.n.cfg
        return {"usuario": cfg.usuario, "nombre": f"{cfg.nombre_visible} (tú)", "perfil": cfg.perfil,
                "recs": self.n.recordatorios(), "avance": self.n._resumen_publico()}

    def refrescar(self):
        reto = self.n.reto_actual
        self._casos = self.n.resumen_casos()
        self._filas = T.filas(self.n.equipo, self.n.agendas_equipo, self._yo())
        equipo = [f for f in self._filas if not f.soy_yo]
        self.t.setRowCount(len(self._filas))
        self.t.model().setProperty("maximo", max([f.carga for f in self._filas] + [1]))
        for i, f in enumerate(self._filas):
            meta = f"{f.hoy}/{f.meta}" if f.meta else str(f.hoy)
            cumpl = f"{round(f.cumplimiento)}%" if f.cumplimiento is not None else "—"
            estado = f.estado.replace("concentrado hasta", "concentrado ·")
            gana = reto and not f.soy_yo and any(
                ((u.get("avance") or {}).get("reto") or {}).get("cumplido") and u["usuario"] == f.usuario
                and ((u.get("avance") or {}).get("reto") or {}).get("semana") == reto["semana"] for u in self.n.equipo)
            av = next(((u.get("avance") or {}) for u in self.n.equipo if u["usuario"] == f.usuario), {})
            pulso = {"tranquilo": " 😌", "a_tope": " 😅", "ayuda": " 🙋"}.get(av.get("pulso", ""), "") \
                if not f.soy_yo else {"tranquilo": " 😌", "a_tope": " 😅", "ayuda": " 🙋"}.get(
                    self.n.cfg.pulso_valor if self.n.cfg.pulso_fecha == _hoy() else "", "")
            kudos = getattr(self.n, "reconocimientos_semana", {}).get(f.usuario, 0)
            pc = self._casos["por_persona"].get(f.usuario, {})
            casos_txt = (f"  📋{pc['abiertos']}" + (f" ⛔{pc['vencidos']}" if pc.get("vencidos") else "")) \
                if pc.get("abiertos") else ""
            vals = [f"{'🏆 ' if gana else ''}{f.nombre}{pulso}" + (f"  👏{kudos}" if kudos else "") + casos_txt
                    + f"\n{NOMBRE_PERFIL.get(f.perfil, f.perfil)}", "", str(len(f.pendientes)),
                    str(f.vencidos), str(f.criticos), "—" if f.correos is None else str(f.correos),
                    str(f.sin_respuesta), f"{f.racha} d", meta, cumpl, estado]
            for j, val in enumerate(vals):
                it = QTableWidgetItem(val)
                it.setData(ROL, f)
                if j >= 2:
                    it.setTextAlignment(Qt.AlignCenter)
                if j == 3 and f.vencidos:
                    it.setForeground(QColor(COLORS["danger"]))
                    fnt = it.font()
                    fnt.setBold(True)
                    it.setFont(fnt)
                if j == 4 and f.criticos:
                    it.setForeground(QColor(COLORS["danger"]))
                if j == 10:
                    it.setForeground(QColor("#188A5C" if f.en_linea else COLORS["text_muted"]))
                if f.soy_yo:
                    it.setBackground(QColor("#F4F8F5"))
                self.t.setItem(i, j, it)
        self.tarjetas.poner(self._filas)
        self.m_personas.poner(str(len(equipo)))
        self.m_pend.poner(str(sum(len(f.pendientes) for f in equipo)))
        self.m_venc.poner(str(sum(f.vencidos for f in equipo)))
        self.m_seg.poner(str(sum(f.sin_respuesta for f in equipo)))
        cumpl = [f.cumplimiento for f in equipo if f.cumplimiento is not None]
        self.m_cumpl.poner(f"{round(sum(cumpl) / len(cumpl))}%" if cumpl else "—")
        if reto:
            cumplen = [u.get("nombre") or u["usuario"] for u in self.n.equipo
                       if ((u.get("avance") or {}).get("reto") or {}).get("semana") == reto["semana"]
                       and ((u.get("avance") or {}).get("reto") or {}).get("cumplido")]
            self.l_reto.setText(f"🏆 Reto de la semana: {reto['titulo']} · "
                                + (f"lo cumplen: {', '.join(cumplen)}" if cumplen else "aún nadie lo cumple"))
        self.l_reto.setVisible(bool(reto))
        altos = [f.nombre for f in equipo if f.nivel == "alta"]
        self._reparto = T.reparto_rojo(self._filas)
        ayuda = [u.get("nombre") or u["usuario"] for u in self.n.equipo
                 if (u.get("avance") or {}).get("pulso") == "ayuda"]
        if ayuda and not altos:
            self.l_alerta.setText(f"🙋 Pidieron ayuda hoy: {', '.join(ayuda)}.")
        if altos:
            self.l_alerta.setText(f"🔴 En rojo: {', '.join(altos)}."
                                  + (f" Te propongo mover {len(self._reparto)} tarea(s) a quien tiene menos carga."
                                     if self._reparto else " Nadie tiene espacio para recibir tareas ahora."))
        if altos and ayuda:
            self.l_alerta.setText(self.l_alerta.text() + f" 🙋 Pidieron ayuda: {', '.join(ayuda)}.")
        self.b_reparto.setVisible(bool(self._reparto) and bool(altos))
        self.l_alerta.setVisible(bool(altos or ayuda))
        self.caja_alerta.setVisible(bool(altos or ayuda))
        rc = self._casos
        if rc["abiertos"]:
            txt = self.l_alerta.text() if self.l_alerta.isVisible() else ""
            partes = [f"📋 {rc['abiertos']} caso(s) abierto(s)"]
            if rc["por_vencer"]:
                partes.append(f"🔴 {rc['por_vencer']} por vencer")
            if rc["vencidos"]:
                partes.append(f"⛔ {rc['vencidos']} vencido(s)")
            if rc["sin_tomar"]:
                partes.append(f"⚠ {rc['sin_tomar']} sin tomar")
            if rc["vencidos"] or rc["por_vencer"] or txt:
                self.l_alerta.setText((txt + "  ·  " if txt else "") + " · ".join(partes))
                self.l_alerta.setVisible(True)
                self.caja_alerta.setVisible(True)
        n_ap = len(self.n.por_aprobar())
        self.b_aprob.setText(f" Por aprobar ({n_ap})")
        self.b_aprob.setVisible(bool(n_ap))
        if n_ap:
            txt = self.l_alerta.text() if self.l_alerta.isVisible() else ""
            self.l_alerta.setText((txt + "  ·  " if txt else "") + f"✅ {n_ap} tarea(s) esperan tu visto bueno.")
            self.l_alerta.setVisible(True)
            self.caja_alerta.setVisible(True)
        if self.n.red_ok is False:
            self.l_est.setText(f"La carpeta {self.n.cfg.carpeta_red} no responde")
        elif self.n.equipo_actualizado:
            self.l_est.setText(f"Actualizado {self.n.equipo_actualizado:%H:%M}")
        else:
            self.l_est.setText("Cargando…")

    def _vista(self, i: int) -> None:
        self.pila.setCurrentIndex(i)
        self.b_tarjetas.setChecked(i == 0)
        self.b_tabla.setChecked(i == 1)
        for b, activo in ((self.b_tarjetas, i == 0), (self.b_tabla, i == 1)):
            b.setProperty("secundario", not activo)
            b.style().unpolish(b)
            b.style().polish(b)

    def _elegir(self, f) -> None:
        for r in range(self.t.rowCount()):
            it = self.t.item(r, 0)
            if it and it.data(ROL) is not None and it.data(ROL).usuario == f.usuario:
                self.t.selectRow(r)
                return

    def _sel(self) -> T.Fila | None:
        it = self.t.item(self.t.currentRow(), 0) if self.t.currentRow() >= 0 else None
        return it.data(ROL) if it else None

    # ------------------------------------------------------------------ acciones
    def _ver_agenda(self):
        f = self._sel()
        if f and not f.soy_yo:
            self.ver_agenda.emit(f.usuario)

    def _asignar(self):
        from PySide6.QtWidgets import QInputDialog
        f = self._sel()
        if not f or f.soy_yo:
            QMessageBox.information(self, "Tablero", "Elige a una persona del equipo.")
            return
        texto, ok = QInputDialog.getText(self, "Nueva tarea", f"Tarea para {f.nombre}:")
        if ok and texto.strip():
            self.n.asignar_nuevo(f.usuario, f.nombre, texto.strip())
            self.l_est.setText(f"Asignando a {f.nombre}…")

    def _aviso(self):
        from .avisos_acta import DialogoAviso
        f = self._sel()
        DialogoAviso(self.n, self, [f.usuario] if f and not f.soy_yo else None).exec()

    def _reconocer(self):
        f = self._sel()
        if not f or f.soy_yo:
            QMessageBox.information(self, "Reconocer", "Elige a una persona del equipo.")
            return
        from .reconocer import pedir_reconocimiento
        if pedir_reconocimiento(self.n, f.usuario, f.nombre, "", self):
            self.l_est.setText(f"👏 Reconocimiento enviado a {f.nombre}")

    def _casos_equipo(self):
        if not self.n.soy_lider():
            QMessageBox.information(self, "Casos", "Solo los líderes autorizados ven todos los casos del equipo.")
            return
        from .casos import DialogoCasosEquipo
        DialogoCasosEquipo(self.n, self).exec()

    def _turnos(self):
        from .casos import DialogoTurnos
        DialogoTurnos(self.n, self).exec()

    def _mapa(self):
        if not self.n.soy_lider():
            QMessageBox.information(self, "Casos", "Solo los líderes autorizados.")
            return
        from .mapa_calor import DialogoMapaCalor
        DialogoMapaCalor(self.n, self).exec()

    def _vivo(self):
        if not self.n.soy_lider():
            QMessageBox.information(self, "Casos", "Solo los líderes autorizados.")
            return
        from .casos import PantallaVivo
        self._pantalla = PantallaVivo(self.n, None)
        self._pantalla.show()

    def _autorizados(self):
        from .autorizados import DialogoAutorizados
        DialogoAutorizados(self.n, self).exec()

    def _aprobaciones(self):
        from .aprobaciones import DialogoAprobaciones
        DialogoAprobaciones(self.n, self).exec()
        self.refrescar()

    def _indicadores(self):
        from datetime import date
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog
        from .. import indicadores as IN
        docs = Path.home() / "Documents"
        ruta, _ = QFileDialog.getSaveFileName(self, "Indicadores del equipo", str((docs if docs.is_dir() else Path.home())
                                              / f"Enaap_indicadores_{date.today():%Y%m%d}.pdf"), "PDF (*.pdf)")
        if not ruta:
            return
        final = IN.exportar(IN.datos(self.n), self.n.cfg.nombre_visible, ruta)
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(final))

    def _tendencias(self):
        from .tendencias import DialogoTendencias
        DialogoTendencias(self.n, self).exec()

    def reparto_sugerido(self):
        sug = getattr(self, "_reparto", None) or T.reparto_rojo(self._filas)
        if not sug:
            QMessageBox.information(self, "Reparto", "Nadie está en rojo ahora mismo.")
            return
        d = DialogoBalanceo(sug, self, "Reparto sugerido",
                            "<b>Para aliviar a quien está en rojo</b> te propongo pasar estas tareas a quien tiene "
                            "menos carga. Desmarca las que no quieras mover.")
        if d.exec():
            for s in d.elegidas():
                self.n.reasignar(s.rec, s.a.usuario, s.a.nombre)
            self.l_est.setText(f"Reasignando {len(d.elegidas())} tarea(s)…")

    def _balancear(self):
        sug = T.sugerir_balanceo(self._filas)
        if not sug:
            QMessageBox.information(self, "Balanceo", "La carga está pareja: no hay nada que mover por ahora.")
            return
        d = DialogoBalanceo(sug, self)
        if d.exec():
            for s in d.elegidas():
                self.n.reasignar(s.rec, s.a.usuario, s.a.nombre)
            self.l_est.setText(f"Reasignando {len(d.elegidas())} tarea(s)…")


class DialogoBalanceo(QDialog):
    def __init__(self, sug: list, parent=None, titulo: str = "Sugerir balanceo", intro: str = ""):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setStyleSheet(QSS)
        self.resize(560, 120 + 44 * len(sug))
        v = QVBoxLayout(self)
        from .estilo import encabezado
        v.addWidget(QLabel(encabezado(titulo, intro or "Te propongo pasar estas tareas de quien tiene más carga a quien "
                                      "tiene menos. Desmarca las que no quieras mover."), wordWrap=True))
        self.cajas = []
        for s in sug:
            txt = (f"«{s.rec.titulo}» — de {s.de.nombre} a {s.a.nombre}"
                   + ("  (vencida)" if s.rec.vencido else ""))
            k = QCheckBox(txt)
            k.setChecked(True)
            self.cajas.append((k, s))
            v.addWidget(k)
        fila = QHBoxLayout()
        fila.addStretch(1)
        b_no = QPushButton("Cancelar")
        b_no.setProperty("secundario", True)
        b_si = QPushButton("Reasignar")
        b_no.clicked.connect(self.reject)
        b_si.clicked.connect(self.accept)
        fila.addWidget(b_no)
        fila.addWidget(b_si)
        v.addLayout(fila)

    def elegidas(self):
        return [s for k, s in self.cajas if k.isChecked()]
