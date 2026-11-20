from datetime import datetime
from urllib.parse import parse_qs, urlparse

from enaap import gcal
from enaap.models import Recordatorio


def test_enlace_prellenado():
    url = gcal.enlace_agregar("Comité", datetime(2030, 1, 2, 15, 0), datetime(2030, 1, 2, 16, 0),
                              "Revisar KPIs", "Sala 2")
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://calendar.google.com/calendar/render?")
    assert q["action"] == ["TEMPLATE"] and q["text"] == ["Comité"] and q["location"] == ["Sala 2"]
    ini, fin = q["dates"][0].split("/")
    assert ini.endswith("Z") and fin.endswith("Z") and ini < fin


def test_modo_navegador_no_duplica(monkeypatch):
    abiertos = []
    monkeypatch.setattr(gcal.webbrowser, "open", abiertos.append)
    g = gcal.GoogleEnlace()
    rec = Recordatorio("Llamar", fecha="2030-01-02T10:00:00")
    rec.enlaces["google"] = g.crear_evento(rec)
    g.actualizar_evento(rec)
    g.eliminar_evento(rec.enlaces["google"])
    assert len(abiertos) == 1 and rec.enlaces["google"] == gcal.MARCA_NAVEGADOR


def test_resolver_credenciales(tmp_path):
    f = tmp_path / "c.json"
    f.write_text("{}")
    assert gcal.resolver_credenciales(str(f)) == str(f)
    assert gcal.resolver_credenciales(str(tmp_path / "no.json")) == gcal.credencial_incluida()
