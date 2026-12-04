from datetime import datetime, timedelta

from openpyxl import load_workbook

from enaap import priority
from enaap.config import ASUNTOS_DEFECTO
from enaap.exportar import exportar_correos
from enaap.models import Correo


def test_exportar_excel(tmp_path):
    cs = [Correo(id=str(i), asunto=a, remitente="Ana <ana@x.pe>", cuenta="piero@x.pe",
                 recibido=datetime.now() - timedelta(hours=h), leido=bool(i % 2))
          for i, (a, h) in enumerate([("URGENTE caída", 2), ("Migraciones del mes", 30)])]
    for c in cs:
        priority.evaluar_correo(c, ASUNTOS_DEFECTO)
    ruta = exportar_correos(cs, tmp_path / "salida", {"1"}, "filtro «migra»")
    assert ruta.suffix == ".xlsx"
    ws = load_workbook(ruta).active
    assert "filtro «migra»" in ws["A1"].value
    assert [c.value for c in ws[3]][:3] == ["Prioridad", "Puntaje", "Asunto"]
    filas = [[c.value for c in fila] for fila in ws.iter_rows(min_row=4)]
    assert [f[2] for f in filas] == ["URGENTE caída", "Migraciones del mes"]
    assert filas[1][7] == "atendido" and isinstance(filas[0][5], datetime)
    assert ws.auto_filter.ref.startswith("A3")
