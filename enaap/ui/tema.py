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

TEMAS = {"claro": "Claro (jade)", "cristal": "Cristal oscuro", "medianoche": "Medianoche azul",
         "paisaje": "Vidrio sobre paisaje"}
_ACTUAL = "claro"
IMAGEN = ""                    # fondo propio para «Vidrio sobre paisaje» (vacio: el paisaje de Enaap)


def actual() -> str:
    return _ACTUAL


def es_cristal() -> bool:
    """Cualquier tema de vidrio (oscuro y translucido): todos comparten la traduccion de colores."""
    return _ACTUAL != "claro"


def usa_dock() -> bool:
    """Menu vertical flotante a la izquierda (cristal y medianoche); paisaje lleva el menu arriba."""
    return _ACTUAL in ("cristal", "medianoche")


def leer_preferencia() -> str:
    """El tema guardado en la configuracion (se lee antes de crear cualquier ventana)."""
    global IMAGEN
    try:
        from ..config import Config
        d = json.loads(Config.ruta().read_text(encoding="utf-8"))
    except Exception:
        return "claro"
    IMAGEN = d.get("fondo_imagen", "") or ""
    t = d.get("tema", "claro")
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

# variantes del vidrio: cambian el acento y los neutros del cristal por los de cada tema
VARIANTES = {
    "medianoche": {      # azul medianoche: acento azul electrico, neutros azul marino
        "#1E9E6A": "#2F5BEA", "#2FB57C": "#3B6CF6", "#17865A": "#2449C9", "#22A571": "#3561F0",
        "#3CC78B": "#5B84FF", "#6FDDA8": "#8FB0FF", "#5FD3A0": "#7FA2FF", "#8FE8BE": "#B5C9FF",
        "rgba(47,181,124,": "rgba(59,108,246,", "rgba(111,221,168,": "rgba(143,176,255,",
        "#3D2FB57C": "#3D3B6CF6", "#2E2FB57C": "#2E3B6CF6",
        "#0F1A16": "#0A1129", "#142019": "#0D1531", "#18261F": "#111B3D", "#15241F": "#0E1838",
        "#17140F": "#070B1C", "#0A120F": "#050816", "#14201B": "#0B1229", "#13201A": "#0B1229",
        "#0E1814": "#0A1129", "rgba(8,16,13,": "rgba(6,10,28,",
        "#ECF3EF": "#EEF2FF", "#A7BEB1": "#A9B4D6", "#8FA89A": "#8C97BE", "#C3D6CB": "#C5CDEB",
        "#7F988B": "#7C88B0", "#6E8579": "#66729A", "#9DB0A5": "#A3AED2",
        # verdes de tarjetas destacadas, «Lo siguiente», degradados y textos sobre verde
        "#BFE3CF": "#C2CEF5", "#7FE0B0": "#8FB0FF", "#D4F0E0": "#D3DCFA", "#2FA876": "#3B6CF6",
        "#7FBF9E": "#8FA6E8", "#14704B": "#2449C9", "#0B4D33": "#16308F", "#13704B": "#2449C9",
        "#A9D4BC": "#AFC0EE", "#9BE3BF": "#A8BEFF", "#1E9A68": "#2F5BEA", "#2F9C95": "#3A72D8",
        "#122019": "#0A1129", "#0C1512": "#070B1C", "rgb(13,90,60)": "rgb(36,73,201)",
        "rgb(214,245,228)": "rgb(220,229,255)", "#38FFFFFF": "#38FFFFFF",
    },
    "paisaje": {         # vidrio esmerilado claro sobre una foto: mas opaco y neutros calidos
        "rgba(255,255,255,0.065)": "rgba(255,255,255,0.16)", "rgba(255,255,255,0.045)": "rgba(255,255,255,0.10)",
        "rgba(255,255,255,0.09)": "rgba(255,255,255,0.18)", "rgba(255,255,255,0.10)": "rgba(255,255,255,0.20)",
        "rgba(255,255,255,0.11)": "rgba(255,255,255,0.24)", "rgba(255,255,255,0.12)": "rgba(255,255,255,0.24)",
        "rgba(255,255,255,0.07)": "rgba(255,255,255,0.16)", "rgba(0,0,0,0.28)": "rgba(20,16,12,0.30)",
        "#0F1A16": "#24211E", "#142019": "#2A2724", "#18261F": "#312D29", "#15241F": "#3A342E",
        "#17140F": "#1E1B18", "#0A120F": "#1A1816", "#14201B": "#2A2622", "#13201A": "#2A2622",
        "#0E1814": "#2A2622", "rgba(8,16,13,": "rgba(30,26,22,",
        "#A7BEB1": "#E6E0D8", "#8FA89A": "#D3CBC1", "#7F988B": "#C2B9AE", "#6E8579": "#ABA195",
    },
}
_RE_VAR: dict = {}


def variante(texto: str) -> str:
    """Pasa un estilo (ya en cristal) a la variante del tema elegido."""
    mapa = VARIANTES.get(_ACTUAL)
    if not mapa or not texto:
        return texto
    if _ACTUAL not in _RE_VAR:
        claves = sorted(mapa, key=len, reverse=True)
        _RE_VAR[_ACTUAL] = (re.compile("|".join(re.escape(k) for k in claves), re.I),
                            {k.upper(): v for k, v in mapa.items()})
    rx, m = _RE_VAR[_ACTUAL]
    return rx.sub(lambda x: m.get(x.group(0).upper(), x.group(0)), texto)


def color(hex_cristal: str) -> str:
    """Un color del cristal en la variante del tema (para dibujar)."""
    return variante(hex_cristal)


_HEX = r"#[0-9A-Fa-f]{6}\b"
_PROP = re.compile(r"(?P<prop>(?:selection-|alternate-)?background(?:-color)?|(?<![-\w])color|border(?:-[a-z]+)*"
                   r"|gridline-color|outline)(?P<sep>\s*:\s*)(?P<val>[^;\"'{}<>]*)", re.I)


def _cambiar(val: str, mapa: dict) -> str:
    return re.sub(_HEX, lambda m: mapa.get(m.group(0).upper(), m.group(0)), val)


def traducir(css: str) -> str:
    """Traduce un estilo (QSS o el `style=` de un texto con formato) del tema claro al cristal."""
    if not css or not es_cristal():
        return css
    if "#" not in css:
        return variante(css)

    def uno(m):
        p = m.group("prop").lower()
        mapa = FONDO if "background" in p else TEXTO if p.endswith("color") and "border" not in p else BORDE
        if p in ("gridline-color", "outline"):
            mapa = BORDE
        return m.group("prop") + m.group("sep") + _cambiar(m.group("val"), mapa)
    css = _PROP.sub(uno, css)
    # <font color="#..."> de los textos con formato
    css = re.sub(r"(color\s*=\s*[\"'])(" + _HEX[:-2] + r")", lambda m: m.group(1) + TEXTO.get(m.group(2).upper(),
                                                                                        m.group(2)), css)
    return variante(css)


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
            pal.setColor(rol, QColor(variante(color)))
        app.setPalette(pal)

    o_col = QColor.__init__

    def col(self, *a):
        if len(a) == 1 and isinstance(a[0], str):
            a = (variante(DIBUJO.get(a[0].upper(), a[0])),)
        o_col(self, *a)
    QColor.__init__ = col


# --------------------------------------------------------------------------- fondos
_CACHE: dict = {}


def pintar_fondo(p, rect) -> None:
    """Pinta el fondo de la ventana principal segun el tema (cacheado por tamaño)."""
    clave = (_ACTUAL, rect.width(), rect.height(), IMAGEN)
    px = _CACHE.get(clave)
    if px is None:
        for k in [k for k in _CACHE if k[-4:] != clave]:     # otro tamaño u otro tema: se descarta
            _CACHE.pop(k, None)
        from PySide6.QtGui import QPainter, QPixmap
        px = QPixmap(rect.size())
        q = QPainter(px)
        q.setRenderHint(QPainter.Antialiasing)
        {"medianoche": _fondo_medianoche, "paisaje": _fondo_paisaje}.get(_ACTUAL, _fondo_cristal)(q, px.rect())
        q.end()
        _CACHE[clave] = px
    p.drawPixmap(rect.topLeft(), px)


def fondo_esmerilado(rect):
    """El mismo fondo, desenfocado: lo que se ve «a traves» de un panel de vidrio esmerilado."""
    clave = ("esm", _ACTUAL, rect.width(), rect.height(), IMAGEN)
    px = _CACHE.get(clave)
    if px is None:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QPainter, QPixmap
        base = QPixmap(rect.size())
        q = QPainter(base)
        pintar_fondo(q, base.rect())
        q.end()
        chica = base.scaled(max(1, rect.width() // 14), max(1, rect.height() // 14), Qt.IgnoreAspectRatio,
                            Qt.SmoothTransformation)
        chica = chica.scaled(max(1, rect.width() // 5), max(1, rect.height() // 5), Qt.IgnoreAspectRatio,
                             Qt.SmoothTransformation)
        px = chica.scaled(rect.width(), rect.height(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        q = QPainter(px)
        q.fillRect(px.rect(), QColor(255, 255, 255, 18))
        q.end()
        _CACHE[clave] = px
    return px


def _manchas(p, rect, base, manchas) -> None:
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QLinearGradient, QRadialGradient
    w, h = rect.width(), rect.height()
    g = QLinearGradient(0, 0, w, h)
    for pos, rgb in base:
        g.setColorAt(pos, QColor(*rgb))
    p.fillRect(rect, g)
    for cx, cy, r, (cr, cg, cb, ca) in manchas:
        rg = QRadialGradient(QPointF(cx * w, cy * h), r * max(w, h))
        rg.setColorAt(0, QColor(cr, cg, cb, ca))
        rg.setColorAt(1, QColor(cr, cg, cb, 0))
        p.fillRect(rect, rg)


def _fondo_cristal(p, rect) -> None:
    """«Foto desenfocada»: base oscura con manchas de luz jade, petróleo y ámbar muy difusas."""
    _manchas(p, rect, ((0, (18, 30, 26)), (0.55, (12, 21, 18)), (1, (20, 18, 16))),
             ((0.12, 0.10, 0.55, (34, 140, 96, 95)), (0.88, 0.18, 0.45, (20, 92, 104, 80)),
              (0.70, 0.95, 0.60, (120, 86, 44, 60)), (0.05, 0.85, 0.40, (30, 110, 80, 55)),
              (0.45, 0.45, 0.35, (60, 70, 66, 40))))


def _fondo_medianoche(p, rect) -> None:
    """Azul medianoche con resplandores azul electrico y un toque turquesa."""
    _manchas(p, rect, ((0, (8, 14, 38)), (0.5, (5, 9, 26)), (1, (4, 7, 20))),
             ((0.30, 0.05, 0.55, (46, 96, 255, 120)), (0.95, 0.30, 0.45, (30, 70, 200, 70)),
              (0.75, 1.00, 0.55, (20, 150, 170, 60)), (0.02, 0.70, 0.40, (60, 60, 200, 55)),
              (0.55, 0.55, 0.30, (70, 110, 255, 35))))


def _fondo_paisaje(p, rect) -> None:
    """Vista por un ventanal al atardecer: cielo calido, sol, cordilleras y los marcos de la ventana.
    Con IMAGEN, una foto propia (cubriendo la ventana). Siempre un velo oscuro para leer bien."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap, QRadialGradient
    w, h = rect.width(), rect.height()
    foto = QPixmap(IMAGEN) if IMAGEN else QPixmap()
    if not foto.isNull():
        foto = foto.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        chica = foto.scaled(max(1, foto.width() // 6), max(1, foto.height() // 6), Qt.IgnoreAspectRatio,
                            Qt.SmoothTransformation)                  # un poco de desenfoque
        foto = chica.scaled(foto.width(), foto.height(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        p.drawPixmap(int((w - foto.width()) / 2), int((h - foto.height()) / 2), foto)
        p.fillRect(rect, QColor(0, 0, 0, 95))
        return
    # se pinta chico y se agranda: queda suave, como una foto fuera de foco
    lienzo = QPixmap(max(1, w // 3), max(1, h // 3))
    q = QPainter(lienzo)
    q.setRenderHint(QPainter.Antialiasing)
    lw, lh = lienzo.width(), lienzo.height()
    cielo = QLinearGradient(0, 0, 0, lh)
    for pos, c in ((0, "#22304A"), (0.32, "#5B5F7E"), (0.55, "#C98A66"), (0.66, "#F2B47E"), (1, "#F6C996")):
        cielo.setColorAt(pos, QColor(c))
    q.fillRect(lienzo.rect(), cielo)
    sol = QRadialGradient(QPointF(lw * 0.63, lh * 0.60), lw * 0.35)
    sol.setColorAt(0, QColor(255, 226, 170, 230))
    sol.setColorAt(0.25, QColor(255, 190, 120, 120))
    sol.setColorAt(1, QColor(255, 170, 110, 0))
    q.fillRect(lienzo.rect(), sol)
    import math
    for alto, amp, frec, fase, c in ((0.58, 0.07, 3.1, 0.4, "#7A6E86"), (0.64, 0.06, 4.3, 1.7, "#594F6C"),
                                     (0.71, 0.05, 5.7, 2.9, "#3B3550"), (0.78, 0.03, 7.9, 0.9, "#2A2537")):
        cam = QPainterPath(QPointF(0, lh))
        for k in range(0, 61):
            x = lw * k / 60
            y = lh * (alto - amp * (0.6 * math.sin(frec * k / 60 * math.pi + fase)
                                    + 0.4 * math.sin(2.3 * frec * k / 60 * math.pi + fase * 1.7)))
            cam.lineTo(QPointF(x, y))
        cam.lineTo(QPointF(lw, lh))
        cam.closeSubpath()
        q.fillPath(cam, QColor(c))
    piso = QLinearGradient(0, lh * 0.80, 0, lh)
    piso.setColorAt(0, QColor(40, 33, 28, 0))
    piso.setColorAt(0.25, QColor(40, 33, 28, 235))
    piso.setColorAt(1, QColor(24, 20, 17, 255))
    q.fillRect(0, int(lh * 0.80), lw, lh, piso)
    q.end()
    p.drawPixmap(rect, lienzo.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    # marcos del ventanal (nitidos, como en una sala)
    marco = QColor(26, 22, 19, 225)
    for fx in (0.16, 0.42, 0.68, 0.94):
        p.fillRect(int(w * fx) - 5, 0, 10, int(h * 0.80), marco)
    p.fillRect(rect, QColor(0, 0, 0, 70))                        # velo para leer bien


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
QPushButton:disabled { background: rgba(255,255,255,0.08); color: #9DB0A5; }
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
