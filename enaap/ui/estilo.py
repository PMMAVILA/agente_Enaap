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
QWidget#panel, QDialog, QScrollArea, QScrollArea > QWidget > QWidget, QStackedWidget {{ background: {C['bg']}; }}
QTabWidget::pane {{ border: none; background: transparent; top: 0; }}
QTabBar::tab {{ height: 0; width: 0; margin: 0; padding: 0; border: none; }}
QPushButton {{ background: {C['accent']}; border: none; border-radius: 10px; padding: 8px 16px;
              font-weight: 600; color: {C['on_accent']}; }}
QPushButton:hover {{ background: {C['accent_dim']}; }}
QPushButton:pressed {{ background: {C['jade_dark']}; }}
QPushButton:disabled {{ background: {C['card_alt']}; color: {C['text_muted']}; }}
QPushButton[secundario="true"] {{ background: {C['card']}; color: {C['accent_dim']};
                                  border: 1px solid {C['border']}; }}
QPushButton[secundario="true"]:hover {{ background: #F0F7F2; border-color: #B8D6C4; }}
QLineEdit, QPlainTextEdit, QComboBox, QDateTimeEdit, QSpinBox, QTimeEdit {{
    background: {C['card']}; border: 1px solid {C['border']}; border-radius: 10px; padding: 7px 10px;
    selection-background-color: {C['accent_glow']}; }}
QLineEdit:hover, QComboBox:hover {{ border-color: #B8D6C4; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateTimeEdit:focus, QSpinBox:focus {{
    border: 1px solid {C['accent']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QListWidget, QTableWidget, QTableView, QTextBrowser {{ background: {C['card']}; border: 1px solid #E3ECE6;
    border-radius: 16px; alternate-background-color: #FAFCFB; gridline-color: #EDF3EE; padding: 4px; }}
QListWidget::item {{ padding: 8px 6px; border: none; border-radius: 10px; }}
QListWidget::item:selected, QTableWidget::item:selected, QTableView::item:selected {{
    background: {C['card_selected']}; color: {C['text']}; }}
QListWidget::item:hover {{ background: #F4F8F5; }}
QHeaderView::section {{ background: {C['card']}; color: {C['text_dim']}; border: none;
                        border-bottom: 1px solid #EDF3EE; padding: 8px 6px; font-weight: 600; }}
QGroupBox {{ background: {C['card']}; border: 1px solid #E3ECE6; border-radius: 18px;
            margin-top: 10px; padding: 44px 16px 14px 16px; font-size: 15px; font-weight: 800; }}
QGroupBox::title {{ subcontrol-origin: padding; subcontrol-position: top left; left: 18px; top: 15px;
                   padding: 0; color: {C['accent']}; }}
QGroupBox QLabel, QGroupBox QCheckBox, QGroupBox QRadioButton, QGroupBox QLineEdit, QGroupBox QComboBox,
QGroupBox QSpinBox, QGroupBox QTimeEdit, QGroupBox QDateEdit, QGroupBox QDateTimeEdit, QGroupBox QListWidget,
QGroupBox QTableWidget, QGroupBox QPlainTextEdit, QGroupBox QTextEdit {{ font-size: 13px; font-weight: 500; }}
QGroupBox QPushButton {{ font-size: 13px; font-weight: 600; }}
QCheckBox::indicator {{ width: 18px; height: 18px; }}
QLabel#titulo {{ font-size: 24px; font-weight: 800; color: {C['text']}; }}
QLabel#sub {{ color: {C['text_dim']}; }}
QToolTip {{ background: {C['text']}; color: #FFFFFF; border: none; border-radius: 8px; padding: 6px 8px; }}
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
QMenu {{ background: {C['card']}; border: 1px solid #E3ECE6; border-radius: 12px; padding: 6px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 8px; }}
QMenu::item:selected {{ background: {C['card_selected']}; color: {C['jade_dark']}; }}
QMenu::separator {{ height: 1px; background: #EDF3EE; margin: 4px 8px; }}
"""
