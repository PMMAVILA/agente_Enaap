import os
import wave
from datetime import date, datetime, timedelta
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap.config import Config  # noqa: E402
from enaap.models import Correo, Recordatorio  # noqa: E402
from enaap.storage import AlmacenLocal  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])


def _nucleo(tmp_path, monkeypatch, perfil="supervisor", red=False):
    import enaap.config as cfgmod
    from enaap.core import Nucleo
    from enaap.racha import Historial
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    n = Nucleo(Config(usuario="sup", nombre="Paola Ávila", perfil=perfil,
                      carpeta_red=str(tmp_path / "red") if red else ""))
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    n.historial = Historial(tmp_path / "h.json")
    n.cfg.guardar = lambda: None
    return n


def test_sonidos_se_generan_con_volumen(tmp_path):
    from enaap import sonidos
    for nombre in sonidos.SONIDOS:
        ruta = sonidos.archivo(nombre, 30, tmp_path)
        with wave.open(str(ruta)) as w:
            assert w.getnframes() > 1000 and w.getframerate() == sonidos.TASA
    assert not sonidos.tocar(SimpleNamespace(sonidos=False), "pop")       # apagados por defecto


def test_plantillas_de_respuesta():
    from enaap.plantillas_respuesta import completar, nombre_de
    assert nombre_de("JUAN PÉREZ <juan@x.pe>") == "Juan" and nombre_de("maria.rojas@x.pe") == "Maria"
    c = SimpleNamespace(remitente="Luis Quispe <l@x.pe>", asunto="Viáticos")
    t = completar("Hola {nombre}, sobre «{asunto}» te respondo el {manana}. {mi_nombre}", c, "Paola",
                  hoy=date(2026, 11, 27))                                   # viernes -> lunes
    assert t == "Hola Luis, sobre «Viáticos» te respondo el 30/11/2026. Paola"
    assert completar("Hola {nombre},", None) == "Hola,"


def test_responder_plantilla_redacta_y_atiende(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    redactados = []
    monkeypatch.setattr(n, "redactar", lambda *a, **k: redactados.append(a))
    c = Correo("c1", "Conformidad", "Juan <juan@x.pe>", datetime.now())
    assert n.responder_plantilla(c, "Recibido, lo reviso hoy")
    para, asunto, cuerpo = redactados[0][:3]
    assert asunto == "RE: Conformidad" and cuerpo.startswith("Hola Juan,") and "Paola Ávila" in cuerpo
    assert "c1" in n.atendidos.datos


def test_notas_y_convertir_en_tarea(tmp_path, monkeypatch):
    from enaap.notas import es_nota
    assert es_nota("nota: llamar a TI") == "llamar a TI" and es_nota("Nota: ") is None and es_nota("llamar") is None
    n = _nucleo(tmp_path, monkeypatch)
    notas = n.notas()
    x = notas.agregar("Revisar contrato mañana 10am urgente\nCláusula 4 y 7")
    rec = n.nota_a_tarea(x)
    assert rec.titulo == "Revisar contrato" and rec.prioridad == "critica" and "Cláusula 4" in rec.detalle
    assert rec.dt.hour == 10 and not n.notas().items


def test_subtareas_se_guardan_y_se_repiten(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    ayer = (datetime.now() - timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    r = n.crear("Informe", ["local"], fecha=ayer.isoformat(), repetir="diario",
                pasos=[{"texto": "Datos", "hecho": True}, {"texto": "Gráficos", "hecho": False}])
    leido = next(x for x in n.recordatorios() if x.id == r.id)
    assert leido.avance_pasos == (1, 2)
    n.completar(leido, True)
    siguiente = next(x for x in n.recordatorios() if x.pendiente)
    assert [p["hecho"] for p in siguiente.pasos] == [False, False]
    from enaap.ui.detalle import barra_texto
    assert barra_texto(1, 2) == "▰▰▰▱▱▱ 1/2 pasos"


def test_plantilla_de_tareas_reparte_por_carga_y_dias_habiles():
    from enaap.plantillas_tareas import DEFECTO, planificar
    viernes = date(2026, 11, 27)
    personas = [{"usuario": "ana", "nombre": "Ana"}, {"usuario": "luis", "nombre": "Luis"}]
    asig = planificar(DEFECTO[0], viernes, personas, {"ana": 10, "luis": 0}, ("sup", "Paola"))
    assert [a.fecha.date() for a in asig] == [viernes, viernes, date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2)]
    auto = [a for a in asig if DEFECTO[0]["tareas"][asig.index(a)]["responsable"] == "auto"]
    assert auto[0].usuario == "luis"                          # al menos cargado
    assert asig[-1].usuario == "" and asig[-1].nombre == "Paola"
    sin_equipo = planificar(DEFECTO[0], viernes, [], {}, ("sup", "Paola"))
    assert all(a.usuario == "" for a in sin_equipo)


def test_aplicar_plantilla_crea_y_asigna(tmp_path, monkeypatch):
    from enaap.plantillas_tareas import Asignacion
    n = _nucleo(tmp_path, monkeypatch, red=True)
    asig = [Asignacion("Mía", "", "Paola", datetime.now() + timedelta(days=1), "alta"),
            Asignacion("De Ana", "ana", "Ana", datetime.now() + timedelta(days=1), "media")]
    assert n.aplicar_plantilla_tareas(asig, "Cierre") == 2
    n.pool_red.submit(lambda: None).result(timeout=10)
    assert [r.titulo for r in n.recordatorios()] == ["Mía"]
    assert [r.titulo for r in n.agenda.red.agenda("ana")] == ["De Ana"]


def test_reto_semanal_gana_y_desbloquea_premio(tmp_path, monkeypatch):
    from enaap import retos as RT
    from enaap.ui import temas
    n = _nucleo(tmp_path, monkeypatch, red=True)
    lunes = date.today() - timedelta(days=date.today().weekday())
    viernes_tarde = datetime.combine(lunes + timedelta(days=4), datetime.min.time()).replace(hour=17)
    assert RT.progreso("cero_vencidos", n, viernes_tarde)["cumplido"] is True
    assert RT.progreso("cero_vencidos", n, viernes_tarde - timedelta(days=2))["cumplido"] is None   # aun no se decide
    n.historial.dias[lunes.isoformat()] = {"foco_min": 320}
    assert RT.progreso("foco_5h", n)["cumplido"] is True
    assert not [t for t in temas.disponibles(n.cfg) if t.clave == "campeon"]          # premio oculto
    n.agenda.red.publicar_reto(RT.nuevo("foco_5h", "Sup"))
    ganados = []
    n.reto_ganado.connect(ganados.append)
    n._revisar_reto(n.agenda.red)
    assert ganados and ganados[0]["premio_nuevo"] and "campeon" in n.cfg.disfraces_ganados
    assert [t for t in temas.disponibles(n.cfg) if t.clave == "campeon"]
    n._revisar_reto(n.agenda.red)
    assert len(ganados) == 1                                  # una sola vez por semana
    assert n._resumen_publico()["reto"]["cumplido"] is True
