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
QCheckBox::indicator {{ width: 18px; height: 18px; }}
QLabel#titulo {{ font-size: 26px; font-weight: 800; color: {C['text']}; }}
QLabel#sub {{ color: {C['text_dim']}; }}
QToolTip {{ background: {C['text']}; color: #FFFFFF; border: none; border-radius: 10px; padding: 7px 10px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: #CFDDD4; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #B8CEC0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: #CFDDD4; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background-color: {C['accent']}; border-radius: 10px; }}
QCalendarWidget QToolButton {{ color: #FFFFFF; background: transparent; font-weight: 600; padding: 4px 8px; }}
QCalendarWidget QToolButton:hover {{ background: {C['accent_dim']}; border-radius: 6px; }}
QCalendarWidget QAbstractItemView:enabled {{ selection-background-color: {C['accent']};
    selection-color: #FFFFFF; background: {C['card']}; border-radius: 10px; }}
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
    qapp.setStyleSheet(QSS)
    from .ventanas import instalar
    instalar(qapp)
