import os
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import compromiso as CP  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.models import Correo  # noqa: E402
from enaap.storage import AlmacenLocal  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
MIE = datetime(2026, 11, 25, 10, 0)


def _nucleo(tmp_path, monkeypatch):
    import enaap.config as cfgmod
    import enaap.core as core
    from enaap.core import Nucleo
    from enaap.racha import Historial
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    monkeypatch.setattr(core, "dir_datos", lambda: tmp_path)
    n = Nucleo(Config(usuario="u", nombre="Ana Paz", perfil="supervisor", carpeta_red=""))
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    n.historial = Historial(tmp_path / "h.json")
    n.cfg.guardar = lambda: None
    return n


def test_textos_y_vencimiento():
    assert CP.texto("2026-11-25", MIE) == "vence hoy"
    assert CP.texto("2026-11-26", MIE) == "vence mañana"
    assert CP.texto("2026-11-27", MIE) == "vence vie 27/11"
    assert CP.texto("2026-12-15", MIE) == "vence el 15/12"
    assert CP.texto("2026-11-23", MIE) == "vencido hace 2 d"
    assert CP.texto("2026-11-25T09:00", MIE) == "vencido hoy 09:00"
    assert not CP.vencido("2026-11-25", MIE)                         # sin hora: vence al terminar el dia
    assert [t for t, _ in CP.opciones(MIE)][:3] == ["Hoy", "Mañana", "El viernes 27/11"]


def test_tarea_con_compromiso_vence_por_compromiso(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    ayer = (date.today() - timedelta(days=1)).isoformat()
    r = n.crear("Informe", ["local"], fecha=(datetime.now() + timedelta(days=3)).isoformat(), compromiso=ayer)
    assert r.vencido                                                  # el aviso es futuro, pero el compromiso vencio
    n.comprometer(r, (date.today() + timedelta(days=2)).isoformat())
    assert not next(x for x in n.recordatorios() if x.id == r.id).vencido
    assert [x[1].titulo for x in n.compromisos_proximos(2)] == ["Informe"]
    assert n.compromisos_proximos(0) == []


def test_correo_comprometido_siempre_es_pendiente_y_sobrevive_relectura(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    c = Correo("c1", "Saludos", "Luis <l@x.pe>", datetime.now(), leido=True)      # no es relevante por si solo
    n._publicar_correos([c], primera=True)
    assert n.correos_pendientes() == []
    n.comprometer_correo(c, date.today().isoformat())
    assert [x.id for x in n.correos_pendientes()] == ["c1"]
    otra = Correo("c1", "Saludos", "Luis <l@x.pe>", datetime.now(), leido=True)   # se vuelve a leer el buzon
    n._publicar_correos([otra], primera=True)
    assert n.correos[0].compromiso == date.today().isoformat() and n.correos_pendientes()
    avisos = []
    n.compromisos_hoy.connect(avisos.append)
    n.cfg.jornada_inicio = "00:00"
    from enaap.feriados import es_habil
    lunes = datetime.now()
    while not es_habil(lunes):                      # hoy, o el ultimo dia habil (fines de semana y feriados)
        lunes -= timedelta(days=1)
    assert n._avisar_compromisos(lunes.replace(hour=23)) and avisos[0][0][1].id == "c1"
    assert not n._avisar_compromisos(lunes.replace(hour=23))                       # una vez al dia


def test_historial_guarda_asunto_y_tareas(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    a = Correo("a", "Conformidad octubre", "Logística <l@x.pe>", datetime.now() - timedelta(hours=2))
    b = Correo("b", "Viáticos", "Carlos <c@x.pe>", datetime.now() - timedelta(hours=1))
    n.correos = [a, b]
    n.atender_correos([a, b], True)
    t = n.crear("Revisar contrato", ["local"])
    n.completar(t, True)
    n.correos = []                                                   # el buzon ya no los trae
    hist = n.historial_atendidos(date.today(), date.today())
    assert sorted(x["titulo"] for x in hist) == ["Conformidad octubre", "Revisar contrato", "Viáticos"]
    assert {x["tipo"] for x in hist} == {"correo", "tarea"}
    n.atender_correos([a], False)
    assert "Conformidad octubre" not in [x["titulo"] for x in n.historial_atendidos(date.today(), date.today())]
    from enaap.ui.historial import exportar, rango
    ruta = exportar(hist, str(tmp_path / "h"), date.today(), date.today(), "Ana")
    from openpyxl import load_workbook
    assert load_workbook(ruta).active["D5"].value in ("Conformidad octubre", "Viáticos", "Revisar contrato")
    assert rango("semana", date(2026, 11, 25)) == (date(2026, 11, 23), date(2026, 11, 25))
    assert rango("semana_pasada", date(2026, 11, 25)) == (date(2026, 11, 16), date(2026, 11, 22))
