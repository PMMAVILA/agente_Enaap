"""Paleta Jade Light (la misma de MDY Call Reminder v2.2) y hoja de estilos Qt."""

COLORS = {
    "bg": "#F4F8F5",
    "card": "#FFFFFF",
    "card_alt": "#EDF3EE",
    "card_hover": "#E4EEE6",
    "card_selected": "#DCEEE3",
    "accent": "#188A5C",          # jade
    "accent_dim": "#12704A",
    "accent_glow": "#2FA876",     # jade_light
    "jade_dark": "#0D5A3C",
    "warning": "#C6821E",
    "warning_light": "#FBF0DA",
    "danger": "#C0433C",
    "danger_light": "#FBE7E5",
    "text": "#16301F",
    "text_dim": "#4A7560",        # mas oscuro: contraste 4.5:1 en textos chicos
    "text_muted": "#6B8A78",
    "border": "#DCE7DE",
    "border_light": "#C7D6CB",
    "on_accent": "#FFFFFF",
}

COLOR_PRIORIDAD = {
    "critica": COLORS["danger"],
    "alta": COLORS["warning"],
    "media": COLORS["accent"],
    "baja": "#9FB3A6",
}

# --- imagenes de los controles (marca, flechas): SVG generados una vez con los colores de Enaap
def _iconos_controles() -> dict:
    import os
    import tempfile
    carpeta = os.path.join(tempfile.gettempdir(), "enaap_ui_v2")
    os.makedirs(carpeta, exist_ok=True)
    trazo = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    figuras = {
        "check": f'<path d="m5 12.5 4.5 4.5L19 7.5" stroke="#FFFFFF" stroke-width="3.2" {trazo}/>',
        "guion": f'<path d="M6 12h12" stroke="#FFFFFF" stroke-width="3.2" {trazo}/>',
        "abajo": f'<path d="m6 9 6 6 6-6" stroke="#4A7560" stroke-width="2.6" {trazo}/>',
        "arriba": f'<path d="m6 15 6-6 6 6" stroke="#4A7560" stroke-width="2.6" {trazo}/>',
        "izq": f'<path d="m15 6-6 6 6 6" stroke="#0D5A3C" stroke-width="2.6" {trazo}/>',
        "der": f'<path d="m9 6 6 6-6 6" stroke="#0D5A3C" stroke-width="2.6" {trazo}/>',
    }
    rutas = {}
    for nombre, cuerpo in figuras.items():
        ruta = os.path.join(carpeta, nombre + ".svg")
        try:
            if not os.path.exists(ruta):
                with open(ruta, "w", encoding="utf-8") as f:
                    f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">{cuerpo}</svg>')
        except OSError:
            pass
        rutas[nombre] = ruta.replace("\\", "/")
    return rutas


I = _iconos_controles()

C = COLORS
# Estilo B+C: minimal (aire, tarjetas blancas, sombras suaves) + toques divertidos (portada jade,
# racha, colores de prioridad). Esquinas de 10-18 px, tipografia Archivo.
QSS = f"""
QWidget {{ font-family: 'Archivo', 'Segoe UI', sans-serif; font-size: 13px; color: {C['text']}; }}
QWidget#panel, QDialog, QMessageBox, QInputDialog, QScrollArea, QScrollArea > QWidget > QWidget, QStackedWidget {{
    background: {C['bg']}; }}
QMessageBox QLabel {{ font-size: 14px; color: {C['text']}; }}
QMessageBox QLabel#qt_msgbox_informativelabel {{ color: {C['text_dim']}; font-size: 13px; }}
QDialogButtonBox QPushButton {{ min-width: 92px; }}
QInputDialog QLabel {{ font-size: 15px; font-weight: 700; color: {C['text']}; }}
QTabWidget::pane {{ border: none; background: transparent; top: 0; }}
QWidget#panel QTabBar::tab {{ height: 0; width: 0; margin: 0; padding: 0; border: none; }}
QPushButton {{ background: {C['jade_dark']}; border: none; border-radius: 17px; padding: 8px 18px;
              font-weight: 600; color: {C['on_accent']}; min-height: 18px; }}
QPushButton:hover {{ background: {C['accent']}; }}
QPushButton:pressed {{ background: #0A4A31; }}
QPushButton:focus {{ outline: none; }}
QPushButton::menu-indicator {{ subcontrol-position: right center; right: 10px; }}
QPushButton:disabled {{ background: {C['card_alt']}; color: {C['text_muted']}; }}
QPushButton[secundario="true"] {{ background: {C['card']}; color: {C['jade_dark']};
                                  border: 1px solid #E3ECE6; }}
QPushButton[secundario="true"]:hover {{ background: #F4F8F5; border-color: {C['accent']}; }}
QPushButton[secundario="true"]:pressed {{ background: #E3F1E8; }}
QPushButton[peligro="true"] {{ background: {C['danger']}; }}
QPushButton[peligro="true"]:hover {{ background: #A93A34; }}
QLineEdit, QPlainTextEdit, QComboBox, QDateTimeEdit, QSpinBox, QTimeEdit {{
    background: {C['card']}; border: 1px solid #E3ECE6; border-radius: 12px; padding: 7px 12px;
    selection-background-color: {C['accent_glow']}; }}
QLineEdit:hover, QComboBox:hover, QPlainTextEdit:hover, QSpinBox:hover, QDateTimeEdit:hover, QTimeEdit:hover {{
    border-color: #B8D6C4; }}
QTextEdit {{ background: {C['card']}; border: 1px solid #E3ECE6; border-radius: 12px; padding: 6px 10px; }}
QComboBox QAbstractItemView {{ background: {C['card']}; border: 1px solid #E3ECE6; border-radius: 12px; padding: 4px;
    selection-background-color: {C['card_selected']}; selection-color: {C['jade_dark']}; outline: none; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateTimeEdit:focus, QSpinBox:focus {{
    border: 1px solid {C['accent']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QListWidget, QTableWidget, QTableView, QTextBrowser {{ background: {C['card']}; border: 1px solid #E3ECE6;
    border-radius: 20px; alternate-background-color: #FAFCFB; gridline-color: #EDF3EE; padding: 6px; }}
QListWidget::item {{ padding: 8px 6px; border: none; border-radius: 10px; }}
QListWidget::item:selected, QTableWidget::item:selected, QTableView::item:selected {{
    background: {C['card_selected']}; color: {C['text']}; }}
QListWidget::item:hover {{ background: #F4F8F5; }}
QHeaderView::section {{ background: {C['card']}; color: {C['text_dim']}; border: none;
                        border-bottom: 1px solid #EDF3EE; padding: 8px 6px; font-weight: 600; }}
QGroupBox {{ background: {C['card']}; border: 1px solid #E3ECE6; border-radius: 20px;
            margin-top: 10px; padding: 44px 16px 14px 16px; font-size: 15px; font-weight: 800; }}
QGroupBox::title {{ subcontrol-origin: padding; subcontrol-position: top left; left: 18px; top: 15px;
                   padding: 0; color: {C['accent']}; }}
QGroupBox QLabel, QGroupBox QCheckBox, QGroupBox QRadioButton, QGroupBox QLineEdit, QGroupBox QComboBox,
QGroupBox QSpinBox, QGroupBox QTimeEdit, QGroupBox QDateEdit, QGroupBox QDateTimeEdit, QGroupBox QListWidget,
QGroupBox QTableWidget, QGroupBox QPlainTextEdit, QGroupBox QTextEdit {{ font-size: 13px; font-weight: 500; }}
QGroupBox QPushButton {{ font-size: 13px; font-weight: 600; }}
QCheckBox, QRadioButton {{ spacing: 9px; background: transparent; }}
QCheckBox::indicator, QGroupBox::indicator, QAbstractItemView::indicator {{ width: 16px; height: 16px;
    border: 2px solid #B8CEC0; border-radius: 7px; background: {C['card']}; }}
QCheckBox::indicator:hover, QAbstractItemView::indicator:hover {{ border-color: {C['accent']}; }}
QCheckBox::indicator:checked, QGroupBox::indicator:checked, QAbstractItemView::indicator:checked {{
    background: {C['jade_dark']}; border-color: {C['jade_dark']}; image: url("{I['check']}"); }}
QCheckBox::indicator:checked:hover, QAbstractItemView::indicator:checked:hover {{ background: {C['accent']};
    border-color: {C['accent']}; }}
QCheckBox::indicator:indeterminate {{ background: {C['jade_dark']}; border-color: {C['jade_dark']}; image: url("{I['guion']}"); }}
QCheckBox::indicator:disabled {{ background: #EDF3EE; border-color: #DCE7DE; }}
QCheckBox::indicator:checked:disabled {{ background: #9FB3A6; border-color: #9FB3A6; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {C['text_muted']}; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border: 2px solid #B8CEC0; border-radius: 10px;
    background: {C['card']}; }}
QRadioButton::indicator:hover {{ border-color: {C['accent']}; }}
QRadioButton::indicator:checked {{ border: 6px solid {C['jade_dark']}; width: 8px; height: 8px; background: #FFFFFF; }}
QComboBox {{ padding-right: 30px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 28px; border: none;
    background: transparent; }}
QComboBox::down-arrow {{ image: url("{I['abajo']}"); width: 12px; height: 12px; }}
QComboBox::down-arrow:on {{ image: url("{I['arriba']}"); }}
QComboBox:editable {{ background: {C['card']}; }}
QAbstractSpinBox {{ padding-right: 30px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ subcontrol-origin: border; width: 24px; border: none;
    background: transparent; border-radius: 6px; }}
QAbstractSpinBox::up-button {{ subcontrol-position: top right; margin: 4px 5px 0 0; }}
QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; margin: 0 5px 4px 0; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: #EDF3EE; }}
QAbstractSpinBox::up-arrow {{ image: url("{I['arriba']}"); width: 10px; height: 10px; }}
QAbstractSpinBox::down-arrow {{ image: url("{I['abajo']}"); width: 10px; height: 10px; }}
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::down-arrow:disabled {{ image: none; }}
QDateTimeEdit::drop-down, QDateEdit::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right;
    width: 28px; border: none; background: transparent; }}
QDateTimeEdit::down-arrow, QDateEdit::down-arrow {{ image: url("{I['abajo']}"); width: 12px; height: 12px; }}
QListView::item, QTreeView::item {{ padding: 8px 8px; border: none; border-radius: 10px; }}
QListView::item:hover, QTreeView::item:hover {{ background: #F4F8F5; }}
QListView::item:selected, QTreeView::item:selected {{ background: {C['card_selected']}; color: {C['text']}; }}
QTableView {{ selection-background-color: {C['card_selected']}; selection-color: {C['text']}; outline: none; }}
QTableView::item {{ padding: 4px 8px; border: none; border-bottom: 1px solid #EDF3EE; }}
QTableView::item:hover {{ background: #F4F8F5; }}
QCalendarWidget QTableView::item {{ border: none; padding: 0; }}
QTableCornerButton::section {{ background: {C['card']}; border: none; }}
QHeaderView {{ background: transparent; border: none; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:horizontal {{ width: 10px; }}
QSplitter::handle:vertical {{ height: 10px; }}
QProgressBar {{ background: #EDF3EE; border: none; border-radius: 8px; text-align: center; color: {C['text']};
    font-weight: 700; min-height: 16px; }}
QProgressBar::chunk {{ background: {C['accent']}; border-radius: 8px; }}
QSlider::groove:horizontal {{ height: 6px; background: #E3ECE6; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {C['accent']}; border-radius: 3px; }}
QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -7px 0; border-radius: 9px; background: #FFFFFF;
    border: 2px solid {C['jade_dark']}; }}
QLabel#titulo {{ font-size: 26px; font-weight: 800; color: {C['text']}; }}
QLabel#sub {{ color: {C['text_dim']}; }}
QToolTip {{ background: {C['text']}; color: #FFFFFF; border: none; border-radius: 10px; padding: 7px 10px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: #CFDDD4; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #B8CEC0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: #CFDDD4; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background-color: {C['card']}; border: none;
    border-bottom: 1px solid #EDF3EE; padding: 4px; }}
QCalendarWidget QToolButton {{ color: {C['jade_dark']}; background: transparent; font-weight: 800; font-size: 14px;
    padding: 6px 10px; border-radius: 10px; border: none; }}
QCalendarWidget QToolButton:hover {{ background: #EDF3EE; }}
QCalendarWidget QToolButton::menu-indicator {{ image: none; width: 0; }}
QCalendarWidget QToolButton#qt_calendar_prevmonth {{ qproperty-icon: url("{I['izq']}"); qproperty-iconSize: 16px; }}
QCalendarWidget QToolButton#qt_calendar_nextmonth {{ qproperty-icon: url("{I['der']}"); qproperty-iconSize: 16px; }}
QCalendarWidget QSpinBox {{ padding: 4px 26px 4px 8px; font-weight: 700; }}
QCalendarWidget QAbstractItemView:enabled {{ selection-background-color: {C['jade_dark']};
    selection-color: #FFFFFF; background: {C['card']}; color: {C['text']}; border: none; outline: none; }}
QCalendarWidget QAbstractItemView:disabled {{ color: #B8CEC0; }}
QCalendarWidget QWidget {{ alternate-background-color: #F4F8F5; }}
QMenu {{ background: {C['card']}; border: 1px solid #E3ECE6; border-radius: 14px; padding: 6px; }}
QMenu::item {{ padding: 8px 18px 8px 12px; border-radius: 10px; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::item:selected {{ background: {C['card_selected']}; color: {C['jade_dark']}; }}
QMenu::separator {{ height: 1px; background: #EDF3EE; margin: 4px 8px; }}
"""


def encabezado(titulo: str, sub: str = "") -> str:
    """Encabezado comun de todas las ventanas: titulo grande y una linea de contexto (HTML ya escapado)."""
    return (f"<b style='font-size:24px;font-weight:800;color:#16301F'>{titulo}</b>"
            + (f"<br><span style='color:#4A7560;font-size:13px'>{sub}</span>" if sub else ""))


def aplicar_global(qapp) -> None:
    """El mismo estilo para TODAS las ventanas: panel, dialogos, cuadros de mensaje, menus y popups.
    Ademas, cada dialogo aparece con un fundido corto (sin animar si Windows las tiene apagadas)."""
    from . import tema
    tema.instalar(tema.leer_preferencia())
    qapp.setStyleSheet(tema.traducir(QSS + tema.QSS_CRISTAL) if tema.es_cristal() else QSS)
    from .ventanas import instalar
    instalar(qapp)
