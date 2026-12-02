from datetime import date, timedelta

from enaap.racha import Historial


def _h(tmp_path, **kw):
    return Historial(tmp_path / "h.json", **kw)


def _dia(h, d, logros, pendientes=5):
    h.dias[d.isoformat()] = {"completados": logros, "correos": 0, "creados": 0,
                             "pendientes": pendientes, "vencidos": 0, "criticos": 0}


def test_racha_y_mejor_racha(tmp_path, monkeypatch):
    import enaap.feriados as F
    monkeypatch.setattr(F, "feriado", lambda d, *a, **k: None)   # un feriado no corta la racha: aqui, sin feriados
    h = _h(tmp_path, meta=3, fines_libres=False)
    hoy = date.today()
    for i, logros in enumerate([3, 4, 0, 5, 3, 3]):          # dias -6..-1
        _dia(h, hoy - timedelta(days=6 - i), logros)
    assert h.racha() == 3                                  # -3,-2,-1 (hoy aun en curso: neutro)
    assert h.mejor_racha() == 3
    h.evento("completados", 2)
    h.evento("correos", 1)                                 # hoy llega a la meta
    assert h.logros() == 3 and h.racha() == 4 and h.mejor_racha() == 4


def test_fin_de_semana_no_rompe_y_sin_pendientes_cuenta(tmp_path):
    h = _h(tmp_path, meta=3, fines_libres=True)
    viernes = date.today() - timedelta(days=(date.today().weekday() - 4) % 7 or 7)
    _dia(h, viernes, 3)
    lunes = viernes + timedelta(days=3)
    _dia(h, lunes, 0, pendientes=0)                        # nada pendiente: dia cumplido
    assert h.cumplido(viernes + timedelta(days=1)) is None  # sabado sin datos: neutro
    assert h.racha(lunes) == 2


def test_resumen_y_guardado(tmp_path):
    h = _h(tmp_path, meta=2)
    h.evento("completados")
    h.foto(7, 1, 2)
    h.guardar(forzar=True)
    h2 = _h(tmp_path, meta=2)
    r = h2.resumen()
    assert r["hoy"] == 1 and r["pendientes"] == 7 and r["vencidos"] == 1 and r["meta"] == 2
    assert [m[0] for m in h2.medallas()] == [3, 7, 15, 30, 60, 100]


def test_correos_atendidos_con_fecha(tmp_path, monkeypatch):
    """«Completado hoy» solo debe mostrar los correos atendidos hoy, no los de ayer."""
    import json
    from datetime import date, timedelta
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from enaap.config import dir_datos
    from enaap.core import _Atendidos
    ruta = dir_datos() / "correos_atendidos.json"
    ruta.write_text(json.dumps(["viejo1", "viejo2"]))                  # formato antiguo: solo ids
    a = _Atendidos("correos_atendidos.json")
    assert "viejo1" in a and a.de_hoy() == set()
    ayer = (date.today() - timedelta(days=1)).isoformat()
    a.datos["ayer"] = ayer
    a.add("hoy1")
    assert a.de_hoy() == {"hoy1"}
    v = a.version
    a.discard("viejo2")
    assert a.version == v + 1 and "viejo2" not in a
    b = _Atendidos("correos_atendidos.json")                            # persiste con fechas
    assert b.datos["ayer"] == ayer and b.de_hoy() == {"hoy1"}


def test_reunion_vence_al_terminar():
    from datetime import datetime, timedelta
    from enaap.models import Recordatorio
    ahora = datetime.now()
    r = Recordatorio("Sesión", fecha=(ahora - timedelta(minutes=5)).isoformat(),        # aviso ya paso
                     inicio=(ahora + timedelta(minutes=10)).isoformat(), fin=(ahora + timedelta(hours=1)).isoformat())
    assert r.es_reunion and not r.vencido and r.inicio_dt > ahora
    r.fin = (ahora - timedelta(minutes=1)).isoformat()
    assert r.vencido
    simple = Recordatorio("Llamar", fecha=(ahora - timedelta(minutes=1)).isoformat())
    assert simple.vencido
