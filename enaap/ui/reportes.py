"""Reportes del equipo (supervisor y ejecutivo): seccion «Equipo» dentro de Avance."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import tendencias as TD

METRICAS_EQ = {"completados": "Completadas", "correos": "Correos", "vencidos": "Vencidos",
               "cumplimiento": "Cumplimiento"}
DESC_EQ = {"completados": "tareas completadas por el equipo", "correos": "correos atendidos por el equipo",
           "vencidos": "pendientes vencidos al cierre de cada semana", "cumplimiento": "% de días con la meta cumplida"}


def _tarjeta() -> QFrame:
    f = QFrame(objectName="tarjeta")
    f.setStyleSheet("QFrame#tarjeta { background: #FFFFFF; border: 1px solid #E3ECE6; border-radius: 20px; }")
    return f


def series_equipo(nucleo) -> list:
    yo = {"usuario": nucleo.cfg.usuario, "nombre": nucleo.cfg.nombre_visible or nucleo.cfg.usuario,
          "semanas": nucleo.historial.semanas(8)}
    otros = [u for u in nucleo.equipo if u.get("usuario") != nucleo.cfg.usuario]
    return TD.series(otros, yo)


def agregado(ss: list, metrica: str, persona: str = "") -> tuple[list, list[str]]:
    """Valores por semana del equipo (suma; en cumplimiento, promedio) o de una persona."""
    semanas = TD.semanas_comunes(ss)
    elegidas = [s for s in ss if not persona or s.usuario == persona]
    vals = []
    for k in semanas:
        xs = [v for s in elegidas for v in [TD.alinear(s, [k], metrica)[0]] if v is not None]
        if metrica == "cumplimiento":
            vals.append(round(sum(xs) / len(xs)) if xs else 0)
        else:
            vals.append(sum(xs))
    return vals, [TD.etiqueta_semana(k) for k in semanas]


def casos_por_tipo(recs: list, desde: datetime) -> list[tuple[str, float | None, str]]:
    from .. import casos as CA
    r = CA.resumen({"equipo": recs}, desde=desde)
    filas = []
    for tipo, t in sorted(r["por_tipo"].items()):
        cerr = t.get("cerrados", 0)
        pct = round(100 * t.get("a_tiempo", 0) / cerr) if cerr else None
        filas.append((tipo, pct, f"({t.get('a_tiempo', 0)}/{cerr})" if cerr else "sin cerrar"))
    return filas


class PanelReportesEquipo(QWidget):
    def __init__(self, nucleo, tabla_equipo: QWidget | None = None):
        super().__init__()
        from .graficos import BarrasH, GraficoBarras, GraficoLinea
        from .modernos import Mosaico, Segmentos
        self.n = nucleo
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        cab = QHBoxLayout()
        cab.setSpacing(8)
        self.seg = Segmentos([(k, t, "") for k, t in METRICAS_EQ.items()])
        self.seg.elegido.connect(lambda _k: self.refrescar())
        self.c_persona = QComboBox()
        self.c_persona.setMinimumWidth(220)
        self.c_persona.currentIndexChanged.connect(lambda _i: self.refrescar(False))
        b_xls = QPushButton("Exportar a Excel")
        b_xls.setProperty("secundario", True)
        b_xls.clicked.connect(self._exportar)
        cab.addWidget(self.seg)
        cab.addStretch(1)
        cab.addWidget(QLabel("Ver:", objectName="sub"))
        cab.addWidget(self.c_persona)
        cab.addWidget(b_xls)
        v.addLayout(cab)

        fila = QHBoxLayout()
        fila.setSpacing(14)
        self.m_total = Mosaico("avance", "#E3F1E8", "#188A5C", "Total del equipo", oscuro=True)
        self.m_mejor = Mosaico("llama", "#FDF1E4", "#C6821E", "Mejor semana")
        self.m_ultima = Mosaico("agenda", "#E6EEF7", "#3E7CB1", "Esta semana")
        self.m_persona = Mosaico("equipo", "#E3F1E8", "#188A5C", "Por persona")
        for m in (self.m_total, self.m_mejor, self.m_ultima, self.m_persona):
            fila.addWidget(m)
        v.addLayout(fila)

        fila_g = QHBoxLayout()
        fila_g.setSpacing(14)
        t = _tarjeta()
        tv = QVBoxLayout(t)
        tv.setContentsMargins(20, 16, 20, 12)
        self.l_graf = QLabel()
        tv.addWidget(self.l_graf)
        self.linea = GraficoLinea()
        tv.addWidget(self.linea, 1)
        fila_g.addWidget(t, 3)
        t2 = _tarjeta()
        tv2 = QVBoxLayout(t2)
        tv2.setContentsMargins(20, 16, 20, 12)
        self.l_bar = QLabel("<b style='font-size:15px'>Esta semana por persona</b><br>"
                            "<span style='color:#4A7560'>Pasa el mouse para leer cada barra</span>")
        tv2.addWidget(self.l_bar)
        self.barras = GraficoBarras()
        tv2.addWidget(self.barras, 1)
        fila_g.addWidget(t2, 2)
        v.addLayout(fila_g)

        # casos
        self.card_casos = _tarjeta()
        cv = QVBoxLayout(self.card_casos)
        cv.setContentsMargins(20, 16, 20, 16)
        cv.setSpacing(12)
        cv.addWidget(QLabel("<b style='font-size:15px'>Casos · últimas 8 semanas</b><br><span style='color:#4A7560'>"
                            "Porcentaje cerrado dentro del plazo por tipo (en rojo si baja del 80 %)</span>"))
        fk = QHBoxLayout()
        fk.setSpacing(14)
        self.k_plazo = Mosaico("check", "#E3F1E8", "#188A5C", "Dentro del plazo")
        self.k_ret = Mosaico("equipo", "#E6EEF7", "#3E7CB1", "Retención de cancelaciones")
        self.k_tomar = Mosaico("recordatorio", "#FDF1E4", "#C6821E", "Tiempo hasta tomar")
        self.k_abiertos = Mosaico("tablero", "#FBE7E5", "#C0433C", "Abiertos ahora")
        for k in (self.k_plazo, self.k_ret, self.k_tomar, self.k_abiertos):
            fk.addWidget(k)
        cv.addLayout(fk)
        self.barras_tipo = BarrasH(80)
        cv.addWidget(self.barras_tipo)
        v.addWidget(self.card_casos)
        self.card_casos.setVisible(nucleo.soy_lider())
        if tabla_equipo is not None:
            v.addWidget(tabla_equipo)
        v.addStretch(1)

    # ------------------------------------------------------------------ datos
    def _poner_personas(self, ss):
        actual = self.c_persona.currentData()
        self.c_persona.blockSignals(True)
        self.c_persona.clear()
        self.c_persona.addItem("Todo el equipo", "")
        for s in sorted(ss, key=lambda x: (not x.soy_yo, x.nombre)):
            self.c_persona.addItem(s.nombre + (" (tú)" if s.soy_yo else ""), s.usuario)
        i = self.c_persona.findData(actual)
        self.c_persona.setCurrentIndex(max(0, i))
        self.c_persona.blockSignals(False)

    def refrescar(self, personas: bool = True):
        ss = series_equipo(self.n)
        if personas:
            self._poner_personas(ss)
        met = self.seg.actual
        persona = self.c_persona.currentData() or ""
        vals, et = agregado(ss, met, persona)
        nombre = METRICAS_EQ[met]
        suf = "%" if met == "cumplimiento" else ""
        quien = self.c_persona.currentText() if persona else "el equipo"
        self.l_graf.setText(f"<b style='font-size:15px'>{nombre} · {quien}</b><br><span style='color:#4A7560'>"
                            f"{DESC_EQ[met].capitalize()} · últimas 8 semanas</span>")
        self.linea.poner(vals, et, sufijo=suf, nombre=nombre)
        if vals:
            total = (round(sum(vals) / len(vals)) if met == "cumplimiento" else sum(vals))
            prev = vals[-5:-1] or vals[:-1]
            nota = ""
            if prev:
                prom = sum(prev) / len(prev)
                if prom:
                    cambio = round(100 * (vals[-1] - prom) / prom)
                    nota = f"{'↑' if cambio > 0 else '↓' if cambio < 0 else '→'} {abs(cambio)} % esta semana vs las anteriores"
            self.m_total.l_et.setText(("Promedio" if met == "cumplimiento" else "Total") + f" · {quien}")
            self.m_total.poner(f"{total}{suf}", nota or "Últimas 8 semanas")
            self.m_total.poner_serie(vals)
            k = vals.index(min(vals)) if met == "vencidos" else vals.index(max(vals))
            self.m_mejor.l_et.setText("Semana con menos vencidos" if met == "vencidos" else "Mejor semana")
            self.m_mejor.poner(f"{vals[k]}{suf}", f"Semana del {et[k]}")
            self.m_ultima.poner(f"{vals[-1]}{suf}", f"Semana del {et[-1]}")
            n_personas = max(1, len(ss) if not persona else 1)
            pp = vals[-1] if met == "cumplimiento" else round(vals[-1] / n_personas, 1)
            self.m_persona.poner(f"{pp}{suf}".replace(".0", ""), f"{n_personas} persona{'s' if n_personas != 1 else ''}")
        # barras: esta semana por persona
        semanas = TD.semanas_comunes(ss)
        if semanas:
            ult = semanas[-1]
            filas = sorted(((s.nombre.split(" ")[0], TD.alinear(s, [ult], met)[0] or 0) for s in ss), key=lambda x: -x[1])[:10]
            self.barras.poner([x[1] for x in filas][::-1], [x[0] for x in filas][::-1], suf)
        if self.card_casos.isVisible():
            self._casos()

    def _todos_casos(self) -> list:
        por_id = {r.id: r for r in getattr(self.n, "casos_equipo", [])}
        for r in self.n.casos(incluir_cerrados=True):
            if not r.caso.get("seguimiento"):
                por_id[r.id] = r
        return list(por_id.values())

    def _casos(self):
        from .. import casos as CA
        desde = datetime.now() - timedelta(weeks=8)
        recs = [r for r in self._todos_casos() if (r.caso.get("creado") or "") >= desde.isoformat()[:10]]
        r = CA.resumen({"equipo": recs}, desde=desde)
        m = CA.metricas(recs)
        self.k_plazo.poner("—" if r.get("pct_a_tiempo") is None else f"{r['pct_a_tiempo']}%",
                           f"{r.get('a_tiempo', 0)} de {r.get('cerrados', 0)} cerrados")
        ret = m["retencion"]
        self.k_ret.poner("—" if ret["pct"] is None else f"{ret['pct']}%",
                         f"{ret['retenidos']} retenidos · {ret['ingresados']} ingresados")
        meds = sorted(x["mediana_tomar"] for x in m["lideres"].values() if x.get("mediana_tomar") is not None)
        self.k_tomar.poner("—" if not meds else f"{meds[len(meds) // 2]} min", "Mediana de los líderes")
        self.k_abiertos.poner(str(r.get("abiertos", 0)), f"{r.get('vencidos', 0)} vencidos · {r.get('sin_tomar', 0)} sin tomar")
        self.barras_tipo.poner(casos_por_tipo(recs, desde))

    # ------------------------------------------------------------------ exportar
    def _exportar(self):
        import os
        import sys
        from pathlib import Path

        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        docs = Path.home() / "Documents"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar reportes del equipo",
                                              str((docs if docs.is_dir() else Path.home())
                                                  / f"Enaap_equipo_{datetime.now():%Y%m%d}.xlsx"), "Excel (*.xlsx)")
        if not ruta:
            return
        ss = series_equipo(self.n)
        semanas = TD.semanas_comunes(ss)
        wb = Workbook()
        wb.remove(wb.active)
        for clave, titulo in METRICAS_EQ.items():
            ws = wb.create_sheet(titulo)
            ws.append(["Persona"] + [f"Sem. {TD.etiqueta_semana(k)}" for k in semanas])
            for s in ss:
                ws.append([s.nombre + (" (yo)" if s.soy_yo else "")] + TD.alinear(s, semanas, clave))
            tot, _et = agregado(ss, clave)
            ws.append(["Equipo"] + tot)
        if self.card_casos.isVisible():
            desde = datetime.now() - timedelta(weeks=8)
            recs = [r for r in self._todos_casos() if (r.caso.get("creado") or "") >= desde.isoformat()[:10]]
            wc = wb.create_sheet("Casos por tipo")
            wc.append(["Tipo", "% dentro del plazo", "A tiempo / cerrados"])
            for tipo, pct, det in casos_por_tipo(recs, desde):
                wc.append([tipo, pct, det])
        for hoja in wb.worksheets:
            for c in hoja[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="0D5A3C")
            hoja.freeze_panes = "B2"
            for col in hoja.columns:
                hoja.column_dimensions[col[0].column_letter].width = 16
        try:
            wb.save(ruta)
        except PermissionError:
            QMessageBox.warning(self, "Exportar", "No pude guardar: ¿el archivo está abierto en Excel?")
            return
        if QMessageBox.question(self, "Exportar", f"Reportes exportados a:\n{ruta}\n\n¿Abrirlo ahora?") == QMessageBox.Yes \
                and sys.platform == "win32":
            os.startfile(ruta)              # noqa: S606
