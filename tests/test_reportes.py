"""Reportes del equipo: suma por semana, promedio de cumplimiento y % dentro del plazo por tipo."""
import os
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from enaap import tendencias as TD  # noqa: E402
from enaap.models import Recordatorio  # noqa: E402
from enaap.ui.reportes import agregado, casos_por_tipo  # noqa: E402


def _s(u, vals, cump):
    sem = [{"semana": f"2026-11-{2 + 7 * i:02d}", "completados": v, "cumplimiento": c}
           for i, (v, c) in enumerate(zip(vals, cump))]
    return TD.Serie(u, u.title(), False, sem)


def test_suma_del_equipo_y_promedio_de_cumplimiento():
    ss = [_s("ana", [10, 20], [80, 100]), _s("luis", [5, 5], [60, 40])]
    vals, et = agregado(ss, "completados")
    assert vals == [15, 25] and et == ["02/11", "09/11"]
    assert agregado(ss, "cumplimiento")[0] == [70, 70]
    assert agregado(ss, "completados", "luis")[0] == [5, 5]


def test_casos_por_tipo():
    ahora = datetime.now()
    recs = []
    for i, (tipo, ok) in enumerate([("NC", True), ("NC", False), ("OCC", True)]):
        r = Recordatorio(titulo=f"c{i}", caso={"tipo": tipo, "creado": (ahora - timedelta(days=2)).isoformat(),
                                               "vence": (ahora - timedelta(days=1)).isoformat(),
                                               "cerrado": (ahora - timedelta(days=1, hours=1)).isoformat(),
                                               "a_tiempo": ok})
        r.estado = "hecho"
        recs.append(r)
    filas = dict((t, (p, d)) for t, p, d in casos_por_tipo(recs, ahora - timedelta(weeks=8)))
    assert filas["NC"] == (50, "(1/2)") and filas["OCC"] == (100, "(1/1)")
