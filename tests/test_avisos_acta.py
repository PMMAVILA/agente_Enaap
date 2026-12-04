import os
import time
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import acta as AC  # noqa: E402
from enaap import avisos as AV  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.storage import AlmacenLocal, CarpetaCompartida  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])


def test_para_mi_filtra_destinos_propios_y_vistos():
    a1 = AV.nuevo("sup", "Sup", "Todos", ["*"])
    a2 = AV.nuevo("sup", "Sup", "Solo Ana", ["ana"])
    a3 = AV.nuevo("ana", "Ana", "Mio", ["*"])
    a4 = AV.nuevo("sup", "Sup", "Para Luis", ["luis"])
    assert [a["texto"] for a in AV.para_mi([a1, a2, a3, a4], "ANA", set())] == ["Todos", "Solo Ana"]
    assert [a["texto"] for a in AV.para_mi([a1, a2], "ana", {a1["id"]})] == ["Solo Ana"]


def test_carpeta_compartida_avisos_y_lecturas(tmp_path):
    red = CarpetaCompartida(str(tmp_path))
    a = AV.nuevo("sup", "Sup", "Corte de sistema a las 4", ["*"], urgente=True)
    red.publicar_aviso(a)
    viejo = AV.nuevo("sup", "Sup", "Ayer", ["*"])
    viejo["expira"] = (datetime.now() - timedelta(hours=1)).isoformat()
    red.publicar_aviso(viejo)
    assert [x["texto"] for x in red.avisos()] == ["Corte de sistema a las 4"]       # el vencido no
    red.marcar_aviso_leido(a["id"], "ana", "Ana")
    red.marcar_aviso_leido(a["id"], "luis", "Luis")
    assert sorted(x["nombre"] for x in red.leidos_de(a["id"])) == ["Ana", "Luis"]


def _nucleo(tmp_path, usuario, perfil):
    from enaap.core import Nucleo
    cfg = Config(usuario=usuario, nombre=usuario.capitalize(), perfil=perfil, carpeta_red=str(tmp_path / "red"))
    n = Nucleo(cfg)
    n.agenda.local = AlmacenLocal(tmp_path / f"{usuario}.json")
    return n


def _esperar(cond, s=5):
    fin = time.time() + s
    while time.time() < fin and not cond():
        _app.processEvents()
        time.sleep(0.05)
    return cond()


def test_aviso_de_supervisor_a_agente_con_lectura(tmp_path, monkeypatch):
    import enaap.core as core
    monkeypatch.setattr(core, "dir_datos", lambda: tmp_path)
    sup = _nucleo(tmp_path, "sup", "supervisor")
    ana = _nucleo(tmp_path, "ana", "agente")
    ana.avisos_vistos.datos.clear()
    assert sup.puede_enviar_avisos() and not ana.puede_enviar_avisos()
    sup.enviar_aviso("Reunión general a las 5", ["*"], urgente=True)
    assert _esperar(lambda: sup.avisos_enviados)
    recibidos = []
    ana.aviso_recibido.connect(recibidos.append)
    ana._revisar_avisos()
    assert [a["texto"] for a in recibidos] == ["Reunión general a las 5"] and ana.avisos_pendientes
    ana._revisar_avisos()
    assert len(recibidos) == 1                                  # no se repite
    ana.confirmar_aviso(recibidos[0]["id"])
    assert not ana.avisos_pendientes
    assert _esperar(lambda: sup.agenda.red.leidos_de(recibidos[0]["id"]))
    sup._revisar_avisos()
    assert [x["usuario"] for x in sup.avisos_enviados[0]["leidos"]] == ["ana"]


def test_acta_texto_y_archivo():
    a = AC.Acta("Comité: SIGA / TI", datetime(2026, 11, 24, 16, 0), "Juan, Ana", "Aprobar cronograma\n- Enviar informe",
                [AC.TareaActa("Enviar informe", "juan", "Juan", datetime(2026, 11, 27, 9, 0), "alta")], "Paola")
    t = a.texto()
    assert "# Acta: Comité: SIGA / TI" in t and "- Aprobar cronograma" in t and "- Enviar informe" in t
    assert "- [ ] Enviar informe — Juan · para el 27/11 09:00 · prioridad alta" in t
    assert a.nombre_archivo() == "2026-11-24_1600_Comité_SIGA__TI.md"


def test_terminadas_en_la_ventana():
    ahora = datetime(2026, 11, 24, 17, 10)
    rs = [{"id": "a", "titulo": "A", "inicio": datetime(2026, 11, 24, 16, 0), "fin": datetime(2026, 11, 24, 17, 0)},
          {"id": "b", "titulo": "B", "inicio": datetime(2026, 11, 24, 15, 0)},                  # sin fin: 1 h
          {"id": "c", "titulo": "C", "inicio": datetime(2026, 11, 24, 17, 0), "fin": datetime(2026, 11, 24, 18, 0)}]
    assert [r["id"] for r in AC.terminadas(rs, ahora, set())] == ["a"]
    assert AC.terminadas(rs, ahora, {"a|202611241600"}) == []


def test_guardar_acta_crea_tareas(tmp_path, monkeypatch):
    import enaap.config as cfgmod
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    sup = _nucleo(tmp_path, "sup", "supervisor")
    a = AC.Acta("Comité", datetime.now(), "", "Acuerdo 1",
                [AC.TareaActa("Mi tarea"), AC.TareaActa("Tarea de Ana", "ana", "Ana", None, "alta")])
    ruta = sup.guardar_acta(a)
    assert os.path.exists(ruta) and "Acuerdo 1" in open(ruta, encoding="utf-8").read()
    assert [r.titulo for r in sup.recordatorios()] == ["Mi tarea"]
    assert _esperar(lambda: [r.titulo for r in sup.agenda.red.agenda("ana")] == ["Tarea de Ana"])
    assert _esperar(lambda: list((tmp_path / "red" / "AgenteEnaap" / "actas").glob("*.md")))
