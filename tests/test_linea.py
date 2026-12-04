"""Línea de tiempo: bloques del día, carriles, ajuste de 15 min y permisos de arrastre."""
from datetime import date, datetime, timedelta

from enaap import linea as L
from enaap.models import Recordatorio

DIA = date(2026, 11, 27)
H = lambda h, m=0: datetime(2026, 11, 27, h, m)


def _reu(t, a, b):
    return Recordatorio(titulo=t, fecha=(a - timedelta(minutes=10)).isoformat(), inicio=a.isoformat(), fin=b.isoformat())


def test_bloques_del_dia_y_tipos():
    recs = [_reu("Comité", H(16), H(17)), Recordatorio(titulo="Llamar", fecha=H(11).isoformat()),
            Recordatorio(titulo="Otro día", fecha=(H(11) + timedelta(days=1)).isoformat()),
            Recordatorio(titulo="Sin hora")]
    bl = L.bloques_de(recs, DIA, "yo", H(10))
    assert {(b.titulo, b.tipo) for b in bl} == {("Comité", "reunion"), ("Llamar", "tarea")}
    tarea = next(b for b in bl if b.tipo == "tarea")
    assert tarea.fin - tarea.ini == timedelta(minutes=30)


def test_caso_va_de_creado_a_vence_y_seguimiento_no_ocupa():
    c = Recordatorio(titulo="[NC]", caso={"tipo": "NC", "creado": H(9).isoformat(), "vence": H(11).isoformat()})
    s = Recordatorio(titulo="seg", caso={"seguimiento": True, "creado": H(9).isoformat(), "vence": H(11).isoformat()})
    bl = L.bloques_de([c, s], DIA, "luis", H(10, 45))
    assert len(bl) == 1 and bl[0].tipo == "caso" and bl[0].ini == H(9) and bl[0].fin == H(11)
    assert bl[0].estado in ("rojo", "ambar") and "sin tomar" in bl[0].detalle


def test_carriles_y_filtro():
    bl = L.bloques_de([_reu("A", H(9), H(10)), _reu("B", H(9, 30), H(10, 30)), _reu("C", H(10), H(11))], DIA)
    L.asignar_carriles(bl)
    assert {b.titulo: b.carril for b in bl} == {"A": 0, "B": 1, "C": 0}
    assert L.filtrar(bl + L.bloques_externos([{"titulo": "Ext", "inicio": H(12), "fin": H(13)}], DIA), "reuniones")[-1].externo


def test_ajustar_a_15_y_mover():
    assert L.ajustar(H(10, 7)) == H(10, 0) and L.ajustar(H(10, 8)) == H(10, 15)
    r = _reu("Comité", H(16), H(17))
    assert L.mover_rec(r, H(16, 30)) == 30 and r.inicio_dt == H(16, 30) and r.fin_dt == H(17, 30)


def test_permisos_de_arrastre():
    mio = L.Bloque("1", "t", H(9), H(9, 30), "tarea", duenio="yo")
    ajeno = L.Bloque("2", "t", H(9), H(9, 30), "tarea", duenio="ana")
    ext = L.Bloque("3", "e", H(9), H(10), "evento", duenio="yo")
    caso = L.Bloque("4", "c", H(9), H(11), "caso", duenio="luis")
    otra = L.Fila("rosa", "Rosa")
    assert L.puede_arrastrar(mio, "yo", False, False, "personas")
    assert not L.puede_arrastrar(ajeno, "yo", False, False, "personas")       # agente: solo lo suyo
    assert L.puede_arrastrar(ajeno, "yo", True, False, "personas")            # supervisor
    assert not L.puede_arrastrar(ext, "yo", True, True, "personas")           # externo: nunca
    assert not L.puede_arrastrar(caso, "yo", True, True, "personas")
    assert L.puede_arrastrar(caso, "yo", True, True, "casos") and not L.cambia_hora(caso)
    assert L.puede_soltar_en(caso, otra, "yo", True, True, "casos")
    assert not L.puede_soltar_en(mio, otra, "yo", False, False, "personas")


def test_horas_sin_cobertura():
    cob = [[0] * 24 for _ in range(7)]
    for hh in range(8, 17):
        cob[DIA.weekday()][hh] = 1
    sin = L.horas_sin_cobertura(cob, DIA)
    assert 7 in sin and 8 not in sin and 17 in sin
