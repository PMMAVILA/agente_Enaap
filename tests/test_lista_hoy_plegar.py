"""Hoy: las secciones (tareas, correos…) se pueden contraer y se recuerdan al refrescar."""
import os
import subprocess
import sys

CODIGO = r'''
import os; os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication
app = QApplication([])
from enaap.ui.lista_hoy import ROL, ListaHoy

def vis(l):
    return [(l.item(i).data(ROL) or {}).get("titulo") for i in range(l.count()) if not l.item(i).isHidden()]

l = ListaHoy()
secs = [("Tareas y reuniones", [{"tipo": "rec", "id": 1, "titulo": "A"}], ""),
        ("Correos por atender", [{"tipo": "correo", "id": 2, "titulo": "B"}], "")]
l.poner(secs)
avisos = []
l.plegado.connect(lambda t, p: avisos.append((t, p)))
l.plegar("Tareas y reuniones")
assert vis(l) == ["Tareas y reuniones", "Correos por atender", "B"], vis(l)
assert avisos == [("Tareas y reuniones", True)]
l.poner(secs)
assert vis(l) == ["Tareas y reuniones", "Correos por atender", "B"], vis(l)
l.plegar("Tareas y reuniones")
assert vis(l) == ["Tareas y reuniones", "A", "Correos por atender", "B"], vis(l)
assert l.plegadas == set()
print("ok")
'''


def test_plegar_y_recordar_secciones():
    res = subprocess.run([sys.executable, "-c", CODIGO], capture_output=True, text=True, timeout=60,
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert res.returncode == 0 and "ok" in res.stdout, res.stderr[-600:]
