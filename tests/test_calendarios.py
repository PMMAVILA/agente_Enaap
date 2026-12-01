"""Calendario de Thunderbird (lectura de su sqlite), .ics de reuniones y sincronizacion."""
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from enaap.calendario_tb import ics_de_reunion, leer_eventos


def _us(d: datetime, utc: bool = True) -> int:
    if utc:
        d = d.replace(tzinfo=datetime.now().astimezone().tzinfo).astimezone(timezone.utc).replace(tzinfo=None)
    return int((d - datetime(1970, 1, 1)).total_seconds() * 1_000_000)


def _perfil_con_calendario(tmp: Path) -> Path:
    perfil = tmp / "perfil"
    (perfil / "calendar-data").mkdir(parents=True)
    (perfil / "prefs.js").write_text(
        'user_pref("calendar.registry.cal1.name", "Trabajo");\n'
        'user_pref("calendar.registry.cal2.name", "Oculto");\n'
        'user_pref("calendar.registry.cal2.disabled", true);\n')
    con = sqlite3.connect(perfil / "calendar-data" / "local.sqlite")
    con.executescript("""
        CREATE TABLE cal_events (cal_id TEXT, id TEXT, title TEXT, flags INTEGER, event_start INTEGER,
            event_end INTEGER, event_start_tz TEXT, event_end_tz TEXT, recurrence_id INTEGER,
            recurrence_id_tz TEXT);
        CREATE TABLE cal_properties (item_id TEXT, key TEXT, value TEXT, cal_id TEXT, recurrence_id INTEGER,
            recurrence_id_tz TEXT);
        CREATE TABLE cal_recurrence (item_id TEXT, cal_id TEXT, icalString TEXT);
    """)
    hoy = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    filas = [("cal1", "u1", "Reunión con TI", 0, _us(hoy + timedelta(days=1)), _us(hoy + timedelta(days=1, hours=1)),
              "America/Lima", "America/Lima", None, None),
             ("cal1", "u2", "Daily", 16, _us(hoy), _us(hoy + timedelta(minutes=15)), "floating", "floating", None, None),
             ("cal2", "u3", "No debe verse", 0, _us(hoy), _us(hoy), "UTC", "UTC", None, None)]
    filas[1] = filas[1][:4] + (_us(hoy, utc=False), _us(hoy + timedelta(minutes=15), utc=False)) + filas[1][6:]
    con.executemany("INSERT INTO cal_events VALUES (?,?,?,?,?,?,?,?,?,?)", filas)
    con.execute("INSERT INTO cal_properties VALUES ('u1','LOCATION','Sala 3','cal1',NULL,NULL)")
    con.execute("INSERT INTO cal_recurrence VALUES ('u2','cal1','RRULE:FREQ=DAILY;COUNT=3')")
    con.commit()
    con.close()
    return perfil


def test_lee_calendario_thunderbird(tmp_path):
    perfil = _perfil_con_calendario(tmp_path)
    hoy = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    evs = leer_eventos([perfil], hoy - timedelta(days=1), hoy + timedelta(days=10))
    titulos = [(e["titulo"], e["inicio"].strftime("%d %H:%M")) for e in evs]
    assert ("Reunión con TI", (hoy + timedelta(days=1)).strftime("%d") + " 09:00") in titulos
    assert sum(1 for t, _ in titulos if t == "Daily") == 3            # repeticion diaria x3
    assert all(t != "No debe verse" for t, _ in titulos)              # calendario deshabilitado
    ti = next(e for e in evs if e["titulo"] == "Reunión con TI")
    assert ti["lugar"] == "Sala 3" and ti["calendario"] == "Trabajo" and ti["fuente"] == "thunderbird"


def test_ics_de_reunion():
    ics = ics_de_reunion("Comité, calidad", datetime(2030, 1, 2, 10), datetime(2030, 1, 2, 11), 15,
                         "Sala 2", "Agenda;\nKPIs", uid="abc@agente-enaap")
    assert "SUMMARY:Comité\\, calidad" in ics and "UID:abc@agente-enaap" in ics
    assert "TRIGGER:-PT15M" in ics and ics.count("BEGIN:VEVENT") == 1


def test_lo_nuevo_se_sincroniza_con_todo(tmp_path):
    """Una reunion creada en Enaap va a local, red, Google, Outlook y Thunderbird."""
    from enaap.config import Config
    from enaap.storage import AlmacenLocal, Agenda

    class Cal:
        def __init__(self, nombre):
            self.nombre, self.creados, self.actualizados = nombre, [], []

        def crear_evento(self, rec):
            self.creados.append(rec.titulo)
            return f"{self.nombre}-1"

        def actualizar_evento(self, rec):
            self.actualizados.append(rec.estado)

        def eliminar_evento(self, i):
            pass

    cfg = Config(usuario="ana", nombre="Ana", perfil="ejecutivo", carpeta_red=str(tmp_path / "red"))
    ag = Agenda(cfg, AlmacenLocal(tmp_path / "l.json"))
    ag.google, ag.outlook = Cal("g"), Cal("o")
    importados = []
    ag.thunderbird = lambda rec: importados.append(rec.titulo) or f"{rec.id}@agente-enaap"
    ini = datetime.now() + timedelta(days=1)
    rec = ag.nuevo("Sesión", ["local", "red", "google", "outlook", "thunderbird"],
                   fecha=(ini - timedelta(minutes=10)).isoformat(), inicio=ini.isoformat(),
                   fin=(ini + timedelta(hours=1)).isoformat())
    guardado = ag.mis_recordatorios()[0]
    assert set(guardado.enlaces) == {"local", "red", "google", "outlook", "thunderbird"}
    assert ag.google.creados == ["Sesión"] and ag.outlook.creados == ["Sesión"] and importados == ["Sesión"]
    ag.completar(rec)                                 # el cambio se propaga; Thunderbird no se reimporta
    assert ag.google.actualizados == ["hecho"] and ag.outlook.actualizados == ["hecho"] and len(importados) == 1
    # un agente no puede usar esos destinos
    agente = Agenda(Config(usuario="a", perfil="agente"), AlmacenLocal(tmp_path / "a.json"))
    assert agente.nuevo("x", ["local", "outlook", "google"]).destinos == ["local"]


def test_calendario_suscrito_thunderbird(tmp_path):
    from datetime import datetime
    from enaap import calendario_tb as TB
    perfil = tmp_path / "perfil"
    perfil.mkdir()
    (perfil / "user.js").write_text('user_pref("mail.algo", true);\n', encoding="utf-8")
    ics = tmp_path / "enaap_calendario.ics"
    ics.write_text(TB.ics_calendario([{"uid": "a@agente-enaap", "titulo": "Comité, sede", "inicio": datetime(2026, 11, 27, 9),
                                       "fin": datetime(2026, 11, 27, 10), "lugar": "Sala 2"}]), encoding="utf-8")
    texto = ics.read_text(encoding="utf-8")
    assert texto.count("BEGIN:VEVENT") == 1 and "SUMMARY:Comité\\, sede" in texto and "X-WR-CALNAME:Agente Enaap" in texto
    assert TB.suscribir(perfil, ics) and not TB.suscribir(perfil, ics)          # idempotente
    ujs = (perfil / "user.js").read_text(encoding="utf-8")
    assert 'user_pref("mail.algo", true);' in ujs and ujs.count("Agente Enaap: calendario") == 1
    assert f'calendar.registry.{TB.ID_CAL}.uri", "{ics.resolve().as_uri()}"' in ujs
    assert 'calendar.registry.agente-enaap.type", "ics"' in ujs
    assert not TB.suscrito(perfil)
    (perfil / "prefs.js").write_text(f'user_pref("calendar.registry.{TB.ID_CAL}.uri", "x");', encoding="utf-8")
    assert TB.suscrito(perfil)


def test_evento_va_al_calendario_suscrito(tmp_path, monkeypatch):
    from datetime import datetime, timedelta
    import enaap.config as cfgmod
    import enaap.core as core
    from enaap.config import Config
    from enaap.core import Nucleo
    from enaap.storage import AlmacenLocal
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    monkeypatch.setattr(core, "dir_datos", lambda: tmp_path)
    n = Nucleo(Config(usuario="u", nombre="Ana", perfil="agente", carpeta_red=""))
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    perfil = tmp_path / "tb"
    perfil.mkdir()
    monkeypatch.setattr(n, "perfiles_thunderbird", lambda: [perfil])
    ini = datetime.now() + timedelta(days=1)
    r = n.nueva_reunion("Comité", ini, ini + timedelta(hours=1), 10, ["local"])
    n.enviar_a_thunderbird(r)
    texto = n.ruta_calendario_tb().read_text(encoding="utf-8")
    assert "SUMMARY:Comité" in texto and (perfil / "user.js").exists()
    n.completar(r)                                     # al terminarla sale del calendario
    assert "Comité" not in n.ruta_calendario_tb().read_text(encoding="utf-8")


def test_calendario_borrado_en_thunderbird_no_se_lee(tmp_path):
    """Al borrar un calendario en Thunderbird sus eventos quedan en la base: Enaap no debe mostrarlos."""
    perfil = _perfil_con_calendario(tmp_path)
    con = sqlite3.connect(perfil / "calendar-data" / "local.sqlite")
    hoy = datetime.now().replace(hour=11, minute=0, second=0, microsecond=0)
    con.execute("INSERT INTO cal_events VALUES ('viejo','u9','Agenda antigua',0,?,?,'UTC','UTC',NULL,NULL)",
                (_us(hoy), _us(hoy + timedelta(hours=1))))
    con.commit()
    con.close()
    evs = leer_eventos([perfil], hoy - timedelta(days=1), hoy + timedelta(days=2))
    assert all(e["titulo"] != "Agenda antigua" for e in evs)
    assert any(e["titulo"] == "Reunión con TI" for e in evs)


def test_lo_borrado_no_reaparece_desde_la_red(tmp_path):
    from enaap.config import Config
    from enaap.storage import AlmacenLocal, Agenda
    cfg = Config(usuario="ana", nombre="Ana", perfil="ejecutivo", carpeta_red=str(tmp_path / "red"))
    ag = Agenda(cfg, AlmacenLocal(tmp_path / "l.json"))
    ini = datetime.now() + timedelta(days=1)
    rec = ag.nuevo("Vieja", ["local", "red"], fecha=ini.isoformat(), inicio=ini.isoformat())
    assert any(r.id == rec.id for r in ag.red.agenda("ana"))
    ag.eliminar_local(rec)                          # se borro aqui, pero la red todavia la tiene
    ag.sincronizar()
    assert all(r.id != rec.id for r in ag.mis_recordatorios())
    assert all(r.id != rec.id for r in ag.red.agenda("ana"))      # y se limpia tambien alla
