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
    "text_dim": "#5C8B71",
    "text_muted": "#8AA898",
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
QSS = f"""
QWidget {{ font-family: 'Archivo', 'Segoe UI', sans-serif; font-size: 13px; color: {C['text']}; }}
QWidget#panel, QDialog, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {C['bg']}; }}
QTabWidget::pane {{ border: 1px solid {C['border']}; border-radius: 10px; background: {C['card']}; top: -1px; }}
QTabBar::tab {{ background: transparent; padding: 8px 14px; margin-right: 2px; color: {C['text_dim']};
               border-top-left-radius: 8px; border-top-right-radius: 8px; }}
QTabBar::tab:selected {{ background: {C['card']}; color: {C['accent']}; font-weight: 600;
                        border: 1px solid {C['border']}; border-bottom: 2px solid {C['accent']}; }}
QTabBar::tab:hover {{ color: {C['accent_dim']}; }}
QPushButton {{ background: {C['accent']}; border: none; border-radius: 8px; padding: 6px 14px;
              font-weight: 600; color: {C['on_accent']}; }}
QPushButton:hover {{ background: {C['accent_dim']}; }}
QPushButton:disabled {{ background: {C['card_alt']}; color: {C['text_muted']}; }}
QPushButton[secundario="true"] {{ background: {C['card_alt']}; color: {C['accent_dim']};
                                  border: 1px solid {C['border']}; }}
QPushButton[secundario="true"]:hover {{ background: {C['card_selected']}; }}
QLineEdit, QPlainTextEdit, QComboBox, QDateTimeEdit, QSpinBox {{
    background: {C['card']}; border: 1px solid {C['border_light']}; border-radius: 7px; padding: 5px 7px;
    selection-background-color: {C['accent_glow']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateTimeEdit:focus, QSpinBox:focus {{
    border-color: {C['accent']}; }}
QListWidget, QTableWidget, QTextBrowser {{ background: {C['card']}; border: 1px solid {C['border']};
    border-radius: 8px; alternate-background-color: {C['bg']}; gridline-color: {C['border']}; }}
QListWidget::item {{ padding: 6px 4px; border-bottom: 1px solid {C['card_alt']}; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: {C['card_selected']}; color: {C['text']}; }}
QListWidget::item:hover {{ background: {C['card_hover']}; }}
QHeaderView::section {{ background: {C['card_alt']}; color: {C['text_dim']}; border: none; padding: 6px;
                        font-weight: 600; }}
QGroupBox {{ background: {C['card']}; border: 1px solid {C['border']}; border-radius: 10px;
            margin-top: 14px; padding: 10px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {C['accent']}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
QLabel#titulo {{ font-size: 19px; font-weight: 800; color: {C['jade_dark']}; }}
QLabel#sub {{ color: {C['text_dim']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {C['border_light']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background-color: {C['accent']}; border-radius: 8px; }}
QCalendarWidget QToolButton {{ color: #FFFFFF; background: transparent; font-weight: 600; padding: 4px 8px; }}
QCalendarWidget QToolButton:hover {{ background: {C['accent_dim']}; border-radius: 6px; }}
QCalendarWidget QAbstractItemView:enabled {{ selection-background-color: {C['accent']};
    selection-color: #FFFFFF; background: {C['card']}; }}
QMenu {{ background: {C['card']}; border: 1px solid {C['border']}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {C['card_selected']}; color: {C['accent_dim']}; }}
"""
