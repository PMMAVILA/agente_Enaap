from datetime import date, datetime

from enaap.ui import temas
from enaap.ui.mascota import EnaapRender


def test_automatico_por_fecha():
    a = temas.automatico
    assert a(datetime(2026, 10, 31, 10)) in ("zombi", "bruja")
    assert a(datetime(2026, 12, 24, 10)) in ("santa", "duende", "reno")
    assert a(datetime(2026, 12, 31, 10)) == "anio_nuevo"
    assert a(datetime(2027, 1, 1, 10)) == "anio_nuevo"
    assert a(datetime(2026, 7, 28, 10)) == "peruano"
    assert a(datetime(2026, 2, 14, 10)) == "valentin"
    assert a(datetime(2026, 2, 20, 10)) == "carnaval"
    assert a(datetime(2026, 12, 24, 10), permitidos={"reno"}) == "reno"
    assert a(datetime(2026, 12, 24, 10), permitidos=set()) == ""
    assert a(datetime(2026, 3, 14, 10), cumple="14/03") == "cumple"
    assert a(datetime(2026, 3, 13, 23)) == "pijama"
    assert a(datetime(2026, 3, 13, 10)) == ""


def test_dias_de_pago():
    assert temas.es_dia_pago(date(2026, 3, 15), [15, 30])
    assert temas.es_dia_pago(date(2026, 3, 16), [15, 30])          # el dia siguiente tambien
    assert temas.es_dia_pago(date(2026, 2, 28), [15, 30])          # 30 = fin de mes
    assert temas.es_dia_pago(date(2026, 3, 31), [15, 30])
    assert not temas.es_dia_pago(date(2026, 3, 20), [15, 30])
    assert temas.automatico(datetime(2026, 3, 15, 10), dias_pago=[15]) == "pagado"


def test_todos_los_disfraces_se_dibujan():
    for clave in temas.TEMAS:
        r = EnaapRender(120)
        r.tema = clave
        for estado in ("normal", "feliz", "triste", "dormido", "levantado"):
            r.triste = estado == "triste"
            r.dormido = estado == "dormido"
            r.levantado = estado == "levantado"
            if estado == "feliz":
                r.reaccion("feliz")
            for _ in range(3):
                r.avanzar()
            im = r.frame()
            assert im.size == (120, 120)
