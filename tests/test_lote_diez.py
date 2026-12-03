import os
import zipfile
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import feriados as F  # noqa: E402
from enaap import plazos  # noqa: E402
from enaap import respaldo  # noqa: E402
from enaap import tablero as T  # noqa: E402
from enaap import tendencias as TD  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.lenguaje import interpretar  # noqa: E402
from enaap.models import Correo, Recordatorio  # noqa: E402
from enaap.plan import armar  # noqa: E402
from enaap.storage import AlmacenLocal, CarpetaCompartida  # noqa: E402
from enaap.tiempos import reales  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
JUE = date(2026, 11, 26)


def _nucleo(tmp_path, monkeypatch, red=""):
    import enaap.config as cfgmod
    import enaap.core as core
    from enaap.core import Nucleo
    from enaap.racha import Historial
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    monkeypatch.setattr(core, "dir_datos", lambda: tmp_path)
    n = Nucleo(Config(usuario="u", nombre="Ana Paz", perfil="supervisor", carpeta_red=red))
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    n.historial = Historial(tmp_path / "h.json")
    n.cfg.guardar = lambda: None
    return n


# ------------------------------------------------------------------ 7 feriados
def test_feriados_peru_y_dias_habiles():
    assert F.feriado(date(2026, 7, 28)) == "Fiestas Patrias"
    assert F.feriado(date(2026, 4, 2)) == "Jueves Santo" and F.feriado(date(2026, 4, 3)) == "Viernes Santo"
    assert not F.es_habil(date(2026, 12, 8))
    assert F.sumar_habiles(date(2026, 12, 7), 2) == date(2026, 12, 11)        # salta 8 y 9 de diciembre
    F.poner_extra(["24/12/2026"], [{"fecha": "2026-12-31", "motivo": "cierre"}])
    try:
        assert F.feriado(date(2026, 12, 24)) == "no laborable" and F.feriado(date(2026, 12, 31)) == "cierre"
        assert F.siguiente_habil(date(2026, 12, 23)) == date(2026, 12, 28)
    finally:
        F.poner_extra([], [])


def test_plantilla_salta_feriados():
    from enaap.plantillas_tareas import _dia_habil
    assert _dia_habil(date(2026, 12, 7), 1) == date(2026, 12, 10)


# ------------------------------------------------------------------ 2 plazos en el correo
def test_detectar_plazos():
    assert plazos.detectar("Envíalo para el viernes", JUE)[0] == date(2026, 11, 27)
    assert plazos.detectar("antes del 30, gracias", JUE)[0] == date(2026, 11, 30)
    assert plazos.detectar("a más tardar mañana", JUE) == (date(2026, 11, 27), "a más tardar mañana")
    assert plazos.detectar("en 3 días hábiles", JUE)[0] == date(2026, 12, 1)
    assert plazos.detectar("Reunión del 20/11 fue buena", JUE) is None
    assert plazos.detectar("Saludos cordiales", JUE) is None


def test_plazo_sube_prioridad_y_se_ve(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    hoy = datetime.now()               # recibido AHORA: «hoy mismo» es el dia del correo (a medianoche, ayer)
    c = Correo("p1", "Informe", "Luis <l@x.pe>", hoy, cuerpo="Lo necesito hoy mismo.")
    sin = Correo("p2", "Informe", "Luis <l@x.pe>", hoy, cuerpo="Cuando puedas.")
    n._publicar_correos([c, sin], primera=True)
    assert c.plazo == hoy.date().isoformat() and c.plazo_frase == "hoy mismo"
    assert c.puntaje > sin.puntaje and "pide «hoy mismo»" in c.motivo


# ------------------------------------------------------------------ 4 proyectos
def test_proyectos_y_hashtag(tmp_path, monkeypatch):
    i = interpretar("Enviar balance mañana 10am #Cierre2026")
    assert i.titulo == "Enviar balance" and i.proyecto == "Cierre2026"
    n = _nucleo(tmp_path, monkeypatch)
    a = n.crear("A", ["local"], proyecto="Cierre")
    n.crear("B", ["local"], proyecto="Cierre")
    n.crear("C", ["local"], proyecto="Auditoría")
    n.completar(a)
    assert n.proyectos() == [("Auditoría", 0, 1), ("Cierre", 1, 2)]


# ------------------------------------------------------------------ 5 bloqueadas
def test_bloqueada_no_vence_y_recuerda(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    r = n.crear("Firma", ["local"], fecha=(datetime.now() - timedelta(days=2)).isoformat())
    assert r.vencido
    n.bloquear(r, "Gerencia")
    r = next(x for x in n.recordatorios() if x.id == r.id)
    assert not r.vencido and n.bloqueadas() and "esperando a Gerencia" in r.bitacora[-1]["texto"]
    dichos = []
    n.decir.connect(lambda t, s: dichos.append(t))
    r.bloqueado_desde = (datetime.now() - timedelta(days=10)).isoformat()
    n.agenda.guardar_local(r)
    from enaap.feriados import es_habil
    lunes = (datetime.now() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    while not es_habil(lunes):                                    # el proximo dia habil (relativo a hoy)
        lunes += timedelta(days=1)
    assert n._revisar_bloqueadas(lunes) and "Gerencia" in dichos[0]
    assert not n._revisar_bloqueadas(lunes)                        # ya avisado hoy
    n.desbloquear(next(x for x in n.recordatorios() if x.id == r.id))
    assert not n.bloqueadas()


# ------------------------------------------------------------------ 6 cronometro
def test_cronometro_y_tiempos_reales(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    a, b = n.crear("A", ["local"]), n.crear("B", ["local"])
    n.iniciar_cron(a)
    a.cron_inicio = (datetime.now() - timedelta(minutes=20)).isoformat()
    n.agenda.guardar_local(a)
    n.iniciar_cron(b)                                              # solo uno a la vez: A se detiene
    a = next(x for x in n.agenda.mis_recordatorios() if x.id == a.id)
    assert a.cron_inicio is None and 1190 <= a.tiempo_seg <= 1260
    assert n.cron_activo().id == b.id
    n.completar(b)
    assert n.cron_activo() is None
    hechas = [Recordatorio(titulo=str(k), estado="hecho", prioridad="media", tiempo_seg=m * 60,
                           hecho_en=f"2026-11-2{k}T10:00:00") for k, m in enumerate((50, 60, 70))]
    assert reales(hechas)["media"] == 60 and reales(hechas)["alta"] == 30
    p = armar([Recordatorio(titulo="X", prioridad="media")], [], [], Config(jornada_inicio="08:00", jornada_fin="18:00"),
              datetime.combine(JUE, datetime.min.time()).replace(hour=8), duraciones={"media": 60})
    assert p.tareas_planificadas()[0].minutos == 60


# ------------------------------------------------------------------ 1 delegar
def test_delegar_y_cierre_automatico(tmp_path, monkeypatch):
    red_dir = tmp_path / "red"
    red_dir.mkdir()
    n = _nucleo(tmp_path, monkeypatch, red=str(red_dir))
    n.agenda.red._ok_hasta = 1e12
    monkeypatch.setattr(n, "_en_fondo", lambda fn, *a, pool=None: None)     # sin sincronizaciones en paralelo
    monkeypatch.setattr(n, "sincronizar", lambda: None)
    c = Correo("d1", "Cotización", "Prov <p@x.pe>", datetime.now(), cuerpo="Adjunto la cotización", prioridad="alta")
    n.correos = [c]
    n.asignar_nuevo = lambda u, nom, t, **kw: (CarpetaCompartida(str(red_dir)).upsert(
        r := Recordatorio(titulo=t, asignado_a=u, asignado_a_nombre=nom, destinos=["red"], **kw)), r)[1]
    mio = n.delegar_correo(c, "luis", "Luis Rojas", "Revisa precios", "2026-12-01")
    assert mio.bloqueado_por == "Luis Rojas" and mio.delegado["usuario"] == "luis"
    assert "d1" in n.atendidos
    red = CarpetaCompartida(str(red_dir))
    suyo = red.agenda("luis")[0]
    assert "Revisa precios" in suyo.detalle and suyo.compromiso == "2026-12-01"
    listos = []
    n.delegados_listos.connect(listos.append)
    n._revisar_delegados()
    assert not listos
    suyo.marcar_hecho(True, "luis")
    red.upsert(suyo)
    n._revisar_delegados()
    assert listos and not next(x for x in n.agenda.mis_recordatorios() if x.id == mio.id).pendiente


# ------------------------------------------------------------------ 8 tendencias
def test_semanas_y_tendencia(tmp_path):
    from enaap.racha import Historial
    h = Historial(tmp_path / "h.json")
    hoy = date.today()
    for k in range(20):
        d = hoy - timedelta(days=k)
        h.dias[d.isoformat()] = {"completados": 2 if k < 7 else 1, "correos": 1, "pendientes": 3, "vencidos": 0}
    ss = h.semanas(4)
    assert len(ss) == 4 and ss[-1]["semana"] == (hoy - timedelta(days=hoy.weekday())).isoformat()
    assert "semanas" in h.resumen()
    assert TD.tendencia([5, 5, 5, 9]) == ("↑", "bueno")
    assert TD.tendencia([0, 1, 1, 4], sube_es_bueno=False) == ("↑", "malo")
    assert TD.tendencia([4, 4, 4, 4]) == ("→", "neutro")
    s = TD.series([{"usuario": "l", "nombre": "Luis", "avance": {"semanas": ss}}])
    TD.exportar(s, str(tmp_path / "t.xlsx"))
    assert (tmp_path / "t.xlsx").exists()


# ------------------------------------------------------------------ 9 reparto sugerido
def test_reparto_para_quien_esta_en_rojo():
    viejo = (datetime.now() - timedelta(days=2)).isoformat()
    cargado = [Recordatorio(titulo=f"T{k}", asignado_a="luis", fecha=viejo if k < 4 else None) for k in range(12)]
    cargado.append(Recordatorio(titulo="Bloq", asignado_a="luis", bloqueado_por="X"))
    usuarios = [{"usuario": "luis", "nombre": "Luis"}, {"usuario": "ana", "nombre": "Ana"},
                {"usuario": "eva", "nombre": "Eva"}]
    fs = T.filas(usuarios, {"luis": cargado, "ana": [Recordatorio(titulo="a")], "eva": []})
    sug = T.reparto_rojo(fs)
    assert len(sug) == 2 and all(s.de.usuario == "luis" and s.a.usuario in ("ana", "eva") for s in sug)
    assert all(s.rec.vencido for s in sug) and all(s.rec.titulo != "Bloq" for s in sug)


# ------------------------------------------------------------------ 10 copia de seguridad
def test_respaldo_crear_limpiar_y_restaurar(tmp_path):
    (tmp_path / "recordatorios.json").write_text('[{"titulo": "A"}]', encoding="utf-8")
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    z = respaldo.crear(tmp_path)
    assert set(zipfile.ZipFile(z).namelist()) >= {"recordatorios.json", "config.json", "_respaldo.json"}
    for k in range(5):
        respaldo.crear(tmp_path, f"enaap_2026-01-0{k + 1}", copias=3)
    assert len([x for x in respaldo.listar(tmp_path) if x["nombre"].startswith("enaap_")]) == 3
    (tmp_path / "recordatorios.json").write_text("[]", encoding="utf-8")
    respaldo.programar_restauracion(tmp_path, z)
    assert respaldo.restaurar_pendiente(tmp_path) == 2
    assert "A" in (tmp_path / "recordatorios.json").read_text(encoding="utf-8")
    assert any(x["nombre"].startswith("antes_de_restaurar") for x in respaldo.listar(tmp_path))
    assert respaldo.restaurar_pendiente(tmp_path) is None
