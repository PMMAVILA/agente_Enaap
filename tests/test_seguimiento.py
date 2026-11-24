import os
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import seguimiento as S  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.mail.thunderbird import LectorThunderbird  # noqa: E402
from enaap.models import Correo  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
LUNES = datetime(2026, 11, 16, 9, 0)


def _cfg(**kw):
    c = Config(usuario="u", nombre="Ana", perfil="agente", carpeta_red="", **kw)
    c.asuntos = {"conformidad": 5, "informe": 4}
    return c


def _env(mid, asunto, cuando, para="Juan Pérez <juan@x.pe>", **kw):
    return Correo(id=mid, asunto=asunto, remitente="Ana <ana@x.pe>", recibido=cuando, para=para, **kw)


def _rec(asunto, cuando, de="Juan <juan@x.pe>", **kw):
    return Correo(id=f"r{asunto}{cuando}", asunto=asunto, remitente=de, recibido=cuando, **kw)


def test_dias_habiles_saltan_el_fin_de_semana():
    viernes = datetime(2026, 11, 20, 17, 0)
    assert S.dias_habiles(viernes, viernes + timedelta(days=3)) == 1          # lunes
    assert S.dias_habiles(LUNES, LUNES + timedelta(days=4)) == 4


def test_asunto_base_quita_prefijos():
    assert S.asunto_base("RE: RV: Conformidad de servicio") == S.asunto_base("conformidad de servicio")
    assert S.asunto_base("Rpta: Informe") == "informe"


def test_sin_respuesta_avisa_y_con_respuesta_no(tmp_path):
    cfg = _cfg(seguimiento_dias=3)
    est = S.EstadoSeguimiento(tmp_path / "s.json")
    ahora = LUNES + timedelta(days=4)                                          # viernes
    envs = [_env("<a@x>", "Conformidad octubre", LUNES),
            _env("<b@x>", "Informe mensual", LUNES),
            _env("<c@x>", "Informe final", LUNES, hilo="CONV1"),
            _env("<d@x>", "Almuerzo", LUNES),                                  # no vigilado
            _env("<e@x>", "RE: Conformidad nov", LUNES)]                       # es una respuesta mia
    recibidos = [_rec("RE: Informe mensual", LUNES + timedelta(days=1)),       # mismo asunto
                 _rec("Otra cosa", LUNES + timedelta(days=1), hilo="CONV1")]   # misma conversacion (Outlook)
    lista = S.calcular(envs, recibidos, cfg, est, ahora)
    assert [x.asunto for x in lista] == ["Conformidad octubre"]
    assert lista[0].dias == 4 and lista[0].destino == "Juan Pérez"
    # respuesta que cita el Message-ID
    recibidos.append(_rec("Sin asunto relacionado", LUNES + timedelta(days=2), refs="<a@x>"))
    assert S.calcular(envs, recibidos, cfg, est, ahora) == []


def test_aun_no_toca_y_modo_todos(tmp_path):
    est = S.EstadoSeguimiento(tmp_path / "s.json")
    envs = [_env("<d@x>", "Almuerzo", LUNES)]
    assert S.calcular(envs, [], _cfg(), est, LUNES + timedelta(days=4)) == []             # no vigilado
    assert len(S.calcular(envs, [], _cfg(seguimiento_modo="todos"), est, LUNES + timedelta(days=4))) == 1
    assert S.calcular(envs, [], _cfg(seguimiento_modo="todos"), est, LUNES + timedelta(days=1)) == []


def test_descartar_y_posponer_persisten(tmp_path):
    cfg = _cfg()
    envs = [_env("<a@x>", "Conformidad", LUNES), _env("<b@x>", "Informe", LUNES)]
    est = S.EstadoSeguimiento(tmp_path / "s.json")
    est.descartar("<a@x>")
    est.posponer("<b@x>", 2)
    est2 = S.EstadoSeguimiento(tmp_path / "s.json")
    assert S.calcular(envs, [], cfg, est2, datetime.now()) == []
    est2.descartar("<a@x>", False)
    assert [x.id for x in S.calcular(envs, [], cfg, est2, datetime.now())] == ["<a@x>"]


def test_texto_insistir():
    x = S.Seguimiento("<a@x>", "Conformidad", "juan@x.pe", LUNES, 4)
    asunto, cuerpo = S.texto_insistir(x, "Ana")
    assert asunto == "RE: Conformidad" and "16/11" in cuerpo and cuerpo.endswith("Ana")


def test_lee_enviados_de_thunderbird(tmp_path):
    cuenta = tmp_path / "ImapMail" / "imap.x.pe"
    sbd = cuenta / "[Gmail].sbd"
    sbd.mkdir(parents=True)
    (cuenta / "INBOX").write_text("")
    (cuenta / "INBOX.msf").write_text("")
    hace2 = (datetime.now() - timedelta(days=2)).strftime("%a, %d %b %Y %H:%M:%S -0500")
    msg = ("From - x\nX-Mozilla-Status: 0001\nMessage-ID: <env1@x>\nFrom: Ana <ana@x.pe>\n"
           "To: Juan <juan@x.pe>, Luis <luis@x.pe>\nSubject: Conformidad\n"
           f"Date: {hace2}\n\nHola\n")
    (sbd / "Enviados").write_text(msg)
    (sbd / "Enviados.msf").write_text("")
    lector = LectorThunderbird("", str(cuenta), "ana@x.pe", True, en_proceso=False)
    envs = lector.enviados(14)
    assert [(c.id, c.asunto) for c in envs] == [("<env1@x>", "Conformidad")]
    assert "luis@x.pe" in envs[0].para and S.nombre_destino(envs[0].para) == "Juan y 1 más"


def test_respuesta_de_thunderbird_trae_referencias(tmp_path):
    from enaap.mail.thunderbird import _analizar
    crudo = (b"From - x\nMessage-ID: <r@x>\nIn-Reply-To: <env1@x>\nReferences: <z@x> <env1@x>\n"
             b"From: Juan <juan@x.pe>\nSubject: RE: Conformidad\nDate: Fri, 20 Nov 2026 08:00:00 -0500\n\nOk\n")
    c = _analizar(crudo)
    assert "<env1@x>" in c.refs


def test_bloque_de_concentracion(tmp_path):
    from enaap.core import Nucleo
    from enaap.racha import Historial
    from enaap.storage import AlmacenLocal
    n = Nucleo(_cfg(foco_minutos=25))
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    n.historial = Historial(tmp_path / "h.json")
    eventos = []
    n.foco_cambio.connect(eventos.append)
    n.iniciar_foco(50)
    assert n.foco["minutos"] == 50 and n.t_foco.isActive()
    n.foco["inicio"] -= timedelta(minutes=50)                 # simula que pasaron 50 min
    n.terminar_foco(True)
    assert n.foco is None and n.minutos_foco_hoy() == 50
    assert eventos[-1]["fin_de"]["completo"] is True
    n.iniciar_foco()                                           # duracion por defecto
    assert n.foco["minutos"] == 25
    n.terminar_foco(False)
    assert n.historial._dia().get("focos") == 1
