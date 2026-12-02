"""
Temas de Enaap: «claro» (jade, el de siempre) y «cristal» (oscuro, paneles translucidos sobre un fondo
desenfocado, con el jade como acento).

El tema cristal no reescribe cada ventana: traduce al vuelo los colores del tema claro segun su uso
(fondo, texto o borde) cada vez que una ventana define su estilo, su texto con formato o un color de
dibujo. Asi TODAS las ventanas cambian por igual, sin diferencias. Se elige en Configuracion y se aplica
al iniciar Enaap.
"""

from __future__ import annotations

import json
import re

TEMAS = {"claro": "Claro (jade)", "cristal": "Cristal oscuro"}
_ACTUAL = "claro"


def actual() -> str:
    return _ACTUAL


def es_cristal() -> bool:
    return _ACTUAL == "cristal"


def leer_preferencia() -> str:
    """El tema guardado en la configuracion (se lee antes de crear cualquier ventana)."""
    try:
        from ..config import Config
        t = json.loads(Config.ruta().read_text(encoding="utf-8")).get("tema", "claro")
    except Exception:
        return "claro"
    return t if t in TEMAS else "claro"


# --------------------------------------------------------------------------- paleta cristal
CRISTAL = {
    "fondo": "#0C1512",
    "texto": "#ECF3EF",
    "texto_dim": "#A7BEB1",
    "texto_suave": "#8FA89A",
    "acento": "#2FB57C",          # jade luminoso
    "acento_fuerte": "#1E9E6A",
    "acento_claro": "#6FDDA8",
    "vidrio": "rgba(255,255,255,0.065)",
    "vidrio_hover": "rgba(255,255,255,0.11)",
    "borde": "rgba(255,255,255,0.11)",
}

# fondos claros -> vidrio; los avisos de color quedan como un tinte translucido
FONDO = {
    "#FFFFFF": "rgba(255,255,255,0.065)", "#F4F8F5": "rgba(255,255,255,0.045)", "#FAFCFB": "rgba(255,255,255,0.03)",
    "#EDF3EE": "rgba(255,255,255,0.09)", "#E4EEE6": "rgba(255,255,255,0.12)", "#E3ECE6": "rgba(255,255,255,0.10)",
    "#E3EEE6": "rgba(255,255,255,0.10)", "#E3F1E8": "rgba(47,181,124,0.20)", "#DCEEE3": "rgba(47,181,124,0.24)",
    "#D4EBDD": "rgba(47,181,124,0.28)", "#EAF6EF": "rgba(47,181,124,0.16)", "#CFDDD4": "rgba(255,255,255,0.18)",
    "#B8CEC0": "rgba(255,255,255,0.24)", "#9FB3A6": "rgba(255,255,255,0.30)", "#DCE7DE": "rgba(255,255,255,0.12)",
    "#FBF0DA": "rgba(243,181,98,0.18)", "#FDF1E4": "rgba(243,181,98,0.16)", "#FBE7E5": "rgba(255,138,128,0.18)",
    "#E6EEF7": "rgba(141,190,240,0.18)", "#EFE8FB": "rgba(201,179,245,0.18)",
    "#0D5A3C": "#1E9E6A", "#188A5C": "#2FB57C", "#0A4A31": "#17865A", "#12704A": "#22A571",
    "#16301F": "rgba(8,16,13,0.94)", "#A93A34": "#E0574D",
}
TEXTO = {
    "#16301F": "#ECF3EF", "#4A7560": "#A7BEB1", "#3D5F4C": "#C3D6CB", "#0D5A3C": "#6FDDA8", "#188A5C": "#5FD3A0",
    "#12704A": "#6FDDA8", "#6B8577": "#8FA89A", "#6B8A78": "#8FA89A", "#5C8B71": "#8FB8A2", "#5C7A69": "#8FA89A",
    "#8AA898": "#7F988B", "#7C9A88": "#8FA89A", "#B8CEC0": "#6E8579", "#B9C9BE": "#6E8579", "#C0433C": "#FF8A80",
    "#9E2F29": "#FF9A90", "#C6821E": "#F3B562", "#7A5010": "#F7D08A", "#3E7CB1": "#8DBEF0", "#2B5F8C": "#A9CFF5",
    "#4B2E8C": "#C9B3F5", "#7A4FC9": "#C9B3F5", "#A8780F": "#F3C462",
}
BORDE = {
    "#E3ECE6": "rgba(255,255,255,0.11)", "#DCE7DE": "rgba(255,255,255,0.11)", "#EDF3EE": "rgba(255,255,255,0.08)",
    "#CFE6D7": "rgba(255,255,255,0.12)", "#B8D6C4": "rgba(255,255,255,0.22)", "#B8CEC0": "rgba(255,255,255,0.24)",
    "#9FB3A6": "rgba(255,255,255,0.28)", "#C7D6CB": "rgba(255,255,255,0.16)", "#FFFFFF": "#14201B",
    "#0D5A3C": "#1E9E6A", "#188A5C": "#2FB57C",
}
# colores de dibujo (QColor): textos oscuros -> claros; rellenos claros -> vidrio (#AARRGGBB)
DIBUJO = {
    "#16301F": "#ECF3EF", "#4A7560": "#A7BEB1", "#3D5F4C": "#C3D6CB", "#5C7A69": "#8FA89A", "#6B8A78": "#8FA89A",
    "#6B8577": "#8FA89A", "#7C9A88": "#8FA89A", "#8AA597": "#7F988B", "#0D5A3C": "#6FDDA8",
    "#EDF3EE": "#1FFFFFFF", "#F4F8F5": "#14FFFFFF", "#E3ECE6": "#1CFFFFFF", "#DCE7DE": "#1CFFFFFF",
    "#E3F1E8": "#3D2FB57C", "#EAF6EF": "#2E2FB57C", "#C9D6CE": "#33FFFFFF", "#B8CEC0": "#44FFFFFF",
    "#C0433C": "#FF8A80", "#188A5C": "#2FB57C",
    "#FBF0DA": "#38F3B562", "#FBE7E5": "#38FF8A80", "#E6EEF7": "#388DBEF0", "#FDF1E4": "#30F3B562",
    "#CFDDD4": "#40FFFFFF", "#9FB3A6": "#55FFFFFF", "#E3EEE6": "#1CFFFFFF",
    "#DCEEE3": "#3D2FB57C", "#EFE8FB": "#38C9B3F5",
    "#9E2F29": "#FFB3AB", "#7A5010": "#F7D08A", "#12704A": "#8FE8BE", "#2B5F8C": "#A9CFF5", "#4B2E8C": "#D6C6FA",
}

_HEX = r"#[0-9A-Fa-f]{6}\b"
_PROP = re.compile(r"(?P<prop>(?:selection-|alternate-)?background(?:-color)?|(?<![-\w])color|border(?:-[a-z]+)*"
                   r"|gridline-color|outline)(?P<sep>\s*:\s*)(?P<val>[^;\"'{}<>]*)", re.I)


def _cambiar(val: str, mapa: dict) -> str:
    return re.sub(_HEX, lambda m: mapa.get(m.group(0).upper(), m.group(0)), val)


def traducir(css: str) -> str:
    """Traduce un estilo (QSS o el `style=` de un texto con formato) del tema claro al cristal."""
    if not css or not es_cristal() or "#" not in css:
        return css

    def uno(m):
        p = m.group("prop").lower()
        mapa = FONDO if "background" in p else TEXTO if p.endswith("color") and "border" not in p else BORDE
        if p in ("gridline-color", "outline"):
            mapa = BORDE
        return m.group("prop") + m.group("sep") + _cambiar(m.group("val"), mapa)
    css = _PROP.sub(uno, css)
    # <font color="#..."> de los textos con formato
    return re.sub(r"(color\s*=\s*[\"'])(" + _HEX[:-2] + r")", lambda m: m.group(1) + TEXTO.get(m.group(2).upper(),
                                                                                         m.group(2)), css)


# --------------------------------------------------------------------------- instalar
def instalar(nombre: str) -> None:
    """Fija el tema. Con «cristal» engancha la traduccion de colores en Qt (una sola vez)."""
    global _ACTUAL
    _ACTUAL = nombre if nombre in TEMAS else "claro"
    if not es_cristal() or getattr(instalar, "_hecho", False):
        return
    instalar._hecho = True
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QLabel, QWidget

    o_css = QWidget.setStyleSheet

    from .estilo import QSS as _BASE

    def set_css(self, css):
        if isinstance(css, str):
            if css == _BASE:                         # hoja completa de una ventana: + ajustes del cristal
                css = css + QSS_CRISTAL
            css = traducir(css)
        return o_css(self, css)
    QWidget.setStyleSheet = set_css

    o_txt = QLabel.setText

    def set_txt(self, t):
        return o_txt(self, traducir(t) if isinstance(t, str) and "<" in t else t)
    QLabel.setText = set_txt

    o_init = QLabel.__init__

    def init(self, *a, **k):
        if a and isinstance(a[0], str) and "<" in a[0]:
            a = (traducir(a[0]),) + a[1:]
        o_init(self, *a, **k)
    QLabel.__init__ = init

    # paleta oscura para lo que Qt dibuja por su cuenta (cabecera del calendario, esquinas, menus nativos)
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is not None:
        pal = app.palette()
        for rol, color in ((QPalette.Window, "#0F1A16"), (QPalette.Base, "#142019"), (QPalette.AlternateBase, "#18261F"),
                           (QPalette.Button, "#18261F"), (QPalette.WindowText, "#ECF3EF"), (QPalette.Text, "#ECF3EF"),
                           (QPalette.ButtonText, "#ECF3EF"), (QPalette.ToolTipBase, "#0A120F"),
                           (QPalette.ToolTipText, "#ECF3EF"), (QPalette.Highlight, "#1E9E6A"),
                           (QPalette.HighlightedText, "#FFFFFF"), (QPalette.PlaceholderText, "#7F988B")):
            pal.setColor(rol, QColor(color))
        app.setPalette(pal)

    o_col = QColor.__init__

    def col(self, *a):
        if len(a) == 1 and isinstance(a[0], str):
            a = (DIBUJO.get(a[0].upper(), a[0]),)
        o_col(self, *a)
    QColor.__init__ = col


# --------------------------------------------------------------------------- fondo desenfocado
def pintar_fondo(p, rect) -> None:
    """Fondo «foto desenfocada»: base oscura con manchas de luz jade, petróleo y ámbar muy difusas."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QLinearGradient, QRadialGradient
    w, h = rect.width(), rect.height()
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor(18, 30, 26))
    g.setColorAt(0.55, QColor(12, 21, 18))
    g.setColorAt(1, QColor(20, 18, 16))
    p.fillRect(rect, g)
    for cx, cy, r, (cr, cg, cb, ca) in ((0.12, 0.10, 0.55, (34, 140, 96, 95)), (0.88, 0.18, 0.45, (20, 92, 104, 80)),
                                        (0.70, 0.95, 0.60, (120, 86, 44, 60)), (0.05, 0.85, 0.40, (30, 110, 80, 55)),
                                        (0.45, 0.45, 0.35, (60, 70, 66, 40))):
        rg = QRadialGradient(QPointF(cx * w, cy * h), r * max(w, h))
        rg.setColorAt(0, QColor(cr, cg, cb, ca))
        rg.setColorAt(1, QColor(cr, cg, cb, 0))
        p.fillRect(rect, rg)


QSS_CRISTAL = """
QWidget#panel { background: transparent; }
QDialog, QMessageBox, QInputDialog { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #15241F,
    stop:0.6 #0F1A16, stop:1 #17140F); }
QScrollArea, QScrollArea > QWidget > QWidget, QStackedWidget { background: transparent; }
QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2FB57C, stop:1 #1E9E6A); color: #FFFFFF; }
QPushButton:hover { background: #3CC78B; }
QPushButton:pressed { background: #17865A; }
QPushButton[secundario="true"] { background: rgba(255,255,255,0.07); color: #ECF3EF;
    border: 1px solid rgba(255,255,255,0.12); }
QPushButton[secundario="true"]:hover { background: rgba(255,255,255,0.13); border-color: rgba(111,221,168,0.6); }
QPushButton:disabled { background: rgba(255,255,255,0.05); color: #6E8579; }
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QDateTimeEdit, QSpinBox, QTimeEdit, QDateEdit {
    background: rgba(0,0,0,0.28); color: #ECF3EF; border: 1px solid rgba(255,255,255,0.10); }
QComboBox QAbstractItemView, QMenu { background: #18261F; color: #ECF3EF; border: 1px solid rgba(255,255,255,0.12); }
QToolTip { background: #0A120F; color: #ECF3EF; border: 1px solid rgba(255,255,255,0.12); }
QHeaderView::section { background: transparent; color: #A7BEB1; }
QTableCornerButton::section { background: transparent; }
QCalendarWidget QWidget#qt_calendar_navigationbar { background: transparent; }
QCalendarWidget QAbstractItemView:enabled { background: #142019; color: #ECF3EF; selection-background-color: #1E9E6A; }
QCalendarWidget QWidget { alternate-background-color: #18261F; }
QCheckBox::indicator, QRadioButton::indicator, QGroupBox::indicator, QAbstractItemView::indicator {
    background: rgba(0,0,0,0.25); border-color: rgba(255,255,255,0.28); }
QCheckBox::indicator:checked, QGroupBox::indicator:checked, QAbstractItemView::indicator:checked {
    background: #1E9E6A; border-color: #1E9E6A; }
QRadioButton::indicator:checked { border-color: #1E9E6A; background: #FFFFFF; }
QGroupBox { background: rgba(255,255,255,0.055); border: 1px solid rgba(255,255,255,0.10); }
QGroupBox::title { color: #6FDDA8; }
QLabel { background: transparent; }
"""
