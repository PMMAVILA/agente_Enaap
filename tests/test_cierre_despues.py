import os
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap.config import Config  # noqa: E402
from enaap.models import Correo  # noqa: E402
from enaap.storage import AlmacenLocal  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])


def _nucleo(tmp_path, monkeypatch):
    import enaap.config as cfgmod
    import enaap.core as core
    from enaap.core import Nucleo
    from enaap.racha import Historial
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    monkeypatch.setattr(core, "dir_datos", lambda: tmp_path)
    n = Nucleo(Config(usuario="u", nombre="Ana", perfil="supervisor", carpeta_red=""))
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    n.historial = Historial(tmp_path / "h.json")
    n.cfg.guardar = lambda: None
    return n


def test_correo_para_despues_se_esconde_y_vuelve(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    n.cfg.asuntos = {"urgente": 5}
    c = Correo("c1", "URGENTE: pago", "Luis <l@x.pe>", datetime.now() - timedelta(hours=3))
    n._publicar_correos([c], primera=True)
    assert [x.id for x in n.correos_pendientes()] == ["c1"]
    n.para_despues(c, datetime.now() + timedelta(hours=1))
    assert n.correos_pendientes() == []                               # escondido
    volvieron = []
    n.correo_volvio.connect(volvieron.append)
    assert not n._revisar_pospuestos(datetime.now())                  # aun no es la hora
    assert n._revisar_pospuestos(datetime.now() + timedelta(hours=2))
    assert [x.id for x in volvieron[0]] == ["c1"]
    assert [x.id for x in n.correos_pendientes()] == ["c1"]           # volvio
    assert not n.pospuestos.datos


def test_pospuesto_atendido_no_avisa(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    c = Correo("c2", "Consulta", "x", datetime.now())
    n.correos = [c]
    n.para_despues(c, datetime.now() + timedelta(minutes=5))
    n.atender_correo(c, True)
    volvieron = []
    n.correo_volvio.connect(volvieron.append)
    assert not n._revisar_pospuestos(datetime.now() + timedelta(hours=1)) and not volvieron


def test_cierre_del_dia_y_pasar_a_manana(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    n.cfg.jornada_inicio = "08:45"
    ayer = (datetime.now() - timedelta(days=1)).isoformat()
    a = n.crear("Vencida", ["local"], fecha=ayer, prioridad="critica")
    n.crear("Sin fecha", ["local"])
    n.crear("Se repite", ["local"], fecha=ayer, repetir="diario")
    n.crear("Futura", ["local"], fecha=(datetime.now() + timedelta(days=5)).isoformat())
    hecha = n.crear("Hecha", ["local"])
    n.completar(hecha, True)
    r = n.resumen_cierre()
    assert r["logros"] == 1 and r["vencidos"] == 2 and len(r["pendientes"]) == 3
    assert r["manana"].weekday() < 5 and r["manana"] > date.today()
    assert n.pasar_a_manana() == 2                                    # la que se repite no se mueve
    movidas = {x.titulo: x.dt for x in n.recordatorios() if x.titulo in ("Vencida", "Sin fecha")}
    assert movidas["Vencida"] == datetime.combine(r["manana"], datetime.min.time()).replace(hour=8, minute=45)
    assert movidas["Sin fecha"] == movidas["Vencida"] + timedelta(minutes=15)     # escalonadas, critica primero
    assert not next(x for x in n.recordatorios() if x.id == a.id).vencido
