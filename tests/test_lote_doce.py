import os
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import agenda_pdf as AP  # noqa: E402
from enaap import duplicados  # noqa: E402
from enaap import pausas as PA  # noqa: E402
from enaap import reconocimientos as RC  # noqa: E402
from enaap import respuesta  # noqa: E402
from enaap import resumen_opcionales as RO  # noqa: E402
from enaap import tiempo_proyecto as TP  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.models import Correo, Recordatorio  # noqa: E402
from enaap.preguntas import detectar, texto_propio  # noqa: E402
from enaap.storage import AlmacenLocal, CarpetaCompartida  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])


def _nucleo(tmp_path, monkeypatch, red="", perfil="agente"):
    import enaap.config as cfgmod
    import enaap.core as core
    from enaap.core import Nucleo
    from enaap.racha import Historial
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    monkeypatch.setattr(core, "dir_datos", lambda: tmp_path)
    n = Nucleo(Config(usuario="u", nombre="Ana Paz", perfil=perfil, carpeta_red=red))
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    n.historial = Historial(tmp_path / "h.json")
    n.cfg.guardar = lambda: None
    return n


# 1 preguntas
def test_preguntas_del_correo(tmp_path, monkeypatch):
    t = ("Hola Ana, ¿cómo estás?\nNecesito que me envíes el cuadro de avance. ¿Podrías incluir la sede Norte? "
         "Gracias.\n\nEl lun, 3 nov, Juan escribió:\n> ¿Tienes el archivo?")
    assert "¿Tienes" not in texto_propio(t)
    assert detectar(t) == ["Necesito que me envíes el cuadro de avance.", "¿Podrías incluir la sede Norte?"]
    n = _nucleo(tmp_path, monkeypatch)
    c = Correo("q1", "Avance", "Juan <j@x.pe>", datetime.now(), cuerpo=t)
    n._publicar_correos([c], primera=True)
    assert len(c.preguntas) == 2 and len(n.preguntas_pendientes(c)) == 2
    n.marcar_pregunta(c, 0, True)
    assert n.preguntas_pendientes(c) == ["¿Podrías incluir la sede Norte?"]


# 12 duplicados
def test_duplicados(tmp_path, monkeypatch):
    assert duplicados.parecido("Enviar informe de gestión a gerencia", "enviar el informe de gestion") > 0.72
    assert duplicados.parecido("Llamar a Juan", "Revisar contrato de proveedor") < 0.3
    n = _nucleo(tmp_path, monkeypatch)
    r = n.crear("Enviar informe de gestión a gerencia", ["local"])
    assert [x.id for x in n.similares("enviar informe gestión gerencia")] == [r.id]
    c = Correo("c9", "Cotización", "P <p@x.pe>", datetime.now())
    assert n.tarea_de_correo(c) is None
    n.recordatorio_desde_correo(c, 30)
    assert n.tarea_de_correo(c) is not None


# 3 tiempos de respuesta
def test_tiempos_de_respuesta():
    ahora = datetime(2026, 11, 26, 12, 0)
    reg = {}
    for k, h in enumerate((2, 4, 6)):
        rec = ahora - timedelta(days=k + 1)
        reg[f"g{k}"] = {"fecha": (rec + timedelta(hours=h)).isoformat(), "recibido": rec.isoformat(),
                        "remitente": "Gerencia <g@empresa.pe>"}
    reg["l1"] = {"fecha": ahora.isoformat(), "recibido": (ahora - timedelta(hours=30)).isoformat(),
                 "remitente": "Logística <l@log.pe>"}
    est = respuesta.estadisticas(reg, ahora=ahora)
    assert est[0]["clave"] == "Gerencia" and est[0]["mediana_h"] == 4 and est[0]["n"] == 3
    assert respuesta.estadisticas(reg, por="area", ahora=ahora)[0]["clave"] == "@empresa.pe"
    assert respuesta.texto_horas(0.5) == "30 min" and respuesta.texto_horas(50) == "2.1 días"


def test_aviso_remitente_clave_espera(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    n.cfg.remitentes_clave = ["g@empresa.pe"]
    ahora = datetime.now()
    for k in range(3):
        n.registro.datos[f"x{k}"] = {"fecha": (ahora - timedelta(days=k + 1)).isoformat(),
                                     "recibido": (ahora - timedelta(days=k + 1, hours=2)).isoformat(),
                                     "remitente": "Gerencia <g@empresa.pe>"}
    c = Correo("g1", "Urgente: firma", "Gerencia <g@empresa.pe>", ahora - timedelta(hours=5), para="ana@x.pe")
    n._publicar_correos([c], primera=True)
    dichos = []
    n.espera_clave.connect(dichos.append)
    assert n._avisar_espera_clave(ahora) and dichos[0][0].id == "g1"
    assert not n._avisar_espera_clave(ahora)


# 2 resumen de opcionales
def test_resumen_opcionales():
    c = Correo("o1", "Comunicado", "RR.HH. <rh@x.pe>", datetime.now(),
               cuerpo="Se pagará el bono de S/ 1,200 el 15/12. El equipo de Ana Paz coordina. Saludos.")
    d = RO.destacados(c, ["Paz"])
    assert any("💰" in x and "📅" in x for x in d) and any("👤" in x for x in d)
    assert "<b" in RO.resaltar("Pago S/ 500 el 15/12", [])
    viejo = Correo("o2", "x", "y", datetime.now() - timedelta(days=9))
    assert RO.de_la_semana([c, viejo]) == [c]


# 4 kanban
def test_kanban(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    r = n.crear("Informe", ["local"])
    assert n.columna_kanban(r) == "por_hacer"
    n.mover_kanban(r, "en_curso")
    assert n.columna_kanban(r) == "en_curso" and r.cron_inicio
    n.mover_kanban(r, "bloqueada", "Logística")
    assert n.columna_kanban(r) == "bloqueada" and not r.cron_inicio and r.bloqueado_por == "Logística"
    n.mover_kanban(r, "por_hacer")
    assert n.columna_kanban(r) == "por_hacer" and not r.bloqueado_por
    n.mover_kanban(r, "hecho")
    assert not r.pendiente and n.columna_kanban(r) == "hecho"
    n.mover_kanban(r, "por_hacer")
    assert r.pendiente


# 6 mi tiempo
def test_mi_tiempo_por_proyecto():
    lunes, dom = TP.semana(date(2026, 11, 26))
    assert lunes == date(2026, 11, 23)
    hechas = [Recordatorio(titulo="A", proyecto="Cierre", tiempo_seg=3600, estado="hecho",
                           hecho_en="2026-11-24T10:00:00"),
              Recordatorio(titulo="B", tiempo_seg=1800, estado="hecho", hecho_en="2026-11-25T10:00:00"),
              Recordatorio(titulo="Vieja", proyecto="Cierre", tiempo_seg=9999, estado="hecho",
                           hecho_en="2026-11-01T10:00:00")]
    reu = [{"inicio": datetime(2026, 11, 24, 9), "fin": datetime(2026, 11, 24, 10, 30)}]
    d = TP.calcular(hechas, reu, lunes, dom)
    assert dict(d["proyectos"]) == {"Cierre": 3600, "Sin proyecto": 1800, "Reuniones": 5400}
    assert d["total_seg"] == 10800


# 7 pausas
def test_pausas():
    c = PA.Contador()
    t0 = datetime(2026, 11, 26, 9, 0)
    assert not c.toca(t0, 0, 90)
    assert not c.toca(t0 + timedelta(minutes=60), 10, 90)
    assert c.toca(t0 + timedelta(minutes=95), 10, 90)
    assert not c.toca(t0 + timedelta(minutes=100), 400, 90)          # 6 min sin tocar: ya fue una pausa


# 8 escalamiento
def test_escalamiento(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch, red=str(tmp_path / "red"), perfil="agente")
    avisos = []
    monkeypatch.setattr(n, "enviar_aviso", lambda texto, para, urgente=False, dias=1: avisos.append((texto, para)))
    n.usuarios_red = [{"usuario": "jefa", "nombre": "Jefa", "perfil": "supervisor"},
                      {"usuario": "luis", "nombre": "Luis", "perfil": "agente"}]
    venc = Recordatorio(titulo="Cuadre", creado_por="u", asignado_a="luis", asignado_a_nombre="Luis",
                        fecha=(datetime.now() - timedelta(days=3)).isoformat())
    n._agendas_delegados = {"luis": [venc]}
    from enaap.feriados import es_habil
    jueves = (datetime.now() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    while not es_habil(jueves):                                   # un dia habil (relativo a hoy)
        jueves += timedelta(days=1)
    assert n._revisar_escalamiento(jueves) == [] and avisos[0][1] == ["luis"]
    assert n._revisar_escalamiento(jueves) == [] and len(avisos) == 1          # mismo dia: nada nuevo
    escalados = []
    n.escalados.connect(escalados.append)
    viernes = jueves + timedelta(days=1)
    while not es_habil(viernes):                                  # el dia habil siguiente
        viernes += timedelta(days=1)
    assert [r.titulo for r in n._revisar_escalamiento(viernes)] == ["Cuadre"]
    assert avisos[-1][1] == ["jefa"] and escalados
    assert n._revisar_escalamiento(viernes) == []


# 9 pulso
def test_pulso(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch, red=str(tmp_path / "red"))
    avisos = []
    monkeypatch.setattr(n, "enviar_aviso", lambda texto, para, urgente=False, dias=1: avisos.append((texto, para, urgente)))
    monkeypatch.setattr(n, "sincronizar", lambda: None)
    n.usuarios_red = [{"usuario": "jefa", "perfil": "supervisor"}]
    n.poner_pulso("a_tope")
    assert n._resumen_publico()["pulso"] == "a_tope" and not avisos
    n.poner_pulso("ayuda")
    assert avisos and avisos[0][1] == ["jefa"] and avisos[0][2]


# 10 reconocimientos
def test_reconocimientos(tmp_path, monkeypatch):
    raiz = tmp_path / "red"
    r = RC.nuevo("u", "Ana", "luis", "Luis", "¡Gran trabajo!", "Cuadre")
    RC.publicar(raiz, r)
    assert RC.leer(raiz)[0]["texto"] == "¡Gran trabajo!"
    assert RC.de_la_semana(RC.leer(raiz)) == {"luis": 1}
    n = _nucleo(tmp_path, monkeypatch, red=str(tmp_path))
    n.cfg.usuario = "luis"
    n.agenda.red = CarpetaCompartida(str(tmp_path))
    n.agenda.red.raiz = raiz
    llegados = []
    n.reconocido.connect(llegados.append)
    n._revisar_reconocimientos()
    assert llegados and llegados[0][0]["de_nombre"] == "Ana"
    n._revisar_reconocimientos()
    assert len(llegados) == 1


# 11 agenda PDF
def test_agenda_pdf(tmp_path):
    lunes = date(2026, 11, 23)
    recs = [Recordatorio(titulo="Informe", fecha="2026-11-24T10:00:00", prioridad="alta"),
            Recordatorio(titulo="Comprometido", compromiso="2026-11-26"),
            Recordatorio(titulo="Sin fecha"),
            Recordatorio(titulo="Comité", fecha="2026-11-25T08:50:00", inicio="2026-11-25T09:00:00",
                         fin="2026-11-25T10:00:00")]
    ev = [{"inicio": datetime(2026, 11, 27, 15), "fin": datetime(2026, 11, 27, 16), "titulo": "Directorio"}]
    d = AP.armar(recs, ev, lunes)
    assert d["dias"][date(2026, 11, 24)][0][2].startswith("Informe")
    assert d["dias"][date(2026, 11, 25)][0][1] == "reunion"
    assert d["dias"][date(2026, 11, 26)][0][1] == "compromiso"
    assert d["dias"][date(2026, 11, 27)][0][2] == "Directorio" and d["sin_fecha"] == ["Sin fecha"]
    assert "Directorio" in AP.html_semana(d, lunes, "Ana")
    import subprocess
    import sys
    codigo = ("import os; os.environ['QT_QPA_PLATFORM']='offscreen'\n"
              "from datetime import date\nfrom PySide6.QtWidgets import QApplication\napp=QApplication([])\n"
              "from enaap import agenda_pdf as AP\nfrom enaap.models import Recordatorio\n"
              "d=AP.armar([Recordatorio(titulo='X', fecha='2026-11-24T10:00:00')], [], date(2026,11,23))\n"
              f"print(AP.exportar(d, date(2026,11,23), 'Ana', {str(tmp_path / 'a.pdf')!r}))")
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60,
                       cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert r.returncode == 0, r.stderr[-500:]
    assert os.path.getsize(tmp_path / "a.pdf") > 1000


def test_en_curso(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    r = n.crear("Informe", ["local"])
    n.poner_en_curso(r, True)
    r = next(x for x in n.recordatorios() if x.id == r.id)
    assert r.en_curso and r.en_curso_desde and not r.cron_inicio          # sin cronometro por defecto
    assert [x.id for x in n.en_curso()] == [r.id] and n.columna_kanban(r) == "en_curso"
    n.bloquear(r, "Logística")
    assert not r.en_curso and n.columna_kanban(r) == "bloqueada"
    n.poner_en_curso(r, True)
    assert r.en_curso and not r.bloqueado_por
    n.completar(r)
    assert not r.en_curso and not r.en_curso_desde
