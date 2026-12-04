import os
from pathlib import Path

from enaap.mail import descubrir
from enaap.mail.thunderbird import LectorThunderbird

MSG = ("From - Mon Nov 20 08:00:00 2026\nX-Mozilla-Status: 0000\nMessage-ID: <{id}@x>\n"
       "From: Ana <ana@x.pe>\nSubject: {asunto}\nDate: Fri, 20 Nov 2026 08:00:00 -0500\n\nHola\n")


def _perfil_falso(base: Path) -> Path:
    tb = base / "Thunderbird"
    perfil = tb / "Profiles" / "abcd.default-release"
    for carpeta, asunto in (("ImapMail/imap.gmail.com", "Gmail"), ("ImapMail/outlook.office365.com", "Trabajo")):
        (perfil / carpeta).mkdir(parents=True)
        (perfil / carpeta / "INBOX").write_text(MSG.format(id=asunto, asunto=asunto))
    (perfil / "Mail" / "Local Folders").mkdir(parents=True)   # sin INBOX: se ignora
    (tb / "profiles.ini").write_text("[General]\nStartWithLastProfile=1\n\n[Profile0]\nName=default-release\n"
                                     "IsRelative=1\nPath=Profiles/abcd.default-release\nDefault=1\n")
    (perfil / "prefs.js").write_text(
        'user_pref("mail.server.server1.directory-rel", "[ProfD]ImapMail/imap.gmail.com");\n'
        'user_pref("mail.server.server1.name", "juan@gmail.com");\n'
        'user_pref("mail.server.server1.type", "imap");\n'
        'user_pref("mail.server.server2.directory-rel", "[ProfD]ImapMail/outlook.office365.com");\n'
        'user_pref("mail.server.server2.name", "juan@empresa.pe");\n'
        'user_pref("mail.server.server2.type", "imap");\n'
        'user_pref("mail.server.server3.directory-rel", "[ProfD]Mail/Local Folders");\n'
        'user_pref("mail.server.server3.type", "none");\n')
    return perfil


def test_descubre_cuentas_thunderbird(tmp_path, monkeypatch):
    perfil = _perfil_falso(tmp_path)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "sin_home")
    cuentas = descubrir.cuentas_thunderbird()
    assert sorted(c["nombre"] for c in cuentas) == ["juan@empresa.pe", "juan@gmail.com"]
    assert all(c["perfil"] == str(perfil) and "default-release" in c["detalle"] for c in cuentas)

    elegida = next(c for c in cuentas if c["nombre"] == "juan@empresa.pe")
    solo = LectorThunderbird(elegida["perfil"], elegida["id"]).ultimos(10)
    todas = LectorThunderbird(elegida["perfil"]).ultimos(10)
    assert [c.asunto for c in solo] == ["Trabajo"]
    assert sorted(c.asunto for c in todas) == ["Gmail", "Trabajo"]


def test_descubrir_no_falla_sin_clientes(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    cuentas, avisos = descubrir.descubrir()
    assert cuentas == [] and avisos == []
    assert os.environ["APPDATA"] == str(tmp_path)


def test_varias_cuentas_de_varios_clientes(tmp_path, monkeypatch):
    from enaap.config import Config
    from enaap.mail import LectorMultiple, crear_lector, cuentas_elegidas
    perfil = _perfil_falso(tmp_path)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "sin_home")
    cuentas = descubrir.cuentas_thunderbird()
    cfg = Config(usuario="ana", perfil="supervisor", cuentas_correo=[
        {k: c[k] for k in ("cliente", "id", "nombre", "perfil")} for c in cuentas])
    lector = crear_lector(cfg)
    assert isinstance(lector, LectorMultiple) and len(lector.lectores) == 2
    correos = lector.ultimos(10)
    assert sorted((c.asunto, c.cuenta) for c in correos) == [("Gmail", "juan@gmail.com"),
                                                             ("Trabajo", "juan@empresa.pe")]

    class Caida:                       # una cuenta que falla no impide leer las demas
        nombre = "Outlook"

        def ultimos(self, n, dias=0, solo_bandeja=False):
            raise OSError("Outlook no responde")
    lector.lectores.append(Caida())
    assert len(lector.ultimos(10)) == 2 and "Outlook no responde" in lector.errores[0]

    # configuracion antigua (una sola cuenta) sigue funcionando
    viejo = Config(usuario="ana", perfil="supervisor", cliente_correo="thunderbird",
                   cuenta_correo=cuentas[0]["id"], thunderbird_perfil=str(perfil))
    assert len(cuentas_elegidas(viejo)) == 1 and crear_lector(viejo).ultimos(5)
    assert crear_lector(Config(usuario="a", perfil="supervisor", cliente_correo="ninguno")) is None


def test_thunderbird_microsoft_store_maildir_y_tildes(tmp_path, monkeypatch):
    """Perfil de la version Microsoft Store, bandeja maildir y ruta con tildes en prefs.js."""
    local = tmp_path / "Local"
    raiz = local / "Packages" / "Mozilla.Thunderbird_abc123" / "LocalCache" / "Roaming" / "Thunderbird"
    perfil = raiz / "Profiles" / "x.default-release"
    carpeta = tmp_path / "Correo de José" / "imap.empresa.pe"          # directory absoluto con tilde
    for sub in ("cur", "new"):
        (carpeta / "INBOX" / sub).mkdir(parents=True)
    (carpeta / "INBOX" / "cur" / "1.eml").write_text(MSG.format(id="m1", asunto="Maildir"))
    perfil.mkdir(parents=True)
    (raiz / "profiles.ini").write_text("[Profile0]\nName=default-release\nIsRelative=1\n"
                                       "Path=Profiles/x.default-release\n")
    ruta_js = str(carpeta).replace("\\", "\\\\")
    (perfil / "prefs.js").write_text(
        f'user_pref("mail.server.server1.directory", "{ruta_js}");\n'
        'user_pref("mail.server.server1.name", "jos\\u00e9@empresa.pe");\n', encoding="utf-8")
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "sin_home")
    cuentas = descubrir.cuentas_thunderbird()
    assert [c["nombre"] for c in cuentas] == ["josé@empresa.pe"]
    correos = LectorThunderbird(cuentas[0]["perfil"], cuentas[0]["id"], cuentas[0]["nombre"]).ultimos(5)
    assert [(c.asunto, c.cuenta) for c in correos] == [("Maildir", "josé@empresa.pe")]


def test_thunderbird_portable_elegido_a_mano(tmp_path, monkeypatch):
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "sin_home")
    portable = tmp_path / "ThunderbirdPortable"
    perfil = portable / "Data" / "profile"
    (perfil / "Mail" / "pop.empresa.pe").mkdir(parents=True)
    (perfil / "Mail" / "pop.empresa.pe" / "Inbox").write_text(MSG.format(id="p", asunto="Portable"))
    assert descubrir.cuentas_thunderbird() == []
    cuentas = descubrir.cuentas_thunderbird([str(portable)])       # carpeta raiz elegida a mano
    assert [c["nombre"] for c in cuentas] == ["pop.empresa.pe"]


def test_busca_en_otras_unidades(tmp_path, monkeypatch):
    """Perfil en otra unidad (p. ej. D:\\Correo\\Thunderbird\\...) encontrado recorriendo la unidad."""
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "sin_home")
    unidad_d = tmp_path / "D"
    perfil = unidad_d / "Respaldos" / "Correo" / "Thunderbird" / "Profiles" / "y.default"
    (perfil / "ImapMail" / "imap.gmail.com").mkdir(parents=True)
    (perfil / "ImapMail" / "imap.gmail.com" / "INBOX").write_text(MSG.format(id="d", asunto="En D"))
    (perfil / "prefs.js").write_text('user_pref("mail.server.server1.directory-rel", '
                                     '"[ProfD]ImapMail/imap.gmail.com");\n'
                                     'user_pref("mail.server.server1.name", "ana@gmail.com");\n')
    (unidad_d / "Windows" / "System32").mkdir(parents=True)          # se salta
    hallados = descubrir.buscar_en_unidades([unidad_d])
    assert hallados == [perfil]
    monkeypatch.setattr(descubrir, "unidades_locales", lambda: [unidad_d])
    cuentas, avisos = descubrir.descubrir(todas_las_unidades=True)
    assert [c["nombre"] for c in cuentas] == ["ana@gmail.com"] and avisos == []


def test_lee_todos_los_de_n_dias(tmp_path):
    """Con `dias` se leen todos los correos del periodo, no solo los ultimos n."""
    from datetime import datetime, timedelta
    from email.utils import format_datetime
    carpeta = tmp_path / "ImapMail" / "imap.x.pe"
    carpeta.mkdir(parents=True)
    ahora = datetime.now().astimezone()
    msgs = []
    for i, horas in enumerate([1, 30, 24 * 10, 24 * 20, 24 * 45]):     # el ultimo: hace 45 dias
        msgs.append(f"From - x\nX-Mozilla-Status: 0000\nMessage-ID: <{i}@x>\nSubject: M{i}\n"
                    f"Date: {format_datetime(ahora - timedelta(hours=horas))}\n\nhola\n")
    (carpeta / "INBOX").write_text("\n".join(reversed(msgs)))          # mbox: del mas viejo al mas nuevo
    lector = LectorThunderbird(str(tmp_path), str(carpeta), "x")
    assert [c.asunto for c in lector.ultimos(2)] == ["M0", "M1"]
    assert [c.asunto for c in lector.ultimos(2, dias=30)] == ["M0", "M1", "M2", "M3"]


def test_abrir_correo_thunderbird(tmp_path, monkeypatch):
    """«Abrir» busca el mensaje en la bandeja, lo guarda como .eml y lo abre con Thunderbird."""
    from enaap.mail import thunderbird as tb
    monkeypatch.setenv("APPDATA", str(tmp_path / "datos"))
    carpeta = tmp_path / "ImapMail" / "imap.x.pe"
    carpeta.mkdir(parents=True)
    (carpeta / "INBOX").write_text(MSG.format(id="a", asunto="Uno") + "\n" + MSG.format(id="b", asunto="Dos"))
    lector = tb.LectorThunderbird(str(tmp_path), str(carpeta), "x")
    correos = lector.ultimos(10)
    lanzados = []
    monkeypatch.setattr(tb, "exe_thunderbird", lambda perfil=None: "thunderbird.exe")
    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: lanzados.append(args))
    dos = next(c for c in correos if c.asunto == "Dos")
    lector.abrir(dos.id)
    exe, eml = lanzados[0]
    assert exe == "thunderbird.exe" and eml.endswith(".eml")
    assert b"Subject: Dos" in Path(eml).read_bytes() and b"Subject: Uno" not in Path(eml).read_bytes()


def test_mismo_asunto_en_dias_distintos_y_subcarpetas(tmp_path, monkeypatch):
    """Caso real: «MIGRACIONES DEL MES» del 12 y del 19 con el mismo Message-ID; otro movido a
    una subcarpeta por un filtro. Deben verse todos; enviados/papelera no."""
    from datetime import datetime, timedelta
    from email.utils import format_datetime
    from enaap.mail.thunderbird import LectorThunderbird as LT
    cuenta = tmp_path / "ImapMail" / "imap.empresa.pe"
    (cuenta / "INBOX.sbd").mkdir(parents=True)
    ahora = datetime.now().astimezone()

    def m(mid, asunto, dias):
        return (f"From - x\nX-Mozilla-Status: 0000\nMessage-ID: <{mid}>\nSubject: {asunto}\n"
                f"Date: {format_datetime(ahora - timedelta(days=dias))}\n\ncuerpo {dias}\n")
    (cuenta / "INBOX").write_text(m("migra@claro", "MIGRACIONES DEL MES", 8) + "\n" +
                                  m("migra@claro", "MIGRACIONES DEL MES", 1))
    (cuenta / "INBOX.msf").write_text("")
    (cuenta / "INBOX.sbd" / "Claro").write_text(m("filtro@x", "Movido por filtro", 3))
    (cuenta / "INBOX.sbd" / "Claro.msf").write_text("")
    (cuenta / "Sent").write_text(m("env@x", "Enviado por mi", 2))
    (cuenta / "Sent.msf").write_text("")
    (cuenta / "Trash").write_text(m("pap@x", "En la papelera", 2))
    (cuenta / "Trash.msf").write_text("")

    lector = LT(str(tmp_path), str(cuenta), "piero@empresa.pe")
    correos = lector.ultimos(60, dias=30)
    asuntos = sorted((c.asunto, c.cuenta) for c in correos)
    assert asuntos == [("MIGRACIONES DEL MES", "piero@empresa.pe"), ("MIGRACIONES DEL MES", "piero@empresa.pe"),
                       ("Movido por filtro", "piero@empresa.pe · Bandeja de entrada/Claro")]
    assert len({c.id for c in correos}) == 3                    # ids distintos aunque el Message-ID se repita
    viejo = min((c for c in correos if c.asunto.startswith("MIGRA")), key=lambda c: c.recibido)
    import subprocess
    from enaap.mail import thunderbird as tb
    lanzados = []
    monkeypatch.setenv("APPDATA", str(tmp_path / "datos"))
    monkeypatch.setattr(tb, "exe_thunderbird", lambda perfil=None: "tb.exe")
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: lanzados.append(args))
    lector.abrir(viejo.id)                                       # abre el del dia 12, no el del 19
    assert b"cuerpo 8" in Path(lanzados[0][1]).read_bytes()
    assert {e["carpeta"] for e in lector.estadisticas} == {"Bandeja de entrada", "Bandeja de entrada/Claro"}
    # solo bandeja de entrada si se desactiva
    assert len(LT(str(tmp_path), str(cuenta), "x", todas_carpetas=False).ultimos(60, dias=30)) == 2


def test_lectura_incremental_mbox(tmp_path):
    from datetime import datetime, timedelta
    from email.utils import format_datetime
    import enaap.mail.thunderbird as tb
    ruta = tmp_path / "INBOX"
    ahora = datetime.now().astimezone()

    def m(i, estado="0000"):
        return (f"From - x\nX-Mozilla-Status: {estado}\nMessage-ID: <{i}@x>\nSubject: M{i}\n"
                f"Date: {format_datetime(ahora - timedelta(hours=10 - i))}\n\nhola\n")
    ruta.write_bytes("".join(m(i) for i in range(3)).encode())
    limite = datetime.now() - timedelta(days=30)
    assert [c.asunto for c in tb.leer_mbox_incremental(ruta, 0, limite)] == ["M0", "M1", "M2"]
    llamadas = []
    original = tb._analizar
    tb._analizar = lambda crudo: (llamadas.append(1), original(crudo))[1]
    try:
        with open(ruta, "ab") as f:                      # llega un correo: solo se analiza ese
            f.write(m(3).encode())
        assert [c.asunto for c in tb.leer_mbox_incremental(ruta, 0, limite)][-1] == "M3"
        assert len(llamadas) == 1
        import os
        datos = ruta.read_bytes().replace(b"X-Mozilla-Status: 0000\nMessage-ID: <1@x>",
                                          b"X-Mozilla-Status: 0001\nMessage-ID: <1@x>")
        ruta.write_bytes(datos)                          # Thunderbird marca leido (mismo tamano)
        st = ruta.stat()                                 # Windows: el reloj de archivos va a saltos de ~15 ms
        os.utime(ruta, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
        cs = tb.leer_mbox_incremental(ruta, 0, limite)
        assert [c.leido for c in cs] == [False, True, False, False] and len(llamadas) == 1
        ruta.write_bytes((m(0) + m(3)).encode())         # compactado: se relee
        assert [c.asunto for c in tb.leer_mbox_incremental(ruta, 0, limite)] == ["M0", "M3"]
    finally:
        tb._analizar = original


def test_cabeceras_utf8_sin_codificar():
    """Sistemas internos envian asuntos con tildes sin =?utf-8?...?=: deben leerse bien."""
    from enaap.mail.thunderbird import _analizar
    c = _analizar("Subject: Reunión de aprobación ñ\nFrom: José <j@x.pe>\n"
                  "Date: Fri, 20 Nov 2026 10:00:00 -0500\n\nhola\n".encode())
    assert c.asunto == "Reunión de aprobación ñ" and c.remitente.startswith("José")
    c = _analizar("Subject: Migración\nDate: Fri, 20 Nov 2026 10:00:00 -0500\n\nx\n".encode("cp1252"))
    assert c.asunto == "Migración"



def test_correos_con_saltos_crlf():
    """Thunderbird en Windows guarda con CRLF: cabeceras, cuerpo y particion deben funcionar."""
    from enaap.mail.thunderbird import _analizar, _con_offsets
    msg = ("From - x\r\nX-Mozilla-Status: 0001\r\nMessage-ID: <c@x>\r\nSubject: Migración\r\n"
           "Date: Fri, 20 Nov 2026 10:00:00 -0500\r\n\r\nTexto del correo de prueba\r\n")
    pares = _con_offsets((msg + msg.replace("<c@x>", "<d@x>")).encode(), 0)
    assert len(pares) == 2
    c = _analizar(pares[0][1])
    assert c.asunto == "Migración" and c.id == "<c@x>" and c.leido and "Texto del correo" in c.cuerpo
