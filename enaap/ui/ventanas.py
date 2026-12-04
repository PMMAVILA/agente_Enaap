"""
Comportamiento comun de todas las ventanas de Enaap:
  * los dialogos y cuadros de mensaje aparecen con un fundido corto (180 ms);
  * los cuadros de mensaje usan los iconos y botones del estilo de Enaap.
Se instala una sola vez sobre la QApplication.
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QObject, Qt, QVariantAnimation
from PySide6.QtWidgets import QCalendarWidget, QDialog, QInputDialog, QMessageBox, QPushButton, QTableView, QWidget


class _Aparecer(QObject):
    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.Polish:
            if isinstance(obj, QCalendarWidget):
                _pulir_calendario(obj)
            elif isinstance(obj, QTableView) and not obj.property("_enaap_grilla"):
                obj.setShowGrid(False)                 # filas separadas por una linea suave (ver QSS)
            return False
        if t == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow() \
                and obj.windowType() in (Qt.Window, Qt.Dialog) \
                and not obj.property("_enaap_tenida") and not (obj.windowFlags() & Qt.FramelessWindowHint):
            obj.setProperty("_enaap_tenida", True)   # barra de Windows del color del tema (no blanca)
            from .marco import tenir_barra
            tenir_barra(obj)
        if t == QEvent.Show and isinstance(obj, QDialog) and obj.isWindow() \
                and not obj.property("_enaap_visto"):
            obj.setProperty("_enaap_visto", True)
            if isinstance(obj, QMessageBox):
                _pulir_mensaje(obj)
            elif isinstance(obj, QInputDialog):
                obj.setOkButtonText("Aceptar")
                obj.setCancelButtonText("Cancelar")
            _botones_secundarios(obj)
            _fundido(obj)
        elif ev.type() == QEvent.Hide and isinstance(obj, QDialog):
            obj.setProperty("_enaap_visto", False)
        return False


SALIDA = {"cancelar", "cerrar", "no", "quitar", "descartar", "ahora no", "omitir", "después", "luego", "volver"}


def _botones_secundarios(d) -> None:
    """En cualquier ventana, los botones para salir o cancelar se ven como secundarios (blancos),
    salvo que la ventana ya haya decidido su estilo."""
    for b in d.findChildren(QPushButton):
        if b.property("secundario") is not None or b.styleSheet():
            continue
        if b.text().replace("&", "").strip().lower() in SALIDA:
            b.setProperty("secundario", True)
            b.style().unpolish(b)
            b.style().polish(b)


def _pulir_calendario(cal) -> None:
    """Calendarios en castellano, sin numero de semana y con los fines de semana en tinta normal
    (se trabaja de lunes a domingo)."""
    from PySide6.QtCore import QLocale, Qt
    from PySide6.QtGui import QColor, QFont, QTextCharFormat
    cal.setLocale(QLocale(QLocale.Spanish, QLocale.Peru))
    cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
    cal.setGridVisible(False)
    cal.setFirstDayOfWeek(Qt.Monday)
    normal = cal.weekdayTextFormat(Qt.Monday)
    normal.setForeground(QColor("#16301F"))
    for dia in (Qt.Monday, Qt.Tuesday, Qt.Wednesday, Qt.Thursday, Qt.Friday, Qt.Saturday, Qt.Sunday):
        cal.setWeekdayTextFormat(dia, normal)
    cab = QTextCharFormat()
    cab.setForeground(QColor("#6B8A78"))
    cab.setFontWeight(QFont.Bold)
    cal.setHeaderTextFormat(cab)


def _fundido(w) -> None:
    from .modernos import movimiento_reducido
    if movimiento_reducido():
        return
    w.setWindowOpacity(0.0)
    a = QVariantAnimation(w, startValue=0.0, endValue=1.0, duration=180, easingCurve=QEasingCurve.OutCubic)
    a.valueChanged.connect(lambda v: w.setWindowOpacity(v))
    a.start(QVariantAnimation.DeleteWhenStopped)


TEXTOS_BOTONES = {
    QMessageBox.Yes: "Sí", QMessageBox.No: "No", QMessageBox.Ok: "Aceptar", QMessageBox.Cancel: "Cancelar",
    QMessageBox.Save: "Guardar", QMessageBox.Discard: "Descartar", QMessageBox.Close: "Cerrar",
    QMessageBox.Retry: "Reintentar", QMessageBox.Ignore: "Ignorar", QMessageBox.Abort: "Anular",
    QMessageBox.YesToAll: "Sí a todo", QMessageBox.NoToAll: "No a todo", QMessageBox.Apply: "Aplicar",
    QMessageBox.Reset: "Restablecer", QMessageBox.Help: "Ayuda", QMessageBox.Open: "Abrir",
}


def _pulir_mensaje(m: QMessageBox) -> None:
    """Botones en castellano; el principal en jade oscuro y los demas como secundarios (blancos)."""
    for estandar, texto in TEXTOS_BOTONES.items():
        b = m.button(estandar)
        if b is not None:
            b.setText(texto)
    principal = m.defaultButton()
    roles_secundarios = (QMessageBox.RejectRole, QMessageBox.NoRole, QMessageBox.DestructiveRole)
    for b in m.findChildren(QPushButton):
        rol = m.buttonRole(b)
        secundario = (b is not principal and rol in roles_secundarios) or \
            (principal is not None and b is not principal)
        b.setProperty("secundario", bool(secundario))
        b.style().unpolish(b)
        b.style().polish(b)
    from .iconos import pixmap
    icono = {QMessageBox.Warning: ("alerta", "#C6821E"), QMessageBox.Critical: ("alerta", "#C0433C"),
             QMessageBox.Question: ("ayuda", "#188A5C"), QMessageBox.Information: ("check", "#188A5C")}.get(m.icon())
    if icono:
        try:
            px = pixmap(icono[0], icono[1], 34, 2.2)
            if not px.isNull():
                m.setIconPixmap(px)
        except Exception:
            pass


_filtro = None


def _traducir_qt(qapp) -> None:
    """Textos propios de Qt (menus de edicion, dialogos estandar) en castellano."""
    try:
        from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
        tr = QTranslator(qapp)
        if tr.load(QLocale("es"), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
            qapp.installTranslator(tr)
            qapp._enaap_tr = tr
    except Exception:
        pass


def instalar(qapp) -> None:
    global _filtro
    if _filtro is None:
        _traducir_qt(qapp)
        _filtro = _Aparecer(qapp)
        qapp.installEventFilter(_filtro)
