from datetime import datetime

from enaap.lenguaje import interpretar

AHORA = datetime(2026, 11, 20, 11, 0)       # viernes 11:00


def test_manana_con_hora():
    i = interpretar("Llamar a Juan mañana 10am", AHORA)
    assert i.titulo == "Llamar a Juan" and i.fecha == datetime(2026, 11, 21, 10, 0) and i.con_hora


def test_reunion_dia_de_semana():
    i = interpretar("Reunión con TI el jueves a las 15:30", AHORA)
    assert i.es_reunion and i.fecha == datetime(2026, 11, 26, 15, 30) and i.titulo == "Reunión con TI"


def test_en_horas_y_urgente():
    i = interpretar("Enviar informe en 2 horas urgente", AHORA)
    assert i.prioridad == "critica" and i.fecha == datetime(2026, 11, 20, 13, 0) and i.titulo == "Enviar informe"


def test_hoy_sin_hora_y_texto_simple():
    i = interpretar("Revisar contrato hoy", AHORA)
    assert i.fecha.date() == AHORA.date() and not i.con_hora and i.titulo == "Revisar contrato"
    s = interpretar("Comprar tóner", AHORA)
    assert s.fecha is None and s.titulo == "Comprar tóner" and s.descripcion == ""


def test_a_las_3_es_de_la_tarde_y_hora_pasada_va_a_manana():
    assert interpretar("Llamar a proveedor a las 3", AHORA).fecha == datetime(2026, 11, 20, 15, 0)
    assert interpretar("Pausa activa 10:00", AHORA).fecha == datetime(2026, 11, 21, 10, 0)
    assert interpretar("Correo a RRHH a las 9 de la noche", AHORA).fecha == datetime(2026, 11, 20, 21, 0)
