import os
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import alerta_bandeja as AB  # noqa: E402
from enaap import hilos  # noqa: E402
from enaap import priority as P  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.models import Correo, Recordatorio  # noqa: E402
from enaap.storage import AlmacenLocal, CarpetaCompartida, _fusionar  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
YO = {"paola@empresa.pe"}
NOMBRE = [{"paola", "avila"}]


def _c(id_, asunto, de="Juan <juan@empresa.pe>", horas=3, **kw):
    return Correo(id_, asunto, de, datetime.now() - timedelta(hours=horas), **kw)


# ------------------------------------------------------------------ 1 remitentes clave
def test_remitente_clave_sube_y_siempre_es_pendiente():
    claves = ["gerente@empresa.pe", "@directorio.pe", "rosa quispe"]
    assert P.es_clave("Gerente <GERENTE@empresa.pe>", claves)
    assert P.es_clave("x@directorio.pe", claves)
    assert P.es_clave("Rosa Quispe <rq@otra.pe>", claves)
    assert not P.es_clave("Juan <juan@empresa.pe>", claves)
    c = P.clasificar(_c("1", "Hola", de="Gerente <gerente@empresa.pe>", para="luis@x.pe", cc="paola@empresa.pe"),
                     YO, NOMBRE, [], [], [], [], claves)
    assert c.rol == "copia" and c.clave
    assert P.es_pendiente(c, [], set()) and not P.es_opcional(c, [], set())
    normal = _c("2", "Hola", para="luis@x.pe", cc="paola@empresa.pe")
    P.clasificar(normal, YO, NOMBRE, [], [], [], [], claves)
    assert not P.es_pendiente(normal, [], set())


# ------------------------------------------------------------------ 2 conversaciones
def test_agrupar_por_conversacion():
    a = _c("<a@x>", "Presupuesto", horas=5)
    b = _c("<b@x>", "RE: Presupuesto", horas=3, refs="<a@x>")
    c = _c("<c@x>", "RE: RE: Presupuesto", horas=1, refs="<a@x> <b@x>")
    o1, o2 = _c("o1", "Viaje", hilo="H1", horas=2), _c("o2", "RE: Viaje", hilo="H1", horas=4)
    d = _c("<d@x>", "Reporte semanal", horas=6)
    e = _c("<e@x>", "Reporte semanal", horas=7)                      # mismo asunto sin respuesta: no se une
    grupos = hilos.agrupar([a, b, c, o1, o2, d, e])
    assert [[x.id for x in g] for g in grupos] == [["<c@x>", "<b@x>", "<a@x>"], ["o1", "o2"], ["<d@x>"], ["<e@x>"]]


# ------------------------------------------------------------------ 4 bitacora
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


def test_comentar_tarea_propia_persiste(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    r = n.crear("Informe", ["local"])
    assert n.comentar(r, "  ") is None
    n.comentar(r, "Pedí la firma")
    n.comentar(r, "Firmado")
    guardado = next(x for x in n.recordatorios() if x.id == r.id)
    assert [c["texto"] for c in guardado.bitacora] == ["Pedí la firma", "Firmado"]
    assert guardado.bitacora[0]["por_nombre"] == "Ana Paz"


def test_bitacora_no_se_pierde_al_fusionar():
    base = Recordatorio(titulo="T", asignado_a="u")
    otra = Recordatorio.from_dict(base.to_dict())
    base.bitacora = [{"fecha": "2026-11-25T09:00:00", "por": "u", "texto": "mio"}]
    base.tocar("x")
    otra.bitacora = [{"fecha": "2026-11-25T08:00:00", "por": "jefe", "texto": "del jefe"}]
    otra.actualizado = "2000-01-01T00:00:00"                          # version vieja
    res = _fusionar([base], [otra])[0]
    assert [c["texto"] for c in res.bitacora] == ["del jefe", "mio"]


def test_comentar_en_agenda_de_otro(tmp_path):
    red = CarpetaCompartida(str(tmp_path))
    r = Recordatorio(titulo="Cuadre", asignado_a="luis", destinos=["red"])
    red.upsert(r)
    assert red.comentar("luis", r.id, {"fecha": "2026-11-25T10:00:00", "por": "u", "por_nombre": "Ana",
                                       "texto": "¿Cómo vas?"})
    assert red.agenda("luis")[0].bitacora[0]["texto"] == "¿Cómo vas?"
    assert not red.comentar("luis", "no-existe", {"texto": "x"})


# ------------------------------------------------------------------ 9 alerta en la bandeja
def test_alerta_bandeja():
    assert AB.estado([], [])[0] == ""
    venc = Recordatorio(titulo="X", fecha=(datetime.now() - timedelta(hours=2)).isoformat())
    nivel, tip = AB.estado([venc], [])
    assert nivel == "rojo" and "1 vencido" in tip
    c = _c("1", "Urgente")
    c.prioridad = "critica"
    assert AB.estado([], [c])[0] == "ambar"
    equipo = [{"usuario": "luis", "nombre": "Luis Rojas"}]
    agendas = {"luis": [Recordatorio(titulo="Y", asignado_a="luis",
                                     fecha=(datetime.now() - timedelta(days=1)).isoformat())]}
    nivel, tip = AB.estado([], [], equipo, agendas)
    assert nivel == "rojo" and "Luis (1 venc.)" in tip


def test_tabla_correos_agrupada_y_desplegable(tmp_path):
    from enaap.exportar import exportar_correos
    from enaap.ui.modelo_correos import ModeloCorreos
    a = _c("<a@x>", "Presupuesto", de="Ana <a@x.pe>", horas=5, leido=True)
    b = _c("<b@x>", "RE: Presupuesto", de="Luis <l@x.pe>", horas=3, refs="<a@x>")
    b.prioridad = "critica"
    d = _c("<d@x>", "Otro tema", horas=1)
    m = ModeloCorreos()
    m.poner([d, b, a], {"<a@x>"}, agrupar=True)
    assert m.rowCount() == 2 and m.conversaciones == 2
    fila = m.fila_de("<a@x>")
    assert m.fila(fila).es_conversacion and [c.id for c in m.grupo(fila)] == ["<b@x>", "<a@x>"]
    assert m.data(m.index(fila, 1)) == "▸ (2)  Presupuesto"
    assert m.data(m.index(fila, 0)) == "Crítica" and m.data(m.index(fila, 2)) == "Luis, Ana"
    assert m.data(m.index(fila, 5)) == "1 sin leer"
    assert m.alternar(fila) and m.rowCount() == 4 and m.data(m.index(fila, 1)).startswith("▾")
    assert m.fila(fila + 1).hijo and m.grupo(fila + 1) == [b]
    m.poner([d, b, a], set(), agrupar=True)                 # sigue abierta tras refrescar
    assert m.rowCount() == 4
    m.abrir_todas(False)
    assert m.rowCount() == 2
    m.poner([d, b, a], set(), agrupar=False)
    assert m.rowCount() == 3
    ruta = exportar_correos([b, a, d], tmp_path / "c.xlsx", set(), conversacion={"<b@x>": "1 (2 correos)",
                                                                                 "<a@x>": "1 (2 correos)", "<d@x>": "2"})
    from openpyxl import load_workbook
    ws = load_workbook(ruta).active
    assert ws.cell(row=3, column=11).value == "Conversación" and ws.cell(row=4, column=11).value == "1 (2 correos)"
