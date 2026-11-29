"""«Lo siguiente»: que va primero y como se cuenta el tiempo."""
from datetime import datetime, timedelta

from enaap import siguiente as S
from enaap.models import Recordatorio

AHORA = datetime(2026, 11, 27, 10, 0)


def _reunion(titulo, ini_min, dur=60):
    ini = AHORA + timedelta(minutes=ini_min)
    return Recordatorio(titulo=titulo, fecha=(ini - timedelta(minutes=10)).isoformat(), inicio=ini.isoformat(),
                        fin=(ini + timedelta(minutes=dur)).isoformat())


def test_lo_mas_proximo_va_primero_y_despues_ordenado():
    recs = [_reunion("Comité", 90), _reunion("Daily", 30),
            Recordatorio(titulo="Llamar a Juan", fecha=(AHORA + timedelta(hours=3)).isoformat())]
    p, desp = S.ordenar(S.items(recs, [], AHORA), AHORA)
    assert p.titulo == "Daily" and S.cuenta(p, AHORA) == "En 30 min"
    assert [x.titulo for x in desp] == ["Comité", "Llamar a Juan"]


def test_reunion_en_curso_gana_a_la_siguiente():
    recs = [_reunion("En curso", -20, 60), _reunion("Luego", 15)]
    p, _ = S.ordenar(S.items(recs, [], AHORA), AHORA)
    assert p.titulo == "En curso" and p.en_curso and S.cuenta(p, AHORA) == "Ahora · termina 10:40"


def test_caso_por_vencer_pasa_delante_de_la_reunion():
    c = Recordatorio(titulo="[NC] Cobro doble", caso={"tipo": "NC", "cliente": "Huamán",
                                                      "creado": (AHORA - timedelta(minutes=100)).isoformat(),
                                                      "vence": (AHORA + timedelta(minutes=20)).isoformat()})
    p, desp = S.ordenar(S.items([_reunion("Comité", 10), c], [], AHORA), AHORA)
    assert p.tipo == "caso" and p.urgente and S.cuenta(p, AHORA) == "Vence en 20 min"
    assert "sin tomar" in p.detalle and desp[0].titulo == "Comité"


def test_evento_externo_no_se_mueve_y_mover_corre_todo():
    ev = {"titulo": "Revisión con TI", "inicio": AHORA + timedelta(minutes=45),
          "fin": AHORA + timedelta(minutes=75), "fuente": "outlook"}
    p, _ = S.ordenar(S.items([], [ev], AHORA), AHORA)
    assert p.tipo == "evento" and not p.movible
    r = _reunion("Comité", 60)
    S.mover(r, 15)
    assert r.inicio_dt == AHORA + timedelta(minutes=75) and r.fin_dt == AHORA + timedelta(minutes=135)


def test_sin_nada_y_tareas_hechas_no_aparecen():
    r = Recordatorio(titulo="Hecha", fecha=(AHORA + timedelta(hours=1)).isoformat())
    r.estado = "hecho"
    assert S.ordenar(S.items([r], [], AHORA), AHORA) == (None, [])


def test_eje_de_los_graficos_usa_numeros_redondos():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from enaap.ui.graficos import tope_bonito
    assert tope_bonito(71 * 1.05) == (80, 20)
    assert tope_bonito(7) == (8, 2)
    assert tope_bonito(0) == (4.0, 1.0)
    assert tope_bonito(230) == (250, 62.5) or tope_bonito(230)[0] >= 230
