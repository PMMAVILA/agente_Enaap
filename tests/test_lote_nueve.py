import os
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import expedientes as EX  # noqa: E402
from enaap import indicadores as IN  # noqa: E402
from enaap import jornada as JO  # noqa: E402
from enaap import matriz as MZ  # noqa: E402
from enaap import objetivos as OB  # noqa: E402
from enaap import plantillas_respuesta as PR  # noqa: E402
from enaap import resumen_correo as RCO  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.models import Correo, Recordatorio  # noqa: E402
from enaap.storage import AlmacenLocal, CarpetaCompartida  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])


def _nucleo(tmp_path, monkeypatch, red="", perfil="agente", usuario="u"):
    import enaap.config as cfgmod
    import enaap.core as core
    from enaap.core import Nucleo
    from enaap.racha import Historial
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    monkeypatch.setattr(core, "dir_datos", lambda: tmp_path)
    n = Nucleo(Config(usuario=usuario, nombre="Ana Paz", perfil=perfil, carpeta_red=red))
    n.agenda.local = AlmacenLocal(tmp_path / f"l_{usuario}.json")
    n.historial = Historial(tmp_path / "h.json")
    n.cfg.guardar = lambda: None
    return n


# 1 expedientes
def test_expedientes():
    assert EX.detectar("RE: Oficio N° 123-2026-GG sobre Exp. 2481, memorando nro 045-2026, informe 1, HR 3345, "
                       "ver 15/12") == ["Oficio 123-2026-GG", "Exp. 2481", "Memo 45-2026", "HR 3345"]
    assert EX.detectar("Expediente 02481") == ["Exp. 2481"]
    a = Correo("a", "Exp. 2481 - observaciones", "Luis <l@x.pe>", datetime(2026, 11, 20, 9))
    b = Correo("b", "Consulta", "Eva <e@x.pe>", datetime(2026, 11, 25, 9), cuerpo="Sobre el expediente 2481…")
    r = Recordatorio(titulo="Responder Exp 2481")
    g = EX.agrupar([a, b], [r], [], {"z": {"asunto": "EXP. 2481 cargo", "fecha": "2026-11-01T10:00"}})
    assert set(g) == {"Exp. 2481"}
    assert len(g["Exp. 2481"]["correos"]) == 2 and g["Exp. 2481"]["tareas"] == [r] and g["Exp. 2481"]["atendidos"]


# 3 plantilla sugerida
def test_plantilla_sugerida():
    items = PR.DEFECTO
    sol = Correo("s", "Solicitud de información", "x", datetime.now())
    conf = Correo("c", "Pido su conformidad", "x", datetime.now())
    nada = Correo("n", "Hola", "x", datetime.now())
    assert PR.tipo_de(sol) == "solicitud" and PR.sugerir(sol, items)["nombre"] in ("Derivado", "Recibido, lo reviso hoy")
    assert PR.sugerir(conf, items)["nombre"] == "Conformidad"
    assert PR.sugerir(nada, items) is None


# 4 aprobaciones
def test_aprobacion_completa(tmp_path, monkeypatch):
    red = tmp_path / "red"
    red.mkdir()
    agente = _nucleo(tmp_path, monkeypatch, red=str(red))
    agente.agenda.red._ok_hasta = 1e12
    avisos = []
    monkeypatch.setattr(agente, "enviar_aviso", lambda t, p, urgente=False, dias=1: avisos.append(p))
    monkeypatch.setattr(agente, "_en_fondo", lambda fn, *a, pool=None: fn(*a))
    r = agente.crear("Informe final", ["local", "red"])
    agente.pedir_aprobacion(r, "jefa", "Jefa", "revisa el anexo")
    assert r.aprobacion["estado"] == "pendiente" and r.bloqueado_por == "visto bueno de Jefa" and avisos == [["jefa"]]
    agente.agenda.sincronizar()
    carpeta = CarpetaCompartida(str(red))
    en_red = [x for x in carpeta.agenda("u") if x.id == r.id][0]
    assert en_red.aprobacion["estado"] == "pendiente"
    # el supervisor resuelve
    sup = _nucleo(tmp_path, monkeypatch, red=str(red), perfil="supervisor", usuario="jefa")
    monkeypatch.setattr(sup, "enviar_aviso", lambda *a, **k: None)
    monkeypatch.setattr(sup, "_en_fondo", lambda fn, *a, pool=None: fn(*a))
    monkeypatch.setattr(sup, "_refrescar_equipo", lambda: None)
    sup.agenda.red._ok_hasta = 1e12
    sup.agendas_equipo = {"u": carpeta.agenda("u")}
    assert [x.id for x in sup.por_aprobar()] == [r.id]
    sup.resolver_aprobacion(sup.por_aprobar()[0], False, "Falta la firma")
    en_red = [x for x in carpeta.agenda("u") if x.id == r.id][0]
    assert en_red.aprobacion["estado"] == "observada" and not en_red.bloqueado_por
    assert "Falta la firma" in en_red.bitacora[-1]["texto"]
    # el agente se entera al sincronizar
    llegados = []
    agente.aprobacion_resuelta.connect(llegados.append)
    agente._sincronizar()
    assert llegados and llegados[0][0].aprobacion["comentario"] == "Falta la firma"


# 5 matriz
def test_matriz_y_delegar(tmp_path, monkeypatch):
    ahora = datetime.now().replace(second=0, microsecond=0)        # relativo a hoy: «vencido» usa la hora real
    venc = Recordatorio(titulo="A", prioridad="alta", fecha=(ahora - timedelta(hours=2)).isoformat())
    plan = Recordatorio(titulo="B", prioridad="alta", fecha=(ahora + timedelta(days=5)).isoformat())
    urg = Recordatorio(titulo="C", prioridad="media", compromiso=ahora.date().isoformat())
    nada = Recordatorio(titulo="D", prioridad="baja")
    assert [MZ.cuadrante(r, ahora) for r in (venc, plan, urg, nada)] == ["hacer", "planificar", "delegar", "descartar"]
    nada.cuadrante = "hacer"
    assert MZ.cuadrante(nada, ahora) == "hacer"
    n = _nucleo(tmp_path, monkeypatch)
    creados = []
    monkeypatch.setattr(n, "asignar_nuevo", lambda u, nom, t, **kw: creados.append((u, t)) or Recordatorio(titulo=t, id="x1"))
    r = n.crear("Archivar expedientes", ["local"])
    n.delegar_tarea(r, "luis", "Luis", "antes del lunes")
    assert creados == [("luis", "Archivar expedientes")] and r.bloqueado_por == "Luis" and r.delegado["rec_id"] == "x1"
    d = n.crear("Revisar algo viejo", ["local"])
    n.descartar(d)
    assert not d.pendiente and d.bitacora[-1]["texto"] == "Descartada"


# 6 objetivos
def test_objetivos(tmp_path):
    o = OB.Objetivos(tmp_path / "o.json")
    objs = o.poner(["Cerrar informe", "", "Capacitar al equipo"], "2026-11-23")
    assert [x["texto"] for x in objs] == ["Cerrar informe", "Capacitar al equipo"]
    r1 = Recordatorio(titulo="a", objetivo=objs[0]["id"], estado="hecho")
    r2 = Recordatorio(titulo="b", objetivo=objs[0]["id"])
    assert OB.avance(objs[0], [r1, r2]) == (1, 2, 50)
    assert OB.avance(objs[1], [r1, r2]) == (0, 1, 0.0)
    o.marcar(objs[1]["id"], True, "2026-11-23")
    assert OB.avance(OB.Objetivos(tmp_path / "o.json").de("2026-11-23")[1], []) == (1, 1, 100.0)
    assert o.poner(["Cerrar informe"], "2026-11-23")[0]["id"] == objs[0]["id"]      # conserva el id


# 7 jornada
def test_jornada(tmp_path):
    j = JO.Jornada(tmp_path / "j.json")
    # el dia 1 y el 2 del mes pasado (relativo a hoy: el historial guarda 400 dias)
    d1 = (date.today().replace(day=1) - timedelta(days=1)).replace(day=1)
    d2 = d1 + timedelta(days=1)
    for h, m in ((8, 41), (12, 0), (18, 5)):
        j.actividad(datetime(d1.year, d1.month, d1.day, h, m))
    j.actividad(datetime(d2.year, d2.month, d2.day, 9, 0), forzar_guardado=True)
    filas = JO.Jornada(tmp_path / "j.json").mes(d1.year, d1.month, almuerzo_min=60)
    fila1 = next(f for f in filas if f.get("fecha") in (d1.isoformat(), d1) or f.get("dia") in (d1.day, d1))
    fila2 = next(f for f in filas if f.get("fecha") in (d2.isoformat(), d2) or f.get("dia") in (d2.day, d2))
    assert fila1["entrada"] == "08:41" and fila1["salida"] == "18:05" and fila1["minutos"] == 504
    assert fila2["minutos"] == 0
    JO.exportar(filas, str(tmp_path / "j.xlsx"), "Jornada")
    assert (tmp_path / "j.xlsx").exists() and JO.horas(504) == "8 h 24"


# 8 resumen por correo
def test_resumen_por_correo(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    n.crear("Enviar informe", ["local"], prioridad="critica", fecha=(datetime.now() - timedelta(hours=1)).isoformat())
    n.crear("Tarea de la próxima semana", ["local"], fecha=(datetime.now() + timedelta(days=8)).isoformat())
    asunto, cuerpo, plano = RCO.armar(n)
    assert "1 pendientes" in asunto and "Enviar informe" in cuerpo and "próxima semana" not in cuerpo
    assert "• " in plano and "<" not in plano
    cfg = Config(resumen_correo_activo=True, jornada_inicio="08:30")
    assert RCO.toca(cfg, datetime(2026, 11, 26, 9, 0)) and not RCO.toca(cfg, datetime(2026, 11, 26, 7, 0))
    assert not RCO.toca(cfg, datetime(2026, 11, 28, 9, 0))                 # sabado
    cfg.resumen_correo_ultimo = "2026-11-26"
    assert not RCO.toca(cfg, datetime(2026, 11, 26, 9, 30))


# 12 indicadores
def test_indicadores(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch, perfil="supervisor")
    lunes = (date.today() - timedelta(days=date.today().weekday())).isoformat()
    n.equipo = [{"usuario": "luis", "nombre": "Luis", "avance": {"pulso": "ayuda",
                                                               "semanas": [{"semana": lunes, "completados": 7}]}}]
    viejo = (datetime.now() - timedelta(days=2)).isoformat()
    n.agendas_equipo = {"luis": [Recordatorio(titulo=f"T{k}", asignado_a="luis", fecha=viejo) for k in range(3)]}
    d = IN.datos(n)
    assert d["total"]["vencidos"] == 3 and d["total"]["completadas"] == 7 and d["total"]["ayuda"] == ["Luis"]
    h = IN.html_pagina(d, "Ana")
    assert "Indicadores del equipo" in h and "Luis" in h and "🙋" in h
