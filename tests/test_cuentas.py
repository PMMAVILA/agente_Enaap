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

        def ultimos(self, n):
            raise OSError("Outlook no responde")
    lector.lectores.append(Caida())
    assert len(lector.ultimos(10)) == 2 and "Outlook no responde" in lector.errores[0]

    # configuracion antigua (una sola cuenta) sigue funcionando
    viejo = Config(usuario="ana", perfil="supervisor", cliente_correo="thunderbird",
                   cuenta_correo=cuentas[0]["id"], thunderbird_perfil=str(perfil))
    assert len(cuentas_elegidas(viejo)) == 1 and crear_lector(viejo).ultimos(5)
    assert crear_lector(Config(usuario="a", perfil="supervisor", cliente_correo="ninguno")) is None
