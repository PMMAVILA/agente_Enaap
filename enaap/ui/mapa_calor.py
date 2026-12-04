"""Mapa de calor de la operacion (lideres): dias x horas, con recomendaciones de turno."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QToolTip,
                               QVBoxLayout, QWidget)

from .. import mapa_calor as MC
from .estilo import QSS

CORTOS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


class _Grilla(QWidget):
    def __init__(self):
        super().__init__()
        self.datos = [[0.0] * 24 for _ in range(7)]
        self.lideres = [[0] * 24 for _ in range(7)]
        self.horas = list(range(7, 22))
        self.color = "#188A5C"
        self.unidad = "casos/semana"
        self.setMouseTracking(True)
        self.setMinimumHeight(300)

    def poner(self, datos, lideres, color, unidad):
        self.datos, self.lideres, self.color, self.unidad = datos, lideres, color, unidad
        activas = [h for h in range(24) if any(datos[d][h] for d in range(7)) or any(lideres[d][h] for d in range(7))]
        self.horas = list(range(min(activas + [8]), max(activas + [19]) + 1))
        self.update()

    def _geo(self):
        izq, arriba = 52, 26
        ancho = (self.width() - izq - 8) / max(1, len(self.horas))
        alto = (self.height() - arriba - 8) / 7
        return izq, arriba, ancho, alto

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        izq, arriba, ancho, alto = self._geo()
        maximo = max([max(f) for f in self.datos] + [0.001])
        f = QFont("Archivo")
        f.setPixelSize(11)
        p.setFont(f)
        base = QColor(self.color)
        for j, h in enumerate(self.horas):
            p.setPen(QColor("#5C7A69"))
            p.drawText(QRectF(izq + j * ancho, 4, ancho, 18), Qt.AlignCenter, f"{h}")
        for d in range(7):
            p.setPen(QColor("#16301F"))
            p.drawText(QRectF(0, arriba + d * alto, izq - 8, alto), Qt.AlignVCenter | Qt.AlignRight, CORTOS[d])
            for j, h in enumerate(self.horas):
                v = self.datos[d][h]
                r = QRectF(izq + j * ancho + 2, arriba + d * alto + 2, ancho - 4, alto - 4)
                c = QColor(base)
                c.setAlphaF(0.08 + 0.92 * (v / maximo) if v > 0 else 0.04)
                p.setPen(Qt.NoPen)
                p.setBrush(c if v > 0 else QColor("#EDF3EE"))
                p.drawRoundedRect(r, 6, 6)
                if v > 0 and ancho > 26:
                    p.setPen(QColor("#FFFFFF") if v / maximo > 0.55 else QColor("#16301F"))
                    p.drawText(r, Qt.AlignCenter, f"{v:.1f}".rstrip("0").rstrip(".") if v < 10 else f"{v:.0f}")
                if self.lideres[d][h] == 0 and v > 0:            # sin lider: borde rojo
                    p.setPen(QColor("#C0433C"))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(r, 6, 6)
        p.end()

    def mouseMoveEvent(self, e):
        izq, arriba, ancho, alto = self._geo()
        j = int((e.position().x() - izq) // ancho)
        d = int((e.position().y() - arriba) // alto)
        if 0 <= d < 7 and 0 <= j < len(self.horas):
            h = self.horas[j]
            QToolTip.showText(e.globalPosition().toPoint(),
                              f"{MC.DIAS[d]} {h:02d}:00–{h + 1:02d}:00\n{self.datos[d][h]:.1f} {self.unidad}\n"
                              f"Líderes en horario: {self.lideres[d][h]}", self)


class DialogoMapaCalor(QDialog):
    def __init__(self, nucleo, parent=None):
        super().__init__(parent)
        self.n = nucleo
        self.setWindowTitle("Mapa de calor de la operación")
        self.setStyleSheet(QSS)
        self.resize(1080, 700)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b style='font-size:24px;font-weight:800;color:#16301F'>Mapa de calor de la operación</b><br><span style='color:#4A7560'>"
                           "Cuándo entran los casos frente a cuántos líderes hay en horario. Borde rojo = casos sin "
                           "ningún líder en esa franja.</span>", wordWrap=True))
        fila = QHBoxLayout()
        self.c_met = QComboBox()
        for k, t in (("casos", "Casos registrados"), ("vencidos", "Casos que se vencieron"),
                     ("carga", "Casos por líder")):
            self.c_met.addItem(t, k)
        self.c_sem = QComboBox()
        for s in (4, 8, 12):
            self.c_sem.addItem(f"Últimas {s} semanas", s)
        self.c_sem.setCurrentIndex(1)
        self.c_tipo = QComboBox()
        self.c_tipo.addItem("Todos los tipos", "")
        for t in nucleo.tipos_caso():
            self.c_tipo.addItem(t["nombre"], t["nombre"])
        for c in (self.c_met, self.c_sem, self.c_tipo):
            c.currentIndexChanged.connect(lambda *_: self.refrescar())
            fila.addWidget(c)
        fila.addStretch(1)
        v.addLayout(fila)
        caja = QFrame()
        caja.setStyleSheet("QFrame { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 16px; }")
        cl = QVBoxLayout(caja)
        self.grilla = _Grilla()
        cl.addWidget(self.grilla)
        v.addWidget(caja, 1)
        v.addWidget(QLabel("<b style='font-size:15px'>Recomendaciones</b>"))
        self.recs = QVBoxLayout()
        v.addLayout(self.recs)
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        b = QPushButton("Cerrar")
        b.setProperty("secundario", True)
        b.clicked.connect(self.accept)
        abajo.addWidget(b)
        v.addLayout(abajo)
        self.refrescar()

    def _datos(self):
        recs = list(getattr(self.n, "casos_equipo", [])) + [r for r in self.n.casos(incluir_cerrados=True)
                                                            if not r.caso.get("seguimiento")]
        vistos, unicos = set(), []
        for r in recs:
            if r.id not in vistos:
                vistos.add(r.id)
                unicos.append(r)
        sem, tipo = self.c_sem.currentData(), self.c_tipo.currentData()
        casos, por_tipo = MC.casos_por_franja(unicos, sem, False, tipo)
        usuarios = list(self.n.usuarios_red or getattr(self.n, "directorio", []))
        if self.n.cfg.perfil == "supervisor" and not any(u.get("usuario") == self.n.cfg.usuario for u in usuarios):
            usuarios.append({"usuario": self.n.cfg.usuario, "perfil": "supervisor",
                             "avance": {"jornada": self.n._resumen_publico().get("jornada")}})
        lideres = MC.cobertura(usuarios, self.n.turnos())
        return unicos, casos, por_tipo, lideres

    def refrescar(self):
        unicos, casos, por_tipo, lideres = self._datos()
        met = self.c_met.currentData()
        if met == "vencidos":
            datos, _ = MC.casos_por_franja(unicos, self.c_sem.currentData(), True, self.c_tipo.currentData())
            self.grilla.poner(datos, lideres, "#C0433C", "vencidos/semana")
        elif met == "carga":
            datos = [[casos[d][h] / max(0.5, lideres[d][h]) if casos[d][h] else 0 for h in range(24)] for d in range(7)]
            self.grilla.poner(datos, lideres, "#C6821E", "casos por líder/semana")
        else:
            self.grilla.poner(casos, lideres, "#188A5C", "casos/semana")
        while self.recs.count():
            it = self.recs.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        recomendaciones = MC.recomendaciones(casos, lideres, por_tipo)
        if not recomendaciones:
            self.recs.addWidget(QLabel("Sin franjas críticas: la cobertura de líderes acompaña a los casos. 👍",
                                       objectName="sub"))
        for rc in recomendaciones:
            tarjeta = QFrame()
            tarjeta.setStyleSheet("QFrame { background: #FBF0DA; border-radius: 12px; }")
            h = QHBoxLayout(tarjeta)
            h.setContentsMargins(12, 8, 12, 8)
            h.addWidget(QLabel(f"⚠ {rc['texto']}", wordWrap=True), 1)
            b = QPushButton("Poner líder de turno…")
            b.clicked.connect(lambda _=False, rc=rc: self._turno(rc))
            b.setEnabled(self.n.soy_lider() and bool(self.n.cfg.carpeta_red))
            h.addWidget(b)
            self.recs.addWidget(tarjeta)

    def _turno(self, rc: dict):
        from .casos import elegir_lider
        u = elegir_lider(self.n, self)
        if not u:
            return
        turnos = self.n.turnos() + [{"usuario": u["usuario"], "nombre": u.get("nombre", ""), "dias": [rc["dia"]],
                                     "desde": rc["desde"], "hasta": rc["hasta"]}]
        try:
            self.n.guardar_turnos(turnos)
        except OSError as e:
            QMessageBox.warning(self, "Turno", f"No pude guardar en la carpeta de red: {e}")
            return
        QMessageBox.information(self, "Turno", f"Listo: {u.get('nombre', '')} queda de turno el {MC.DIAS[rc['dia']].lower()} "
                                f"de {rc['desde']} a {rc['hasta']}.")
        self.refrescar()
