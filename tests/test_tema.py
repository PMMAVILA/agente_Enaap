"""Tema «Cristal oscuro»: la traduccion de colores es segun el uso (fondo, texto, borde) y el claro no cambia."""
import os
import subprocess
import sys

from enaap.ui import tema


def test_claro_no_toca_nada(monkeypatch):
    monkeypatch.setattr(tema, "_ACTUAL", "claro")
    css = "QPushButton { background: #FFFFFF; color: #16301F; border: 1px solid #E3ECE6; }"
    assert tema.traducir(css) == css


def test_cristal_traduce_segun_el_uso(monkeypatch):
    monkeypatch.setattr(tema, "_ACTUAL", "cristal")
    css = tema.traducir("QFrame { background: #FFFFFF; color: #FFFFFF; border: 1px solid #E3ECE6; "
                        "border-radius: 19px; } QLabel { color: #16301F; }")
    assert "background: rgba(255,255,255,0.065)" in css          # el fondo blanco se vuelve vidrio
    assert "color: #FFFFFF" in css                               # el texto blanco sigue blanco
    assert "border: 1px solid rgba(255,255,255,0.11)" in css and "border-radius: 19px" in css
    assert "color: #ECF3EF" in css                               # el texto oscuro se aclara
    html = tema.traducir("<b style='color:#16301F'>Hola</b><span style=\"color:#4A7560\">x</span>")
    assert "#ECF3EF" in html and "#A7BEB1" in html


def test_variantes_cambian_acento_y_vidrio(monkeypatch):
    monkeypatch.setattr(tema, "_ACTUAL", "medianoche")
    css = tema.traducir("QPushButton { background: #0D5A3C; color: #16301F; }")
    assert "#2F5BEA" in css and "#EEF2FF" in css                  # acento azul y texto azulado
    monkeypatch.setattr(tema, "_ACTUAL", "paisaje")
    css = tema.traducir("QFrame { background: #FFFFFF; }")
    assert "rgba(255,255,255,0.16)" in css                        # vidrio mas opaco sobre la foto


import pytest  # noqa: E402


@pytest.mark.parametrize("nombre", ["cristal", "medianoche", "paisaje"])
def test_ventana_principal_arranca_con_cada_tema(nombre):
    codigo = r'''
import os, tempfile; os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import enaap.config as C
C.dir_datos = lambda: tmp
(tmp / "config.json").write_text('{"tema": "TEMA"}')
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon
app = QApplication([])
from enaap.ui import estilo, tema
estilo.aplicar_global(app)
assert tema.es_cristal()
from enaap.config import Config
from enaap.core import Nucleo
from enaap.storage import AlmacenLocal
n = Nucleo(Config(usuario="u", nombre="Ana", perfil="supervisor", carpeta_red=""))
n.agenda.local = AlmacenLocal(tmp / "l.json")
from enaap.ui.panel import Panel
from enaap.ui.cristal import Dock, Medidor
p = Panel(n, QIcon())
p.resize(1280, 780); p.show(); p.refrescar(); app.processEvents()
assert isinstance(p.anillo, Medidor)
if tema.usa_dock():
    assert isinstance(p.lateral, Dock) and p.lateral.botones[0].height() == 42
p.grab()                                     # pinta el fondo (y el vidrio esmerilado en paisaje)
for k in list(p._claves):
    p.ir_a(k); app.processEvents()
print("ok")
'''
    res = subprocess.run([sys.executable, "-c", codigo.replace("TEMA", nombre)], capture_output=True, text=True,
                         timeout=120,
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert res.returncode == 0 and "ok" in res.stdout, res.stderr[-1500:]


def test_ajustes_separa_tema_y_disfraz():
    """El selector de tema de Enaap no es el de disfraces del avatar (antes se pisaban)."""
    codigo = r'''
import os, tempfile; os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import enaap.config as C
C.dir_datos = lambda: tmp
(tmp / "config.json").write_text('{"tema": "auto"}')          # lo que dejaba la version con el error
from PySide6.QtWidgets import QApplication
app = QApplication([])
from enaap.config import Config
cfg = Config.cargar()
assert cfg.tema == "claro"
from enaap.ui.ajustes import PanelAjustes
'''
    import inspect
    from enaap.ui import ajustes
    fuente = inspect.getsource(ajustes)
    assert "self.c_tema_app = QComboBox()" in fuente and fuente.count("self.c_tema = QComboBox()") == 1
    assert '("apariencia", "Apariencia"' in fuente
    res = subprocess.run([sys.executable, "-c", codigo.split("from enaap.ui.ajustes")[0]], capture_output=True,
                         text=True, timeout=60, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert res.returncode == 0, res.stderr[-800:]
