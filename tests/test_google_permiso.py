"""Un permiso de Google vencido o revocado se borra y se vuelve a pedir."""
import json
import sys
import types

import pytest

import enaap.gcal as G


class _RefreshError(Exception):
    pass


def _falsos(monkeypatch, tmp_path, refresh_falla):
    """Módulos de Google simulados: credencial vencida cuya renovación falla (o no)."""
    llamadas = {"flujo": 0}

    class Creds:
        def __init__(self, valid=False):
            self.valid, self.expired, self.refresh_token = valid, not valid, "r"

        @classmethod
        def from_authorized_user_file(cls, *_):
            return cls()

        def refresh(self, _):
            if refresh_falla:
                raise _RefreshError("('invalid_grant: Token has been expired or revoked.', {'error': 'invalid_grant'})")
            self.valid, self.expired = True, False

        def to_json(self):
            return json.dumps({"ok": True})

    class Flujo:
        def __init__(self, *_):
            pass

        @classmethod
        def from_client_secrets_file(cls, *_):
            return cls()

        def authorization_url(self, **kw):
            return "https://accounts.google.com/x", "e"

        def run_local_server(self, **kw):
            llamadas["flujo"] += 1
            return Creds(valid=True)

    mods = {
        "google.auth.transport.requests": types.SimpleNamespace(Request=lambda: None),
        "google.oauth2.credentials": types.SimpleNamespace(Credentials=Creds),
        "googleapiclient.discovery": types.SimpleNamespace(build=lambda *a, **k: "servicio"),
        "google_auth_oauthlib.flow": types.SimpleNamespace(InstalledAppFlow=Flujo),
    }
    for nombre, m in mods.items():
        monkeypatch.setitem(sys.modules, nombre, m)
    monkeypatch.setattr(G, "dir_datos", lambda: tmp_path)
    (tmp_path / "google_token.json").write_text("{}")
    return llamadas


def test_sincronizar_con_permiso_vencido_lo_borra_y_avisa(monkeypatch, tmp_path):
    _falsos(monkeypatch, tmp_path, refresh_falla=True)
    g = G.GoogleCalendar("cred.json")
    with pytest.raises(PermissionError, match="Conectar con Google"):
        g.servicio()
    assert not (tmp_path / "google_token.json").exists() and not g.conectado()


def test_conectar_con_permiso_vencido_pide_permiso_nuevo(monkeypatch, tmp_path):
    llamadas = _falsos(monkeypatch, tmp_path, refresh_falla=True)
    g = G.GoogleCalendar("cred.json")
    g.conectar(al_url=lambda u: None)
    assert llamadas["flujo"] == 1 and g.conectado()


def test_renovacion_normal_sigue_funcionando(monkeypatch, tmp_path):
    llamadas = _falsos(monkeypatch, tmp_path, refresh_falla=False)
    assert G.GoogleCalendar("cred.json").servicio() == "servicio" and llamadas["flujo"] == 0


def test_error_de_red_no_borra_el_permiso():
    assert not G._permiso_vencido(OSError("Connection reset"))
    assert G._permiso_vencido(_RefreshError("invalid_grant: Token has been expired or revoked."))


def test_llamadas_en_paralelo_van_de_a_una_y_reintentan_ssl(monkeypatch, tmp_path):
    """Varias copias a la vez compartiendo la conexión corrompían el SSL: ahora van de a una."""
    import ssl
    import threading
    import time
    monkeypatch.setattr(G, "dir_datos", lambda: tmp_path)
    g = G.GoogleCalendar("cred.json")
    estado = {"dentro": 0, "max": 0, "llamadas": 0, "fallo": True}
    cand = threading.Lock()

    class Req:
        def execute(self):
            with cand:
                estado["dentro"] += 1
                estado["max"] = max(estado["max"], estado["dentro"])
                estado["llamadas"] += 1
                fallar = estado["fallo"]
                estado["fallo"] = False
            time.sleep(0.01)
            with cand:
                estado["dentro"] -= 1
            if fallar:
                raise ssl.SSLError("DECRYPTION_FAILED_OR_BAD_RECORD_MAC")
            return {"id": "e"}

    class Srv:
        def events(self):
            return self

        def insert(self, **kw):
            return Req()

    monkeypatch.setattr(g, "_servicio", lambda *a, **k: Srv())
    hilos = [threading.Thread(target=lambda: g._llamar(lambda s: s.insert())) for _ in range(8)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert estado["max"] == 1                       # nunca dos a la vez
    assert estado["llamadas"] == 9                  # 8 + 1 reintento por el SSL
