import os
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import casos as CA  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.models import Correo, Recordatorio  # noqa: E402
from enaap.storage import AlmacenLocal, CarpetaCompartida  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
T = {t["nombre"]: t for t in CA.TIPOS_DEFECTO}


def _nucleo(tmp_path, monkeypatch, red, perfil, usuario, nombre):
    import enaap.config as cfgmod
    import enaap.core as core
    from enaap.core import Nucleo
    from enaap.racha import Historial
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    monkeypatch.setattr(core, "dir_datos", lambda: tmp_path)
    n = Nucleo(Config(usuario=usuario, nombre=nombre, perfil=perfil, carpeta_red=str(red), jornada_fin="17:30"))
    n.agenda.local = AlmacenLocal(tmp_path / f"l_{usuario}.json")
    n.historial = Historial(tmp_path / f"h_{usuario}.json")
    n.cfg.guardar = lambda: None
    n.agenda.red._ok_hasta = 1e12
    monkeypatch.setattr(n, "_en_fondo", lambda fn, *a, pool=None: fn(*a))
    carpeta = CarpetaCompartida(str(red))
    for u, nom, pf in (("agente", "Ana Agente", "agente"), ("lider", "Luis Líder", "supervisor"),
                       ("jefe", "Eva Ejecutiva", "ejecutivo")):
        carpeta.registrar(Config(usuario=u, nombre=nom, perfil=pf))
    n.usuarios_red = [{"usuario": "agente", "nombre": "Ana Agente", "perfil": "agente"},
                      {"usuario": "lider", "nombre": "Luis Líder", "perfil": "supervisor"},
                      {"usuario": "jefe", "nombre": "Eva Ejecutiva", "perfil": "ejecutivo"}]
    return n


def test_plazos_por_tipo():
    c = datetime(2026, 11, 27, 10, 0)
    assert CA.vencimiento(T["Cancelación"], c, "17:30") == datetime(2026, 11, 27, 17, 30)
    assert CA.vencimiento(T["Cancelación"], datetime(2026, 11, 27, 17, 10), "17:30") == datetime(2026, 11, 27, 23, 59)
    assert CA.vencimiento(T["NC"], c) == c + timedelta(hours=2)
    assert CA.vencimiento(T["OCC"], c) == c + timedelta(hours=48)
    assert CA.vencimiento(T["Escalamiento de visita"], c) == c + timedelta(hours=1)
    caso = {"creado": c.isoformat(), "vence": (c + timedelta(hours=2)).isoformat()}
    assert CA.umbral_aviso(caso) == timedelta(minutes=30)
    assert CA.estado(caso, c + timedelta(minutes=30))[0] == "verde"
    assert CA.estado(caso, c + timedelta(minutes=70))[0] == "ambar"
    assert CA.estado(caso, c + timedelta(minutes=100))[0] == "rojo"
    assert CA.estado(caso, c + timedelta(minutes=130))[0] == "vencido"
    assert CA.texto_restante(timedelta(minutes=-75)) == "venció hace 1 h 15 min"
    assert CA.detectar_numero("RE: Ticket #45210 de Pérez") == "45210"
    assert "Cliente: Pérez" in CA.completar_plantilla(T["NC"]["plantilla"], "Pérez", "45210")


def test_circuito_completo(tmp_path, monkeypatch):
    red = tmp_path / "red"
    red.mkdir()
    agente = _nucleo(tmp_path, monkeypatch, red, "agente", "agente", "Ana Agente")
    avisos_ag = []
    monkeypatch.setattr(agente, "enviar_aviso", lambda t, p, urgente=False, dias=1, extra=None: avisos_ag.append((p, extra)))
    lider = {"usuario": "lider", "nombre": "Luis Líder"}
    correo = Correo("m1", "Ticket #777 cliente pide NC", "Cliente <c@x.pe>", datetime.now(), cuerpo="Necesito mi NC")
    mio = agente.crear_caso(T["NC"], "Cliente pide NC", "Monto: 50", "777", "Pérez", lider, correo)
    assert mio.caso["seguimiento"] and mio.bloqueado_por == "Luis Líder" and "m1" in agente.atendidos
    carpeta = CarpetaCompartida(str(red))
    suyo = [r for r in carpeta.agenda("lider") if r.caso][0]
    assert suyo.titulo == "[NC] Cliente pide NC" and suyo.prioridad == "critica" and not suyo.caso.get("tomado")
    # el lider recibe el caso: pop-up «nuevo»
    jefe_lider = _nucleo(tmp_path, monkeypatch, red, "supervisor", "lider", "Luis Líder")
    avisos_li = []
    monkeypatch.setattr(jefe_lider, "enviar_aviso", lambda t, p, urgente=False, dias=1, extra=None: avisos_li.append((t, p, extra)))
    jefe_lider.agenda.sincronizar()
    alertas = []
    jefe_lider.caso_alerta.connect(lambda r, nivel: alertas.append(nivel))
    ahora = datetime.now()
    jefe_lider._revisar_casos(ahora)
    assert alertas == ["nuevo"]
    rec = jefe_lider.casos()[0]
    jefe_lider.tomar_caso(rec)
    assert rec.caso["tomado"] and rec.en_curso and avisos_li[-1][1] == ["agente"]
    # cerca del vencimiento: pop-up cada 10 min
    jefe_lider._revisar_casos(ahora + timedelta(minutes=95))
    jefe_lider._revisar_casos(ahora + timedelta(minutes=100))
    jefe_lider._revisar_casos(ahora + timedelta(minutes=106))
    assert alertas == ["nuevo", "por_vencer", "por_vencer"]
    # vencido: alerta al lider y aviso al ejecutivo una sola vez
    jefe_lider._revisar_casos(ahora + timedelta(minutes=125))
    jefe_lider._revisar_casos(ahora + timedelta(minutes=126))
    assert alertas[-1] == "vencido"
    al_jefe = [x for x in avisos_li if x[2] and x[2].get("tipo") == "caso_vencido"]
    assert len(al_jefe) == 1 and al_jefe[0][1] == ["jefe"]
    # el agente ve que lo tomaron; no vuelve a escalar
    agente._revisar_delegados()
    mio = [r for r in agente.agenda.mis_recordatorios() if r.id == mio.id][0]
    assert mio.caso.get("tomado")
    assert not [x for x in avisos_ag if x[1] and x[1].get("tipo") == "caso_vencido"]
    # el lider cierra; el agente lo ve cerrado
    jefe_lider.cerrar_caso(jefe_lider.casos()[0], True, "Se emitió la NC")
    agente._revisar_delegados()
    mio = [r for r in agente.agenda.mis_recordatorios() if r.id == mio.id][0]
    assert not mio.pendiente and mio.caso.get("informado") and mio.caso.get("nota_cierre") == "Se emitió la NC"


def test_agente_escala_si_el_lider_esta_apagado(tmp_path, monkeypatch):
    red = tmp_path / "red"
    red.mkdir()
    agente = _nucleo(tmp_path, monkeypatch, red, "agente", "agente", "Ana Agente")
    avisos = []
    monkeypatch.setattr(agente, "enviar_aviso", lambda t, p, urgente=False, dias=1, extra=None: avisos.append((p, extra)))
    mio = agente.crear_caso(T["Escalamiento de visita"], "Visita técnica", "", lider={"usuario": "lider", "nombre": "Luis"})
    carpeta = CarpetaCompartida(str(red))

    def atrasar(items):
        for r in items:
            if r.caso:
                r.caso = dict(r.caso, vence=(datetime.now() - timedelta(minutes=5)).isoformat())
        return items
    carpeta.modificar_agenda("lider", atrasar)
    agente._revisar_delegados()
    agente._revisar_delegados()
    escal = [x for x in avisos if x[1] and x[1].get("tipo") == "caso_vencido"]
    assert len(escal) == 1 and escal[0][0] == ["jefe"]
    assert [r for r in carpeta.agenda("lider") if r.caso][0].caso["escalado_ejecutivo"]
    assert [r for r in agente.agenda.mis_recordatorios() if r.id == mio.id][0].caso["escalado_ejecutivo"]


def test_resumen_y_propio(tmp_path, monkeypatch):
    red = tmp_path / "red"
    red.mkdir()
    n = _nucleo(tmp_path, monkeypatch, red, "agente", "agente", "Ana")
    yo = n.crear_caso(T["OCC"], "Reclamo OCC", "", lider=None)
    assert not yo.caso.get("seguimiento") and yo.caso["tomado"] and yo.en_curso
    vencido = Recordatorio(titulo="x", caso={"tipo": "NC", "creado": "2026-11-27T08:00:00", "vence": "2026-11-27T09:00"})
    cerrado = Recordatorio(titulo="y", estado="hecho", caso={"tipo": "NC", "cerrado": datetime.now().isoformat(),
                                                             "a_tiempo": True, "vence": "2026-11-27T09:00"})
    seg = Recordatorio(titulo="z", caso={"tipo": "NC", "seguimiento": True, "vence": "2026-11-27T09:00"})
    r = CA.resumen({"luis": [vencido, cerrado, seg], "agente": [yo]}, datetime(2026, 11, 27, 12, 0))
    assert r["abiertos"] == 2 and r["vencidos"] == 1 and r["sin_tomar"] == 1 and r["pct_a_tiempo"] == 100
    assert r["por_persona"]["luis"]["vencidos"] == 1 and r["por_tipo"]["NC"]["cerrados"] == 1


def test_lideres_autorizados(tmp_path):
    from enaap import autorizados as AU
    assert AU.autorizado(None, "x", "supervisor")                      # sin lista: rige lo anterior
    AU.guardar(tmp_path, {"eva": {"perfil": "ejecutivo"}, "LUIS": {"perfil": "supervisor"}, "ana": {"perfil": "agente"}},
               "eva")
    lista = AU.leer(tmp_path)
    assert set(lista) == {"eva", "luis"}
    assert AU.autorizado(lista, "luis", "supervisor") and not AU.autorizado(lista, "luis", "ejecutivo")
    assert AU.autorizado(lista, "eva", "supervisor")                    # un ejecutivo puede actuar de supervisor
    assert not AU.autorizado(lista, "ana", "supervisor") and AU.autorizado(lista, "ana", "agente")
    assert AU.perfil_valido(lista, "ana", "supervisor", "agente") == "agente"
    assert AU.perfil_valido(lista, "luis", "ejecutivo", "supervisor") == "supervisor"
    assert AU.puede_editar(lista, "eva", "ejecutivo") and not AU.puede_editar(lista, "luis", "supervisor")
    assert AU.puede_editar(None, "nuevo", "ejecutivo") and not AU.puede_editar(None, "nuevo", "agente")


def test_solo_lideres_autorizados_cuentan(tmp_path, monkeypatch):
    red = tmp_path / "red"
    red.mkdir()
    n = _nucleo(tmp_path, monkeypatch, red, "supervisor", "lider", "Luis Líder")
    assert n.soy_lider() and [u["usuario"] for u in n.lideres()] == []      # el unico supervisor soy yo
    n._autorizados = {"jefe": {"perfil": "ejecutivo"}}
    assert not n.soy_lider() and n.ejecutivos() == ["jefe"]
    n.usuarios_red.append({"usuario": "falso", "nombre": "Se cree jefe", "perfil": "ejecutivo"})
    assert n.ejecutivos() == ["jefe"]


def test_rellamada_y_reincidencia(tmp_path, monkeypatch):
    from datetime import date
    red = tmp_path / "red"
    red.mkdir()
    n = _nucleo(tmp_path, monkeypatch, red, "agente", "agente", "Ana")
    avisos = []
    monkeypatch.setattr(n, "enviar_aviso", lambda t, p, urgente=False, dias=1, extra=None: avisos.append((t, p, extra)))
    lider = {"usuario": "lider", "nombre": "Luis Líder"}
    n.crear_caso(T["NC"], "Cobro doble", "", "777", "Pérez", lider)
    assert not avisos
    otro = n.crear_caso(T["OCC"], "Otra vez el cobro", "", "", "pérez", lider)
    assert otro.caso.get("rellamada_de") and otro.titulo.startswith("🔁")
    rell = [x for x in avisos if x[2] and x[2].get("motivo") == "rellamada"]
    assert rell and set(rell[0][1]) == {"lider", "jefe"}
    # reincidencia: alertas en dos dias habiles seguidos
    c = CA.registrar_alerta({}, "por_vencer", datetime(2026, 11, 26, 10))
    c = CA.registrar_alerta(c, "vencido", datetime(2026, 11, 27, 9))
    assert CA.dias_seguidos(c, date(2026, 11, 27)) == 2
    c2 = CA.registrar_alerta({}, "vencido", datetime(2026, 11, 27, 9))
    c2 = CA.registrar_alerta(c2, "vencido", datetime(2026, 11, 30, 9))       # viernes y lunes: seguidos (hábiles)
    assert CA.dias_seguidos(c2, date(2026, 11, 30)) == 2
    lid = _nucleo(tmp_path, monkeypatch, red, "supervisor", "lider", "Luis Líder")
    av2 = []
    monkeypatch.setattr(lid, "enviar_aviso", lambda t, p, urgente=False, dias=1, extra=None: av2.append((t, p, extra)))
    rec = lid.crear("[NC] x", ["local"], caso={"tipo": "NC", "creado": "2026-11-26T08:00:00", "vence": "2026-11-26T10:00",
                                               "lider": "lider", "lider_nombre": "Luis", "tomado": "2026-11-26T08:10"})
    alertas = []
    lid.caso_alerta.connect(lambda r, nivel: alertas.append(nivel))
    lid._revisar_casos(datetime(2026, 11, 26, 11, 0))
    lid._revisar_casos(datetime(2026, 11, 27, 9, 0))
    lid._revisar_casos(datetime(2026, 11, 27, 9, 30))
    assert "reincidente" in alertas and alertas.count("reincidente") == 1
    re_av = [x for x in av2 if x[2] and x[2].get("tipo") == "caso_reincidente"]
    assert len(re_av) == 1 and "jefe" in re_av[0][1]
    rec = lid.casos()[0]
    assert len(rec.caso["alertas"]) >= 3 and rec.caso["dias_seguidos"] == 2


def test_exportar_bitacora(tmp_path):
    from openpyxl import load_workbook
    from enaap import bitacora_casos as BC
    r1 = Recordatorio(titulo="[NC] Cobro", caso={"tipo": "NC", "numero": "1", "cliente": "Pérez", "creado": "2026-11-27T08:00:00",
                                               "vence": "2026-11-27T10:00", "creado_por_nombre": "Ana", "lider": "l",
                                               "lider_nombre": "Luis", "creado_por": "a",
                                               "alertas": [{"fecha": "2026-11-27T09:30", "nivel": "por_vencer"}],
                                               "dias_alerta": ["2026-11-27"]},
                      bitacora=[{"fecha": "2026-11-27T08:10:00", "por_nombre": "Luis", "texto": "Tomó el caso"}])
    r2 = Recordatorio(titulo="[OCC] x", estado="hecho", caso={"tipo": "OCC", "creado": "2026-11-26T08:00:00",
                                                             "vence": "2026-11-28T08:00", "cerrado": "2026-11-27T08:00:00",
                                                             "a_tiempo": True, "informado": True, "nota_cierre": "ok"})
    assert [r.titulo for r in BC.filtrar([r1, r2], estado="cerrados")] == ["[OCC] x"]
    ruta = BC.exportar_excel([r1, r2], str(tmp_path / "c.xlsx"), "Bitácora")
    wb = load_workbook(ruta)
    assert wb.sheetnames == ["Casos", "Bitácora", "Resumen"]
    assert wb["Casos"].cell(row=5, column=4).value in ("[NC] Cobro", "[OCC] x")
    eventos = [row[5] for row in wb["Bitácora"].iter_rows(min_row=2, values_only=True)]
    assert "Tomó el caso" in eventos and "Alerta: por vencer" in eventos and any("registrado" in e for e in eventos)
    h = BC.html_reporte([r1, r2], "Bitácora")
    assert "Pérez" in h and "100%" in h
    import subprocess
    import sys
    codigo = ("import os; os.environ['QT_QPA_PLATFORM']='offscreen'\nfrom PySide6.QtWidgets import QApplication\n"
              "app=QApplication([])\nfrom enaap import bitacora_casos as BC\nfrom enaap.models import Recordatorio\n"
              "r=Recordatorio(titulo='x', caso={'tipo':'NC','creado':'2026-11-27T08:00:00','vence':'2026-11-27T10:00'})\n"
              f"BC.exportar_pdf([r], {str(tmp_path / 'c.pdf')!r}, 'Bitácora')")
    res = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60,
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert res.returncode == 0, res.stderr[-400:]
    assert os.path.getsize(tmp_path / "c.pdf") > 1000


def test_resultado_al_cerrar(tmp_path, monkeypatch):
    from openpyxl import load_workbook
    from enaap import bitacora_casos as BC
    assert CA.resultados(T["Cancelación"]) == ["Ingresado", "Retenido"]
    assert CA.resultados(T["NC"]) == CA.resultados(T["OCC"]) == CA.resultados(T["Escalamiento de visita"]) == \
        ["Atendido", "Rechazado"]
    assert CA.resultados({"nombre": "Cancelación", "plazo": "fin_dia"}) == ["Ingresado", "Retenido"]   # tipos guardados antes
    red = tmp_path / "red"
    red.mkdir()
    n = _nucleo(tmp_path, monkeypatch, red, "supervisor", "lider", "Luis Líder")
    avisos = []
    monkeypatch.setattr(n, "enviar_aviso", lambda t, p, urgente=False, dias=1, extra=None: avisos.append((t, p)))
    r = n.crear("[Cancelación] Baja", ["local"], caso={"tipo": "Cancelación", "creado": datetime.now().isoformat(),
                                                       "vence": (datetime.now() + timedelta(hours=3)).isoformat(),
                                                       "creado_por": "agente", "creado_por_nombre": "Ana",
                                                       "lider": "lider", "tomado": datetime.now().isoformat()})
    n.cerrar_caso(r, True, "Se le ofreció descuento", "Retenido")
    assert r.caso["resultado"] == "Retenido" and "«Retenido»" in r.bitacora[-1]["texto"]
    assert avisos and "RETENIDO" in avisos[-1][0] and avisos[-1][1] == ["agente"]
    res = CA.resumen({"lider": [r]})
    assert res["por_tipo"]["Cancelación"]["resultados"] == {"Retenido": 1}
    ruta = BC.exportar_excel([r], str(tmp_path / "r.xlsx"), "x")
    wb = load_workbook(ruta)
    cab = [c.value for c in wb["Casos"][4]]
    assert wb["Casos"].cell(row=5, column=cab.index("Resultado") + 1).value == "Retenido"
    assert "Retenido" in [c.value for c in wb["Resumen"][1]]
