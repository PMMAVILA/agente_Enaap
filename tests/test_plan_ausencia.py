import os
import time
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import ausencia as AU  # noqa: E402
from enaap import plan as PL  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.models import Correo, Recordatorio  # noqa: E402
from enaap.storage import AlmacenLocal  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
AHORA = datetime(2026, 11, 24, 8, 30)       # martes


def _r(t, prio="media", vencido=False, hora=None):
    r = Recordatorio(t, prioridad=prio)
    if vencido:
        r.fecha = (AHORA - timedelta(days=1)).isoformat()
    if hora:
        r.fecha = AHORA.replace(hour=hora[0], minute=hora[1]).isoformat()
    return r


def test_plan_respeta_reuniones_almuerzo_y_prioridades():
    cfg = Config(usuario="u", nombre="Ana", perfil="supervisor")
    recs = [_r("Baja", "baja"), _r("Vencida", vencido=True), _r("Crítica A", "critica"), _r("Crítica B", "critica"),
            _r("Alta", "alta")]
    reuniones = [{"id": "m", "titulo": "Comité", "inicio": AHORA.replace(hour=10), "fin": AHORA.replace(hour=11)}]
    correos = [Correo("c1", "Urgente", "x", AHORA, prioridad="critica"), Correo("c2", "Info", "x", AHORA, prioridad="baja")]
    p = PL.armar(recs, reuniones, correos, cfg, AHORA)
    tipos = [b.tipo for b in p.bloques]
    assert "reunion" in tipos and "almuerzo" in tipos
    foco = next(b for b in p.bloques if b.tipo == "foco")
    assert foco.inicio == AHORA and set(foco.ids) >= {recs[1].id}                # concentracion primero, con la vencida
    for a, b in zip(p.bloques, p.bloques[1:]):                                    # sin solapes
        assert a.fin <= b.inicio
    reunion = next(b for b in p.bloques if b.tipo == "reunion")
    assert not any(b.inicio < reunion.fin and b.fin > reunion.inicio for b in p.bloques if b is not reunion)
    orden = [b.titulo for b in p.bloques if b.tipo == "tarea"]
    assert orden.index("Alta") < orden.index("Baja")
    assert any(b.tipo == "correos" and "importantes" in b.titulo for b in p.bloques)


def test_plan_lo_que_no_cabe_queda_para_manana():
    cfg = Config(usuario="u", nombre="Ana", perfil="agente", jornada_fin="09:30")
    recs = [_r(f"T{i}", "alta") for i in range(6)]
    p = PL.armar(recs, [], [], cfg, AHORA)
    assert len([b for b in p.bloques if b.tipo == "tarea"]) == 2 and len(p.para_manana) == 4


def test_repartir_equilibra_y_respeta_destino():
    recs = [_r("a", "critica"), _r("b"), _r("c"), _r("d", "alta")]
    personas = [{"usuario": "luis", "nombre": "Luis"}, {"usuario": "eva", "nombre": "Eva"}]
    plan = AU.repartir(recs, personas, {"luis": 5, "eva": 0})
    a_eva = [r.titulo for r, p in plan if p["usuario"] == "eva"]
    assert "a" in a_eva                                    # lo pesado va al menos cargado
    assert {p["usuario"] for _, p in AU.repartir(recs, personas, a="luis")} == {"luis"}
    reunion = Recordatorio("Comité", inicio=datetime.now().isoformat(), fin=datetime.now().isoformat())
    lejos = _r("Lejos")
    lejos.fecha = (datetime.now() + timedelta(days=40)).isoformat()
    rep = _r("Rep")
    rep.repetir = "diario"
    assert AU.que_traspasar([reunion, lejos, rep, _r("x")], date.today() + timedelta(days=7)) and \
        [r.titulo for r in AU.que_traspasar([reunion, lejos, rep, _r("x")], date.today() + timedelta(days=7))] == ["x"]


def _nucleo(tmp_path, usuario):
    from enaap.core import Nucleo
    from enaap.racha import Historial
    d = tmp_path / usuario
    d.mkdir(exist_ok=True)
    n = Nucleo(Config(usuario=usuario, nombre=usuario.capitalize(), perfil="agente", carpeta_red=str(tmp_path / "red")))
    n.agenda.local = AlmacenLocal(d / "l.json")
    n.historial = Historial(d / "h.json")
    n.cfg.guardar = lambda: None
    return n


def _esperar(n, cond, s=8):
    fin = time.time() + s
    while time.time() < fin and not cond():
        n.pool_red.submit(lambda: None).result(timeout=10)
        _app.processEvents()
        time.sleep(0.05)
    return cond()


def test_traspaso_y_devolucion_entre_compañeros(tmp_path, monkeypatch):
    import enaap.config as cfgmod
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    ana, luis = _nucleo(tmp_path, "ana"), _nucleo(tmp_path, "luis")
    luis.agenda.red.registrar(luis.cfg, luis._resumen_publico())
    for t in ("Informe", "Archivo", "Llamadas"):
        ana.crear(t, ["local", "red"])
    ana.pool_red.submit(lambda: None).result(timeout=10)
    hoy = date.today()
    ana.programar_ausencia(hoy, hoy + timedelta(days=5), "Vacaciones")
    assert _esperar(ana, lambda: ana.cfg.ausencia_estado == "activa")
    assert not [r for r in ana.recordatorios() if r.pendiente]                     # ya no son mios
    suyas = [r for r in luis.agenda.red.agenda("luis") if r.pendiente]
    assert sorted(r.titulo for r in suyas) == ["Archivo", "Informe", "Llamadas"]
    assert "ausente del" in ana._resumen_publico()["ausencia"]
    # Luis resuelve una en la red; Ana vuelve
    hecha = next(r for r in suyas if r.titulo == "Informe")
    hecha.marcar_hecho(True, "luis")
    luis.agenda.red.upsert(hecha)
    ana.cfg.ausencia_hasta = (hoy - timedelta(days=1)).isoformat()
    ana._revisar_ausencia(hoy)
    assert _esperar(ana, lambda: sorted(r.titulo for r in ana.recordatorios() if r.pendiente) == ["Archivo", "Llamadas"])
    assert ana.cfg.ausencia_estado == ""
