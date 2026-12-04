import os
from datetime import datetime, time, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import casos as CA  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.models import Correo, Recordatorio  # noqa: E402
from enaap.storage import AlmacenLocal, CarpetaCompartida  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
T = {t["nombre"]: dict(t, habiles=False) for t in CA.TIPOS_DEFECTO}      # horas corridas: pruebas a cualquier hora
TH = {t["nombre"]: dict(t, habiles=True) for t in CA.TIPOS_DEFECTO}   # tipo con «Horario laboral» marcado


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
    # se trabaja de lunes a domingo (feriados incluidos) en el horario de la jornada
    assert CA.vencimiento(TH["NC"], datetime(2026, 11, 27, 17, 0), "17:30", "08:30") == datetime(2026, 11, 28, 10, 0)
    assert CA.vencimiento(TH["NC"], datetime(2026, 11, 28, 17, 10), "17:30", "08:30") == datetime(2026, 11, 29, 10, 10)
    assert CA.vencimiento(TH["OCC"], datetime(2026, 11, 27, 10, 0), "17:30", "08:30") == datetime(2026, 11, 29, 10, 0)
    assert CA.vencimiento(TH["OCC"], datetime(2026, 11, 27, 19, 0), "17:30", "08:30") == datetime(2026, 11, 30, 8, 30)
    assert CA.vencimiento(TH["Escalamiento de visita"], datetime(2026, 12, 7, 17, 0), "17:30", "08:30") == \
        datetime(2026, 12, 8, 9, 0)                                      # el feriado tambien se trabaja
    CA.configurar(dias=[0, 1, 2, 3, 4, 5], feriados=False, sabado="09:00-13:00")    # si fuera lunes a sabado
    try:
        assert CA.vencimiento(TH["NC"], datetime(2026, 11, 27, 17, 0), "17:30", "08:30") == datetime(2026, 11, 28, 10, 30)
        assert CA.vencimiento(TH["Escalamiento de visita"], datetime(2026, 12, 7, 17, 0), "17:30", "08:30") == \
            datetime(2026, 12, 10, 9, 0)                                 # 8 y 9 de diciembre son feriados
    finally:
        CA.configurar()
    assert CA.plazo_texto(TH["OCC"]) == "2 días hábiles" and CA.plazo_texto(TH["NC"]) == "2 horas hábiles"
    assert not CA.habiles({"nombre": "OCC", "plazo": "48"})                # por defecto: 24 horas del dia
    assert not any(CA.habiles(t) for t in CA.TIPOS_DEFECTO)
    c2 = datetime(2026, 11, 27, 17, 0)
    assert CA.vencimiento(CA.TIPOS_DEFECTO[1], c2, "17:30", "08:30") == datetime(2026, 11, 27, 19, 0)   # NC 2 h corridas
    assert CA.vencimiento(CA.TIPOS_DEFECTO[2], c2, "17:30", "08:30") == datetime(2026, 11, 29, 17, 0)   # OCC 48 h
    assert CA.vencimiento(CA.TIPOS_DEFECTO[3], c2, "17:30", "08:30") == datetime(2026, 11, 27, 18, 0)   # visita 1 h
    assert CA.plazo_texto(CA.TIPOS_DEFECTO[1]) == "2 horas"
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
    # a las 10:00: si la prueba corre de noche, +95 min cruzaria la medianoche y seria «reincidente»
    ahora = datetime.combine(datetime.now().date(), time(10, 0))
    for r in jefe_lider.casos():
        r.caso["creado"], r.caso["vence"] = ahora.isoformat(), (ahora + timedelta(hours=2)).isoformat()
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
    c2 = CA.registrar_alerta({}, "vencido", datetime(2026, 11, 29, 9))
    c2 = CA.registrar_alerta(c2, "vencido", datetime(2026, 11, 30, 9))       # domingo y lunes: seguidos
    assert CA.dias_seguidos(c2, date(2026, 11, 30)) == 2
    c3 = CA.registrar_alerta({}, "vencido", datetime(2026, 11, 28, 9))
    c3 = CA.registrar_alerta(c3, "vencido", datetime(2026, 11, 30, 9))       # sabado y lunes: falta el domingo
    assert CA.dias_seguidos(c3, date(2026, 11, 30)) == 1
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
    assert wb.sheetnames == ["Casos", "Bitácora", "Resumen", "Líderes", "Motivos", "Retención"]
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


def test_motivos_respuesta_y_metricas():
    assert CA.motivos(T["Cancelación"], "Retenido")[0] == "Descuento ofrecido"
    assert CA.motivos(T["NC"], "Atendido") == []
    assert CA.motivos({"motivos": {"Rechazado": ["A", "B"]}}, "Rechazado") == ["A", "B"]
    txt = CA.respuesta_cliente(None, {"cliente": "Pérez", "numero": "9", "tipo": "NC"}, "Rechazado", "Faltan documentos",
                               "", "Luis")
    assert "Pérez" in txt and "Faltan documentos" in txt and txt.endswith("Luis")
    base = datetime(2026, 11, 27, 9, 0)
    recs = [Recordatorio(titulo="a", caso={"tipo": "Cancelación", "creado": base.isoformat(), "vence": "2026-11-27T17:30",
                                         "tomado": (base + timedelta(minutes=10)).isoformat(), "lider": "l", "creado_por": "a",
                                         "lider_nombre": "Luis", "creado_por_nombre": "Ana", "cerrado": "2026-11-27T10:00:00",
                                         "a_tiempo": True, "resultado": "Retenido", "motivo": "Descuento ofrecido"}),
            Recordatorio(titulo="b", caso={"tipo": "Cancelación", "creado": base.isoformat(), "vence": "2026-11-27T17:30",
                                         "tomado": (base + timedelta(minutes=30)).isoformat(), "lider": "l", "creado_por": "a",
                                         "lider_nombre": "Luis", "creado_por_nombre": "Ana", "cerrado": "2026-11-27T11:00:00",
                                         "a_tiempo": True, "resultado": "Ingresado", "motivo": "Precio"})]
    m = CA.metricas(recs)
    assert m["lideres"]["Luis"]["mediana_tomar"] in (10, 30) and m["lideres"]["Luis"]["promedio_tomar"] == 20
    assert m["retencion"] == {"retenidos": 1, "ingresados": 1, "pct": 50} and m["agentes"]["Ana"]["pct_retencion"] == 50
    assert m["motivos"][("Cancelación", "Retenido")] == {"Descuento ofrecido": 1}


def test_turno_y_disponibilidad():
    ahora = datetime(2026, 11, 27, 13, 20)
    turnos = [{"usuario": "eva", "dias": [0, 1, 2, 3, 4], "desde": "13:00", "hasta": "14:00"}]
    assert CA.de_turno(turnos, ahora)["usuario"] == "eva" and CA.de_turno(turnos, ahora.replace(hour=15)) is None
    conectado = {"ultima_conexion": (ahora - timedelta(minutes=2)).isoformat(),
                 "avance": {"jornada": {"inicio": "08:30", "fin": "17:30", "almuerzo": "13:00", "almuerzo_min": 60}}}
    assert not CA.disponible(conectado, ahora)                               # en su almuerzo
    assert CA.disponible(conectado, ahora.replace(hour=11))
    assert not CA.disponible(dict(conectado, ultima_conexion=(ahora - timedelta(hours=3)).isoformat()), ahora.replace(hour=11))
    assert not CA.disponible(dict(conectado, avance={"ausente_activa": True}), ahora.replace(hour=11))
    assert CA.minutos_para_tomar({"creado": "2026-11-27T10:00:00", "vence": "2026-11-27T11:00"}, 15) == 15
    assert CA.minutos_para_tomar({"creado": "2026-11-27T10:00:00", "vence": "2026-11-27T10:20"}, 15) == 5


def test_cobertura_si_no_lo_toman(tmp_path, monkeypatch):
    red = tmp_path / "red"
    red.mkdir()
    ag = _nucleo(tmp_path, monkeypatch, red, "agente", "agente", "Ana Agente")
    avisos = []
    monkeypatch.setattr(ag, "enviar_aviso", lambda t, p, urgente=False, dias=1, extra=None: avisos.append((t, p)))
    ahora = datetime.now().isoformat(timespec="seconds")
    ag.cfg.caso_cobertura_min = 15
    mio = ag.crear_caso(T["OCC"], "Reclamo", "", lider={"usuario": "lider", "nombre": "Luis Líder"})
    ag.usuarios_red = [{"usuario": "lider", "nombre": "Luis Líder", "perfil": "supervisor", "ultima_conexion": ahora},
                       {"usuario": "lider2", "nombre": "Rosa Líder", "perfil": "supervisor", "ultima_conexion": ahora}]
    carpeta = CarpetaCompartida(str(red))

    def atrasar(items):
        for r in items:
            if r.caso:
                r.caso = dict(r.caso, creado=(datetime.now() - timedelta(minutes=40)).isoformat())
        return items
    carpeta.modificar_agenda("lider", atrasar)
    monkeypatch.setattr(ag, "_refrescar_equipo", lambda: None)
    ag._revisar_delegados()
    nuevo = [r for r in carpeta.agenda("lider2") if r.caso]
    viejo = [r for r in carpeta.agenda("lider") if r.caso]
    assert nuevo and nuevo[0].caso["lider"] == "lider2" and "Cobertura" in nuevo[0].bitacora[-1]["texto"]
    assert viejo and viejo[0].estado == "reasignado"
    mio = [r for r in ag.agenda.mis_recordatorios() if r.id == mio.id][0]
    assert mio.delegado["usuario"] == "lider2" and mio.caso["lider_nombre"] == "Rosa Líder"
    assert {tuple(p) for _, p in avisos} >= {("lider2",), ("lider",)}


def test_promesa_al_cliente(tmp_path, monkeypatch):
    red = tmp_path / "red"
    red.mkdir()
    lid = _nucleo(tmp_path, monkeypatch, red, "supervisor", "lider", "Luis Líder")
    avisos = []
    monkeypatch.setattr(lid, "enviar_aviso", lambda t, p, urgente=False, dias=1, extra=None: avisos.append((t, p)))
    prom = datetime.now() + timedelta(minutes=20)
    rec = lid.crear("[NC] x", ["local"], caso={"tipo": "NC", "creado": datetime.now().isoformat(),
                                               "vence": (datetime.now() + timedelta(hours=5)).isoformat(),
                                               "lider": "lider", "creado_por": "agente", "cliente": "Pérez",
                                               "tomado": datetime.now().isoformat(), "promesa": prom.isoformat(timespec="minutes")})
    assert CA.estado_promesa(rec.caso) == "pronto"
    alertas = []
    lid.caso_alerta.connect(lambda r, nivel: alertas.append(nivel))
    lid._revisar_promesas(datetime.now())
    lid._revisar_promesas(datetime.now())
    assert alertas == ["promesa"]
    lid._revisar_promesas(prom + timedelta(minutes=20))
    assert alertas[-1] == "promesa_incumplida" and avisos and avisos[-1][1] == ["agente"]
    r2 = lid.casos()[0]
    lid.cumplir_promesa(r2)
    assert CA.estado_promesa(r2.caso) == "cumplida"



def test_sin_lider_avisa_al_ejecutivo_y_reasigna(tmp_path, monkeypatch):
    red = tmp_path / "red"
    red.mkdir()
    ag = _nucleo(tmp_path, monkeypatch, red, "agente", "agente", "Ana Agente")
    avisos = []
    monkeypatch.setattr(ag, "enviar_aviso", lambda t, p, urgente=False, dias=1, extra=None: avisos.append((t, p, extra)))
    mio = ag.crear_caso(T["OCC"], "Reclamo", "", lider={"usuario": "lider", "nombre": "Luis Líder"})
    viejo = (datetime.now() - timedelta(hours=2)).isoformat()
    ag.usuarios_red = [{"usuario": "lider", "nombre": "Luis Líder", "perfil": "supervisor", "ultima_conexion": viejo},
                       {"usuario": "jefe", "nombre": "Eva Ejecutiva", "perfil": "ejecutivo"}]
    monkeypatch.setattr(ag, "_refrescar_equipo", lambda: None)
    ag._revisar_delegados()                                              # el lider esta desconectado y no hay otro
    sin = [x for x in avisos if x[2] and x[2].get("tipo") == "caso_sin_lider"]
    assert len(sin) == 1 and sin[0][1] == ["jefe"] and sin[0][2]["duenio"] == "lider"
    ag._revisar_delegados()
    assert len([x for x in avisos if x[2] and x[2].get("tipo") == "caso_sin_lider"]) == 1   # una sola vez
    carpeta = CarpetaCompartida(str(red))
    suyo = [r for r in carpeta.agenda("lider") if r.caso][0]
    assert suyo.caso["sin_lider_avisado"] and "se avisó al ejecutivo" in suyo.bitacora[-1]["texto"]
    # el ejecutivo lo reasigna
    eje = _nucleo(tmp_path, monkeypatch, red, "ejecutivo", "jefe", "Eva Ejecutiva")
    monkeypatch.setattr(eje, "enviar_aviso", lambda *a, **k: None)
    monkeypatch.setattr(eje, "_refrescar_equipo", lambda: None)
    eje.reasignar_caso(suyo.id, "lider", {"usuario": "lider2", "nombre": "Rosa Líder"}, "Luis no está")
    nuevo = [r for r in carpeta.agenda("lider2") if r.caso][0]
    assert nuevo.caso["lider"] == "lider2" and nuevo.caso["reasignaciones"][-1]["por"] == "Eva Ejecutiva"
    assert [r for r in carpeta.agenda("lider") if r.caso][0].estado == "reasignado"
    # el agente sigue el caso movido
    ag.usuarios_red.append({"usuario": "lider2", "nombre": "Rosa Líder", "perfil": "supervisor",
                            "ultima_conexion": datetime.now().isoformat()})
    ag._revisar_delegados()
    mio = [r for r in ag.agenda.mis_recordatorios() if r.id == mio.id][0]
    assert mio.pendiente and mio.delegado["usuario"] == "lider2" and mio.caso["lider_nombre"] == "Rosa Líder"
    # queda en el reporte
    from enaap import bitacora_casos as BC
    from openpyxl import load_workbook
    ruta = BC.exportar_excel([nuevo], str(tmp_path / "r.xlsx"), "x")
    wb = load_workbook(ruta)
    cab = [c.value for c in wb["Casos"][4]]
    assert wb["Casos"].cell(row=5, column=cab.index("Reasignaciones") + 1).value == 1
    assert wb["Casos"].cell(row=5, column=cab.index("Sin líder: aviso al ejecutivo") + 1).value is not None
    eventos = [row[5] for row in wb["Bitácora"].iter_rows(min_row=2, values_only=True)]
    assert any("Luis Líder a Rosa Líder" in e for e in eventos)


def test_adivinar_tipo_desde_texto():
    tipos = CA.TIPOS_DEFECTO
    nombres = [t["nombre"] for t in tipos]
    assert nombres[CA.adivinar_tipo("Cliente Pérez solicita la cancelación del servicio", tipos)] == "Cancelación"
    assert nombres[CA.adivinar_tipo("Pide nota de crédito por cobro doble", tipos)] == "NC"
    assert nombres[CA.adivinar_tipo("El técnico no llegó a la visita programada", tipos)] == "Escalamiento de visita"
    assert nombres[CA.adivinar_tipo("Reclamo OCC por facturación", tipos)] == "OCC"
    assert CA.adivinar_tipo("Hola, ¿cómo estás?", tipos) == 0


def test_copiloto_analiza_la_llamada():
    from enaap import copiloto as CP
    ahora = datetime(2026, 11, 27, 9, 0)
    r = CP.analizar("Cliente Juan Pérez quiere dar de baja por precio. Ticket 45210. Lo llamo el jueves a las 10",
                    CA.TIPOS_DEFECTO, ahora=ahora)
    assert r["tipo_nombre"] == "Cancelación" and r["seguro"] and r["numero"] == "45210" and r["cliente"] == "Juan Pérez"
    assert r["promesa"][0] == datetime(2026, 12, 3, 10, 0)
    assert CP.analizar("sra. Rosa Quispe: el técnico no llegó", CA.TIPOS_DEFECTO, ahora=ahora)["tipo_nombre"] == \
        "Escalamiento de visita"
    assert CP.promesa("le devuelvo la llamada mañana a las 4pm", ahora)[0] == datetime(2026, 11, 28, 16, 0)
    assert CP.promesa("el cliente está molesto", ahora) is None
    previo = Recordatorio(titulo="x", caso={"cliente": "Juan Pérez", "numero": "", "creado": (ahora).isoformat()})
    previo.caso["creado"] = datetime.now().isoformat()
    assert CP.historial_cliente("juan pérez", "", [previo]) == [previo]
    assert CP.texto_duracion(125) == "02:05"


def test_mapa_de_calor():
    from enaap import mapa_calor as MC
    ahora = datetime(2026, 11, 27, 18, 0)
    lunes9 = datetime(2026, 11, 23, 9, 15)
    recs = [Recordatorio(titulo=f"c{k}", caso={"tipo": "NC", "creado": (lunes9 - timedelta(weeks=k % 2)).isoformat(),
                                             "vence": "2026-11-23T11:00", "cerrado": "2026-11-23T12:00:00",
                                             "a_tiempo": k % 3 != 0}) for k in range(6)]
    recs.append(Recordatorio(titulo="otro", caso={"tipo": "OCC", "creado": datetime(2026, 11, 25, 15, 0).isoformat(),
                                                 "vence": "2026-11-27T15:00", "cerrado": "x", "a_tiempo": True}))
    casos, por_tipo = MC.casos_por_franja(recs, semanas=2, ahora=ahora)
    assert casos[0][9] == 3 and casos[2][15] == 0.5 and por_tipo[(0, 9)] == {"NC": 6}
    venc, _ = MC.casos_por_franja(recs, semanas=2, solo_vencidos=True, ahora=ahora)
    assert venc[0][9] == 1
    usuarios = [{"usuario": "l", "perfil": "supervisor", "avance": {"jornada": {"inicio": "10:00", "fin": "18:00"}}},
                {"usuario": "a", "perfil": "agente"}]
    lid = MC.cobertura(usuarios, [])
    assert lid[0][9] == 0 and lid[0][10] == 1 and lid[2][15] == 1
    rec = MC.recomendaciones(casos, lid, por_tipo)
    assert rec and rec[0]["dia"] == 0 and rec[0]["desde"] == "09:00" and rec[0]["tipo"] == "NC" and rec[0]["lideres"] == 0
    con_turno = MC.cobertura(usuarios, [{"usuario": "x", "dias": [0], "desde": "09:00", "hasta": "10:00"}])
    assert con_turno[0][9] == 1
