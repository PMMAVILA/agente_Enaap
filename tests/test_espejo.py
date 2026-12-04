"""Sincronizar agendas: los eventos de Outlook/Google/Thunderbird pasan a Enaap, se actualizan,
se pueden marcar atendidos y no se duplican con sus propias copias."""
import os
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import espejo as E  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.storage import AlmacenLocal  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
AHORA = datetime.now().replace(second=0, microsecond=0)


def _ev(titulo, horas, fuente="thunderbird", uid="u1", dur=1):
    ini = AHORA + timedelta(hours=horas)
    return {"id": f"tb:cal:{uid}:{ini:%Y%m%d%H%M}", "uid": uid, "titulo": titulo, "inicio": ini,
            "fin": ini + timedelta(hours=dur), "fuente": fuente, "calendario": "Trabajo", "lugar": ""}


def _nucleo(tmp_path, monkeypatch):
    import enaap.config as cfgmod
    from enaap.core import Nucleo
    from enaap.racha import Historial
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    n = Nucleo(Config(usuario="sup", nombre="Paola Ávila", perfil="supervisor", carpeta_red=""))
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    n.historial = Historial(tmp_path / "h.json")
    n.cfg.guardar = lambda: None
    monkeypatch.setattr(n, "_en_fondo", lambda fn, *a, **k: None)      # sin red ni calendarios reales
    monkeypatch.setattr(n, "_actualizar_calendario_tb", lambda: False)
    return n


def test_titulo_normal_y_destinos():
    assert E.titulo_normal("✔  Comité   de Seguimiento ") == "comité de seguimiento"
    assert E.destinos_para("thunderbird", ["local", "red", "google", "outlook", "thunderbird"], True) == \
        ["local", "red", "google", "outlook"]
    assert E.destinos_para("google", ["local", "google"], False) == ["local"]


def test_ciclo_completo(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    ev = _ev("Comité de seguimiento", 2)
    n.eventos_thunderbird = [ev]
    n._fuentes_ok = {"thunderbird"}
    n._espejar_externos()
    espejos = [r for r in n.agenda.mis_recordatorios() if r.externo]
    assert len(espejos) == 1 and espejos[0].titulo == "Comité de seguimiento"
    r = espejos[0]
    assert r.origen == "sincronizado" and r.inicio_dt == ev["inicio"] and r.pendiente
    assert r.dt == ev["inicio"] - timedelta(minutes=n.cfg.aviso_externos_min)    # se recuerda como cualquier otro
    assert n.eventos_externos() == []                                          # ya no es «externo suelto»
    # una copia en Google (marcada ✔ o no) leida de vuelta por Thunderbird no se espeja otra vez
    n.eventos_google = [dict(_ev("✔ Comité de seguimiento", 2, "google", "abc@google.com"), id="g1")]
    n._espejar_externos()
    assert len([x for x in n.agenda.mis_recordatorios() if x.externo]) == 1
    # el original cambia de hora: el espejo se actualiza
    ev2 = dict(ev, inicio=ev["inicio"] + timedelta(minutes=30), fin=ev["fin"] + timedelta(minutes=30))
    n.eventos_thunderbird = [ev2]
    n._espejar_externos()
    r = next(x for x in n.agenda.mis_recordatorios() if x.externo)
    assert r.inicio_dt == ev2["inicio"]
    # lo borran en Thunderbird (la fuente se leyo bien y trajo otros eventos): se descarta
    n.eventos_thunderbird = [_ev("Otra reunión", 5, uid="u9")]
    n._espejar_externos()
    titulos = {x.titulo for x in n.agenda.mis_recordatorios() if x.externo}
    assert titulos == {"Otra reunión"}


def test_lectura_vacia_no_borra(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    n.eventos_thunderbird = [_ev("Comité", 2)]
    n._fuentes_ok = {"thunderbird"}
    n._espejar_externos()
    # perfil movido: la lectura «sale bien» pero vacia y sin calendario encontrado -> no se borra nada
    import threading

    class _Ya:
        def __init__(self, target=None, **k):
            self.t = target

        def start(self):
            self.t()
    monkeypatch.setattr(threading, "Thread", _Ya)
    monkeypatch.setattr(n, "perfiles_thunderbird", lambda: [])
    n.cfg.agenda_thunderbird = True
    n.refrescar_agenda_thunderbird()
    assert n.eventos_thunderbird == [] and "thunderbird" not in n._fuentes_ok
    n._espejar_externos()
    assert len([x for x in n.agenda.mis_recordatorios() if x.externo]) == 1


def test_lectura_buena_y_vacia_si_borra(tmp_path, monkeypatch):
    """Borraste la ultima reunion de Google: la lectura salio bien y vino vacia -> el espejo se va."""
    n = _nucleo(tmp_path, monkeypatch)
    n.eventos_google = [dict(_ev("Comité", 2, "google", "c@google.com"), id="g1")]
    n._fuentes_ok = {"google"}
    n._espejar_externos()
    n.eventos_google = []
    n._espejar_externos()
    assert [x for x in n.agenda.mis_recordatorios() if x.externo] == []


def test_marcar_atendido_un_evento_externo(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    n.cfg.sincronizar_agendas = False              # aun sin sincronizar, «Hecho» funciona
    ev = _ev("Revisión con TI", 1)
    n.eventos_thunderbird = [ev]
    assert n.eventos_externos() and n.eventos_externos()[0]["titulo"] == "Revisión con TI"
    r = n.atender_externo(ev)
    assert not r.pendiente and n.eventos_externos() == [] and ev["id"] in n.externos_avisados
    assert n.historial.logros() == 0               # dar por atendida una reunion no infla la racha


def test_reunion_terminada_queda_atendida_sola(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    n.eventos_thunderbird = [_ev("Daily", 3)]
    n._fuentes_ok = {"thunderbird"}
    n._espejar_externos()
    r = next(x for x in n.agenda.mis_recordatorios() if x.externo)
    r.inicio = (AHORA - timedelta(hours=4)).isoformat()
    r.fin = (AHORA - timedelta(hours=3)).isoformat()
    n.agenda.guardar_local(r)
    n.eventos_thunderbird = [dict(_ev("Daily", -4), id=r.externo["id"])]
    n.eventos_thunderbird[0]["inicio"] = r.inicio_dt
    n.eventos_thunderbird[0]["fin"] = r.fin_dt
    r.externo["clave"] = E.clave(n.eventos_thunderbird[0])   # «paso el tiempo» el mismo dia (a cualquier hora)
    n.agenda.guardar_local(r)
    n._espejar_externos()
    r = next(x for x in n.agenda.mis_recordatorios() if x.externo)
    assert not r.pendiente


def test_persistente_conserva_los_recientes(tmp_path, monkeypatch):
    import enaap.core as core
    monkeypatch.setattr(core, "dir_datos", lambda: tmp_path)
    p = core._Persistente("x.json")
    for i in range(5003):
        p.add(f"{'z' if i < 3 else 'a'}{i:05d}")
    p2 = core._Persistente("x.json")
    assert "a05002" in p2 and "z00000" not in p2 and len(p2.datos) == 5000


def test_mismo_evento_en_dos_calendarios_con_titulo_distinto(tmp_path, monkeypatch):
    """Thunderbird suscrito a Google: mismo identificador iCal, aunque el titulo venga distinto."""
    n = _nucleo(tmp_path, monkeypatch)
    g = dict(_ev("Comité de seguimiento", 2, "google", "abc@google.com"), id="g1")
    n.eventos_google = [g]
    n._fuentes_ok = {"google"}
    n._espejar_externos()
    n.eventos_thunderbird = [dict(_ev("Comité de seguimiento (Sala 2)", 2, "thunderbird", "abc@google.com"))]
    n._fuentes_ok = {"google", "thunderbird"}
    for _ in range(3):
        n._espejar_externos()
    assert len([r for r in n.agenda.mis_recordatorios() if r.externo]) == 1
    assert n.eventos_externos() == []


def test_limpia_espejos_repetidos_de_versiones_anteriores(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    ev = _ev("Comité de seguimiento", 2)
    n.eventos_thunderbird = [ev]
    n._fuentes_ok = {"thunderbird"}
    a = n.espejar(ev, publicar=False)
    b = n.espejar(dict(ev, fuente="google", id="g1"), publicar=False)       # duplicado viejo
    b.externo["clave"] = "google:otro:" + f"{ev['inicio']:%Y%m%d}"
    n.agenda.guardar_local(b)
    hecho = n.espejar(dict(_ev("Otra", 3, uid="u2")), publicar=False)
    n.agenda.completar(hecho, True, publicar=False)
    n._espejar_externos()
    quedan = [r for r in n.agenda.mis_recordatorios() if r.externo]
    assert len([r for r in quedan if r.titulo == "Comité de seguimiento"]) == 1
    assert {a.id, b.id} & {r.id for r in quedan}
    assert any(r.id == hecho.id for r in quedan)                              # el historial no se toca


def test_convocatoria_importada_no_tapa_toda_la_serie_diaria(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    hoy = _ev("Daily", 2, "google", "serie@google.com")
    manana = dict(_ev("Daily", 26, "google", "serie@google.com"), id="g2")
    n.agenda.nuevo("Daily", ["local"], publicar=False, inicio=hoy["inicio"].isoformat(),
                   fecha=hoy["inicio"].isoformat(), origen="convocatoria", ical_uid="serie@google.com")
    n.eventos_google = [dict(hoy, id="g1"), manana]
    n._fuentes_ok = {"google"}
    n._espejar_externos()
    espejos = [r for r in n.agenda.mis_recordatorios() if r.externo]
    assert [r.inicio_dt for r in espejos] == [manana["inicio"]]     # el de hoy ya estaba; el de mañana sí aparece


def test_copia_vieja_no_tapa_la_reunion_vigente(tmp_path, monkeypatch):
    """Un espejo viejo de Thunderbird (ya borrado alla) con el mismo titulo y dia no debe ocultar la
    reunion vigente de Google."""
    n = _nucleo(tmp_path, monkeypatch)
    viejo = _ev("Daily", 2, "thunderbird", "vieja")
    n.espejar(viejo, publicar=False)
    n.eventos_thunderbird = [_ev("Otra cosa", 30, uid="u7")]             # Thunderbird ya no la tiene
    n.eventos_google = [dict(_ev("Daily", 3, "google", "nueva@google.com"), id="g1")]
    n._fuentes_ok = {"google", "thunderbird"}
    n._espejar_externos()
    daily = [r for r in n.agenda.mis_recordatorios() if r.externo and r.titulo == "Daily"]
    assert len(daily) == 1 and daily[0].externo["fuente"] == "google"


def test_borrada_por_ti_no_vuelve_y_la_que_regresa_de_dia_si(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    a = dict(_ev("Cliente", 2, "google", "a@google.com"), id="ga")
    b = dict(_ev("Proveedor", 3, "google", "b@google.com"), id="gb")
    n.eventos_google = [a, b]
    n._fuentes_ok = {"google"}
    n._espejar_externos()
    ra = next(r for r in n.agenda.mis_recordatorios() if r.titulo == "Cliente")
    n.eliminar(ra)                                            # la quitaste de Enaap a mano
    for _ in range(2):
        n._espejar_externos()
    assert not [r for r in n.agenda.mis_recordatorios() if r.titulo == "Cliente"]
    assert not [e for e in n.eventos_externos() if e["titulo"] == "Cliente"]
    # «Proveedor» se mueve a mañana y luego vuelve a hoy: aparece al instante
    manana = dict(b, inicio=b["inicio"] + timedelta(days=1), fin=b["fin"] + timedelta(days=1))
    n.eventos_google = [a, manana]
    n._espejar_externos()
    n.eventos_google = [a, b]
    n._espejar_externos()
    prov = [r for r in n.agenda.mis_recordatorios() if r.titulo == "Proveedor"]
    assert len(prov) == 1 and prov[0].inicio_dt == b["inicio"]


def test_vista_atrasada_de_thunderbird_no_revive_lo_borrado(tmp_path, monkeypatch):
    n = _nucleo(tmp_path, monkeypatch)
    g = dict(_ev("Comité", 2, "google", "c@google.com"), id="gc")
    t = _ev("Comité", 2, "thunderbird", "c@google.com")
    otro = dict(_ev("Otro", 5, "google", "o@google.com"), id="go")
    n.eventos_google, n.eventos_thunderbird = [g, otro], [t]
    n._fuentes_ok = {"google", "thunderbird"}
    n._espejar_externos()
    n.eventos_google = [otro]                    # borrada en Google; Thunderbird aun no se entera
    n._espejar_externos()
    n._espejar_externos()
    assert not [r for r in n.agenda.mis_recordatorios() if r.titulo == "Comité" and r.pendiente]
