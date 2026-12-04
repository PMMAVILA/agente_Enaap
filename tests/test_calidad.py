"""Controles automaticos contra dos clases de error que ya llegaron a una version compilada:
  * un nombre sin definir (p. ej. «name 'Path' is not defined» al instalar el complemento);
  * un mismo control de pantalla declarado dos veces en una clase (el selector de temas pisaba al de
    disfraces del avatar y los temas no se podian elegir)."""
import collections
import glob
import io
import os
import re

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTROLES = ("QComboBox", "QLineEdit", "QCheckBox", "QPushButton", "QLabel", "QSpinBox", "QDoubleSpinBox",
             "QListWidget", "QTableWidget", "QGroupBox", "QFrame", "QTextEdit", "QPlainTextEdit", "QRadioButton",
             "QDateTimeEdit", "QDateEdit", "QTimeEdit", "QSlider", "QTabWidget", "QStackedWidget", "_boton")


def test_sin_nombres_sin_definir():
    pyflakes = pytest.importorskip("pyflakes")
    from pyflakes import api, messages, reporter
    malos = []

    class R(reporter.Reporter):
        def __init__(self):
            super().__init__(io.StringIO(), io.StringIO())

        def flake(self, m):
            if isinstance(m, (messages.UndefinedName, messages.UndefinedLocal, messages.UndefinedExport)):
                malos.append(str(m))
    assert pyflakes
    for f in glob.glob(os.path.join(RAIZ, "enaap", "**", "*.py"), recursive=True):
        api.checkPath(f, R())
    assert not malos, "\n".join(malos)


def test_ningun_control_se_declara_dos_veces_en_una_pantalla():
    repetidos = []
    patron = re.compile(r"self\.(\w+)\s*=\s*(" + "|".join(CONTROLES) + r")\(")
    for f in glob.glob(os.path.join(RAIZ, "enaap", "ui", "*.py")):
        texto = open(f, encoding="utf-8").read()
        for clase in re.split(r"\nclass ", texto)[1:]:
            nombre = re.split(r"[(:]", clase, maxsplit=1)[0]
            vistos = collections.Counter(m.group(1) for m in patron.finditer(clase))
            repetidos += [f"{os.path.basename(f)} · {nombre}.{k} ({n} veces)" for k, n in vistos.items() if n > 1]
    assert not repetidos, "Controles declarados dos veces (uno pisa al otro):\n" + "\n".join(repetidos)
