from datetime import date, timedelta

from enaap.racha import Historial


def _h(tmp_path, **kw):
    return Historial(tmp_path / "h.json", **kw)


def _dia(h, d, logros, pendientes=5):
    h.dias[d.isoformat()] = {"completados": logros, "correos": 0, "creados": 0,
                             "pendientes": pendientes, "vencidos": 0, "criticos": 0}


def test_racha_y_mejor_racha(tmp_path):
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
