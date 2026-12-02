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


def test_medianoche_no_deja_verdes_sin_traducir():
    """Todo verde de la interfaz tiene su equivalente azul en «Medianoche azul» (si no, botones o tarjetas
    quedan verdes sobre azul y pierden contraste). Si agregas un verde nuevo, agrégalo a VARIANTES."""
    import colorsys
    import glob
    import re
    from enaap.ui import tema as T
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    azul = {k.upper() for k in T.VARIANTES["medianoche"]}
    faltan = set()
    for f in glob.glob(os.path.join(raiz, "enaap", "ui", "*.py")) + [os.path.join(raiz, "enaap", "app.py")]:
        for h in set(x.upper() for x in re.findall(r"#[0-9A-Fa-f]{6}\b", open(f, encoding="utf-8").read())):
            r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
            tono, _l, sat = colorsys.rgb_to_hls(r, g, b)
            if not (0.30 < tono < 0.50 and sat > 0.25):
                continue                                        # no es verde
            destino = T.FONDO.get(h) or T.TEXTO.get(h) or T.BORDE.get(h) or T.DIBUJO.get(h)
            if h in azul or (destino and (destino.upper() in azul or "47,181,124" in destino
                                          or "16,13" in destino or not re.search("#[0-9A-F]{6}", destino.upper()))):
                continue
            if h in ("#16301F",):                               # tinta oscura: se vuelve texto claro
                continue
            faltan.add(h)
    assert not faltan, f"Verdes sin equivalente azul: {sorted(faltan)}"


def test_botones_desactivados_se_leen_en_temas_oscuros():
    from enaap.ui import tema as T
    assert "QPushButton:disabled { background: rgba(255,255,255,0.08); color: #9DB0A5; }" in T.QSS_CRISTAL


@pytest.mark.parametrize("integrada", [True, False])
def test_ventana_integrada_sin_barra_de_windows(integrada):
    codigo = r'''
import os, tempfile, json; os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import enaap.config as C
C.dir_datos = lambda: tmp
(tmp / "config.json").write_text(json.dumps({"tema": "medianoche", "ventana_integrada": INTEGRADA}))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon, QMouseEvent
from PySide6.QtCore import Qt, QPointF, QEvent
app = QApplication([])
from enaap.ui import estilo, marco
estilo.aplicar_global(app)
from enaap.config import Config
from enaap.core import Nucleo
from enaap.storage import AlmacenLocal
cfg = Config.cargar()
n = Nucleo(cfg)
n.agenda.local = AlmacenLocal(tmp / "l.json")
from enaap.ui.panel import Panel
p = Panel(n, QIcon())
p.resize(1200, 760); p.show(); app.processEvents()
if INTEGRADA:
    assert p.marco is not None and marco.APLICADA
    assert p.windowFlags() & Qt.FramelessWindowHint
    assert p.marco.botones.isVisible()
    antes = p.geometry()
    p.marco.alternar_maximizado(); app.processEvents()
    assert p.marco.maximizado and p.layout().contentsMargins().left() == 0
    p.marco.alternar_maximizado(); app.processEvents()
    assert not p.marco.maximizado and p.geometry() == antes
    # eventos de mouse sinteticos en borde y cabecera: no deben fallar
    for obj, pos in ((p, QPointF(2, 300)), (p, QPointF(600, 2)), (p.marco.cabeceras[0], QPointF(300, 10))):
        for tipo in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            ev = QMouseEvent(tipo, pos, obj.mapToGlobal(pos), Qt.LeftButton,
                             Qt.NoButton if tipo == QEvent.MouseMove else Qt.LeftButton, Qt.NoModifier)
            p.marco.eventFilter(obj, ev)
    app.processEvents()
else:
    assert p.marco is None and not marco.APLICADA
    assert not (p.windowFlags() & Qt.FramelessWindowHint)
from enaap.ui.marco import tenir_barra
tenir_barra(p)                                   # fuera de Windows no hace nada (y nunca falla)
print("ok")
'''
    res = subprocess.run([sys.executable, "-c", codigo.replace("INTEGRADA", str(integrada))], capture_output=True,
                         text=True, timeout=120, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert res.returncode == 0 and "ok" in res.stdout, res.stderr[-1500:]
