import os
import time
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import repetir as RP  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.storage import AlmacenLocal  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
MAR = datetime(2026, 11, 24, 9, 0)            # martes


def test_reglas_siguiente():
    assert RP.siguiente("diario", MAR) == MAR + timedelta(days=1)
    viernes = datetime(2026, 11, 27, 8, 30)
    assert RP.siguiente("laborables", viernes) == datetime(2026, 11, 30, 8, 30)            # salta el fin de semana
    assert RP.siguiente("semanal:0,3", MAR) == datetime(2026, 11, 26, 9, 0)               # jueves
    assert RP.siguiente("mensual:31", datetime(2027, 1, 31, 9)) == datetime(2027, 2, 28, 9)  # mes corto
    assert RP.siguiente("fin_de_mes", MAR) == datetime(2026, 11, 30, 9)
    assert RP.siguiente("fin_de_mes", datetime(2026, 11, 30, 9)) == datetime(2026, 12, 31, 9)
    assert RP.siguiente("anual", MAR) == datetime(2027, 11, 24, 9)
    # atrasado varias veces: salta hasta despues de ahora
    assert RP.siguiente("diario", MAR, ahora=MAR + timedelta(days=3, hours=1)) == MAR + timedelta(days=4)
    assert RP.describir("semanal:0,2,4") == "cada lunes, miércoles y viernes"
    assert RP.normalizar("mensual", MAR) == "mensual:24"


def test_al_completar_se_programa_el_siguiente(tmp_path):
    from enaap.core import Nucleo
    from enaap.racha import Historial
    n = Nucleo(Config(usuario="u", nombre="Ana", perfil="agente", carpeta_red=""))
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    n.historial = Historial(tmp_path / "h.json")
    ayer = (datetime.now() - timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    r = n.crear("Enviar reporte", ["local"], fecha=ayer.isoformat(), repetir="diario")
    n.completar(r, True)
    pend = [x for x in n.recordatorios() if x.pendiente]
    assert len(pend) == 1 and pend[0].repetir == "diario" and pend[0].dt > datetime.now()
    assert pend[0].dt.hour == 9
    n.completar(r, False)              # reabrir y volver a cerrar no duplica
    n.completar(r, True)
    assert len([x for x in n.recordatorios() if x.pendiente]) == 1


def _nucleo(tmp_path, monkeypatch, perfil="supervisor"):
    import enaap.config as cfgmod
    from enaap.core import Nucleo
    from enaap.racha import Historial
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    n = Nucleo(Config(usuario="sup", nombre="Sup", perfil=perfil, carpeta_red=str(tmp_path / "red")))
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    n.historial = Historial(tmp_path / "h.json")
    return n


def test_tareas_del_acta_anterior_aparecen_en_la_siguiente(tmp_path, monkeypatch):
    from enaap.acta import Acta, TareaActa
    n = _nucleo(tmp_path, monkeypatch)
    hace7 = datetime.now() - timedelta(days=7)
    a = Acta("Comité de seguimiento SIGA", hace7, "", "Acuerdo",
             [TareaActa("Enviar informe"), TareaActa("Revisar contrato")])
    n.guardar_acta(a)
    n.pool_red.submit(lambda: None).result(timeout=10)      # espera a que terminen de publicarse
    hecha = next(r for r in n.recordatorios() if r.titulo == "Revisar contrato")
    n.completar(hecha, True)
    previa, tareas = n.pendientes_acta_anterior("Comité seguimiento SIGA", datetime.now())   # mismo tema
    assert previa["id"] == a.id
    assert {t["titulo"]: t["estado"] for t in tareas} == {"Enviar informe": "pendiente", "Revisar contrato": "hecha"}
    assert n.pendientes_acta_anterior("Almuerzo", datetime.now()) == (None, [])
    # el aviso previo a la reunion incluye las tareas abiertas aunque no haya correos
    proxima = n.crear("Comité de seguimiento SIGA", ["local"],
                      inicio=(datetime.now() + timedelta(minutes=10)).isoformat(),
                      fin=(datetime.now() + timedelta(minutes=70)).isoformat(),
                      fecha=datetime.now().isoformat())
    preps = []
    n.preparar_reunion.connect(preps.append)
    assert n._preparar_proxima(datetime.now())
    assert preps[0].id == proxima.id and [t["titulo"] for t in preps[0].tareas_abiertas] == ["Enviar informe"]
    assert not n._preparar_proxima(datetime.now())                     # una sola vez


def test_reporte_semanal_excel(tmp_path, monkeypatch):
    from openpyxl import load_workbook
    from enaap import reporte
    n = _nucleo(tmp_path, monkeypatch)
    n.historial.evento("completados", 3)
    n.historial.evento("foco_min", 50)
    n.equipo = [{"usuario": "ana", "nombre": "Ana", "perfil": "agente", "avance": {"correos_pendientes": 4}}]
    n.agendas_equipo = {"ana": []}
    ruta = reporte.generar(n, tmp_path / "rep")
    wb = load_workbook(ruta)
    assert wb.sheetnames == ["Mi semana", "Equipo", "Actas", "Avisos"]
    hoy = date.today()
    fila = 5 + hoy.weekday()
    assert wb["Mi semana"].cell(row=fila, column=2).value == 3
    assert wb["Equipo"]["A5"].value == "Ana"
    assert reporte.nombre_archivo(date(2026, 11, 27)) == "Enaap_reporte_2026-S48.xlsx"


def test_reporte_de_agente_sin_hojas_de_equipo(tmp_path, monkeypatch):
    from openpyxl import load_workbook
    from enaap import reporte
    n = _nucleo(tmp_path, monkeypatch, perfil="agente")
    ruta = reporte.generar(n, tmp_path / "rep.xlsx")
    assert load_workbook(ruta).sheetnames == ["Mi semana", "Actas"]
    time.sleep(0)


def test_marcar_hecho_enseguida_no_se_pierde_con_la_red(tmp_path, monkeypatch):
    """Antes: la sincronizacion que dispara el logro podia pisar el «hecho» con la copia de red."""
    import json
    n = _nucleo(tmp_path, monkeypatch)
    n.crear("X", ["local", "red"])
    n.pool_red.submit(lambda: None).result(timeout=10)
    h = n.recordatorios()[0]
    n.completar(h, True)
    n.pool_red.submit(lambda: None).result(timeout=10)
    n.pool_red.submit(lambda: None).result(timeout=10)
    assert [d["estado"] for d in json.loads((tmp_path / "l.json").read_text(encoding="utf-8"))] == ["hecho"]
