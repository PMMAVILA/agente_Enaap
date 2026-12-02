"""Checklist del dia (estilo B+C): casillas redondas con el color de la prioridad, chips,
dos lineas de texto, y al marcar: el check se llena, el texto se tacha de forma animada y la
fila se tine de verde; luego se reacomoda."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate

from .modernos import movimiento_reducido
from .tema import es_cristal

ROL = Qt.UserRole + 20
PRIO = {"critica": ("Crítica", "#C0433C", "#FBE7E5", "#9E2F29"), "alta": ("Alta", "#C6821E", "#FBF0DA", "#7A5010"),
        "media": ("Media", "#188A5C", "#DCEEE3", "#12704A"), "baja": ("Baja", "#8AA898", "#EDF3EE", "#3D5F4C"),
        "espera": ("Esperando", "#3E7CB1", "#E6EEF7", "#2B5F8C"),
        "objetivo": ("Objetivo", "#7A4FC9", "#EFE8FB", "#4B2E8C"),
        "aviso": ("Aviso", "#3E7CB1", "#E6EEF7", "#2B5F8C"), "urgente": ("Urgente", "#C0433C", "#FBE7E5", "#9E2F29")}


class _Delegado(QStyledItemDelegate):
    def __init__(self, lista):
        super().__init__(lista)
        self.lista = lista

    def sizeHint(self, opt, idx):
        d = idx.data(ROL) or {}
        if d.get("tipo") == "seccion":
            return QSize(opt.rect.width(), 40)
        if d.get("tipo") == "nota":
            return QSize(opt.rect.width(), 34)
        return QSize(opt.rect.width(), 58)

    def _caja_check(self, r):
        return QRectF(r.left() + 14, r.center().y() - 12, 24, 24)

    def paint(self, p, opt, idx):
        d = idx.data(ROL) or {}
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(opt.rect).adjusted(4, 2, -4, -2)
        f = QFont("Archivo")
        if d.get("tipo") == "seccion":
            f.setPixelSize(15)
            f.setWeight(QFont.Bold)
            p.setFont(f)
            p.setPen(QColor("#16301F"))
            fm = QFontMetrics(f)
            # flecha: abierta (v) o plegada (>)
            cx, cy = r.left() + 16, r.center().y() + 4
            pen = QPen(QColor("#4A7560"), 2)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            fl = QPainterPath()
            if d.get("plegada"):
                fl.moveTo(cx - 2, cy - 5); fl.lineTo(cx + 3, cy); fl.lineTo(cx - 2, cy + 5)
            else:
                fl.moveTo(cx - 5, cy - 2); fl.lineTo(cx, cy + 3); fl.lineTo(cx + 5, cy - 2)
            p.drawPath(fl)
            p.setPen(QColor("#16301F"))
            p.drawText(r.adjusted(30, 8, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, d["titulo"])
            w = fm.horizontalAdvance(d["titulo"]) + 20
            chip = QRectF(r.left() + 18 + w, r.center().y() - 6, max(24, 12 + 7 * len(str(d.get("cuenta", "")))), 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#EDF3EE"))
            p.drawRoundedRect(chip, 10, 10)
            f.setPixelSize(12)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(QColor("#3D5F4C"))
            p.drawText(chip, Qt.AlignCenter, str(d.get("cuenta", "")))
            extra = "toca para mostrar" if d.get("plegada") else d.get("extra")
            if extra:
                f.setWeight(QFont.Normal)
                p.setFont(f)
                p.setPen(QColor("#4A7560"))
                p.drawText(r.adjusted(0, 8, -10, 0), Qt.AlignRight | Qt.AlignVCenter, extra)
            p.restore()
            return
        if d.get("tipo") == "nota":
            f.setPixelSize(12)
            p.setFont(f)
            p.setPen(QColor("#4A7560"))
            p.drawText(r.adjusted(52, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, d["titulo"])
            p.restore()
            return

        prog = self.lista.progreso(d)                       # 0 = pendiente, 1 = hecho (animado)
        hover = bool(opt.state & QStyle.State_MouseOver)
        if es_cristal():                                     # vidrio: la fila se tiñe de jade al completarse
            fondo = QColor(47, 181, 124, int(46 * prog)) if prog > 0 else QColor(255, 255, 255, 30 if hover else 14)
        else:
            fondo = QColor("#EAF6EF") if prog > 0 else (QColor("#F4F8F5") if hover else QColor("#FFFFFF"))
            if prog > 0 and prog < 1:
                fondo = QColor.fromRgbF(1 - (1 - 0.918) * prog, 1 - (1 - 0.965) * prog, 1 - (1 - 0.937) * prog)
        p.setPen(Qt.NoPen)
        p.setBrush(fondo)
        p.drawRoundedRect(r, 14, 14)
        nombre, anillo, chip_fondo, chip_tinta = PRIO.get(d.get("prio", "media"), PRIO["media"])
        caja = self._caja_check(r)
        if prog > 0:
            p.setBrush(QColor("#188A5C"))
            p.setPen(QPen(QColor("#188A5C"), 2.5))
            p.drawEllipse(caja.adjusted(1, 1, -1, -1))
            # check dibujado progresivamente
            path = QPainterPath(QPointF(caja.left() + 6.5, caja.center().y() + 0.5))
            path.lineTo(QPointF(caja.left() + 10.5, caja.center().y() + 4.5))
            path.lineTo(QPointF(caja.right() - 6, caja.top() + 8))
            pen = QPen(QColor("#FFFFFF"), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            largo = path.length()
            if prog < 1:
                pen.setDashPattern([largo * min(1, prog * 1.6) / 2.4, 1000])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        else:
            p.setBrush(QColor(0, 0, 0, 50) if es_cristal() else QColor("#FFFFFF"))
            p.setPen(QPen(QColor(anillo), 2.5))
            p.drawEllipse(caja.adjusted(1, 1, -1, -1))
        # chip de prioridad (no en completados)
        der = r.right() - 12
        if not d.get("completado"):
            f.setPixelSize(11)
            f.setWeight(QFont.Bold)
            p.setFont(f)
            ancho = QFontMetrics(f).horizontalAdvance(nombre) + 20
            chip = QRectF(der - ancho, r.center().y() - 11, ancho, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(chip_fondo))
            p.drawRoundedRect(chip, 11, 11)
            p.setPen(QColor(chip_tinta))
            p.drawText(chip, Qt.AlignCenter, nombre)
            der = chip.left() - 12
        if d.get("hora"):
            f.setPixelSize(12)
            f.setWeight(QFont.DemiBold if d.get("vencido") else QFont.Normal)
            p.setFont(f)
            p.setPen(QColor("#C0433C" if d.get("vencido") else "#4A7560"))
            ancho = QFontMetrics(f).horizontalAdvance(d["hora"])
            p.drawText(QRectF(der - ancho, r.top(), ancho, r.height()), Qt.AlignRight | Qt.AlignVCenter, d["hora"])
            der -= ancho + 14
        # textos
        izq = caja.right() + 14
        f.setPixelSize(14)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        fm = QFontMetrics(f)
        titulo = fm.elidedText(d.get("titulo", ""), Qt.ElideRight, int(der - izq))
        ty = r.top() + (13 if d.get("detalle") else r.height() / 2 - 9)
        color_t = QColor("#16301F")
        if prog > 0 and es_cristal():
            color_t = QColor.fromRgbF(0.925 - 0.32 * prog, 0.953 - 0.24 * prog, 0.937 - 0.28 * prog)
        elif prog > 0:
            color_t = QColor.fromRgbF(0.086 + (0.37 - 0.086) * prog, 0.188 + (0.525 - 0.188) * prog,
                                      0.122 + (0.44 - 0.122) * prog)
        p.setPen(color_t)
        caja_t = QRectF(izq, ty, der - izq, 19)
        p.drawText(caja_t, Qt.AlignLeft | Qt.AlignVCenter, titulo)
        if prog > 0:                                         # tachado que avanza
            tachar = min(1.0, max(0.0, (prog - 0.15) / 0.85))
            w = fm.horizontalAdvance(titulo) * tachar
            p.setPen(QPen(QColor("#7C9A88"), 1.5))
            p.drawLine(QPointF(izq, caja_t.center().y() + 1), QPointF(izq + w, caja_t.center().y() + 1))
        if d.get("detalle"):
            f.setPixelSize(12)
            f.setWeight(QFont.Normal)
            p.setFont(f)
            p.setPen(QColor("#4A7560"))
            det = QFontMetrics(f).elidedText(d["detalle"], Qt.ElideRight, int(der - izq))
            p.drawText(QRectF(izq, ty + 20, der - izq, 17), Qt.AlignLeft | Qt.AlignVCenter, det)
        p.restore()

    def editorEvent(self, ev, modelo, opt, idx):
        d = idx.data(ROL) or {}
        if d.get("tipo") in ("rec", "correo", "seguimiento", "aviso") and ev.type() == QEvent.MouseButtonRelease:
            r = QRectF(opt.rect).adjusted(4, 2, -4, -2)
            if self._caja_check(r).adjusted(-8, -8, 8, 8).contains(ev.position()):
                self.lista.alternar(d, opt.rect)
                return True
        return False


class ListaHoy(QListWidget):
    """Emite `marcado(datos, hecho)` cuando se marca/desmarca; la animacion corre antes."""
    marcado = Signal(dict, bool, object)        # datos, hecho, punto (para el "+1")
    abrir = Signal(dict)
    menu = Signal(dict, object)                 # clic derecho: datos, posicion global
    plegado = Signal(str, bool)                 # titulo de la seccion, plegada

    def __init__(self):
        super().__init__()
        self.setItemDelegate(_Delegado(self))
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSpacing(1)
        self.setStyleSheet("QListWidget { border: 1px solid #E3ECE6; border-radius: 18px; padding: 8px; "
                           "background: #FFFFFF; } QListWidget::item { border: none; padding: 0; }"
                           "QListWidget::item:hover, QListWidget::item:selected { background: transparent; }")
        self._anim: dict[str, float] = {}
        self.plegadas: set[str] = set()         # secciones contraidas (se recuerdan)
        self.itemDoubleClicked.connect(lambda it: self.abrir.emit(it.data(ROL) or {}))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

    def _menu(self, pos):
        it = self.itemAt(pos)
        d = it.data(ROL) if it else None
        if d and d.get("tipo") in ("rec", "correo", "seguimiento", "aviso") and not d.get("completado"):
            self.menu.emit(d, self.viewport().mapToGlobal(pos))

    def poner(self, secciones: list[tuple[str, list[dict], str]]):
        """secciones: (titulo, filas, texto_derecha)."""
        self.setUpdatesEnabled(False)
        self.clear()
        for titulo, filas, extra in secciones:
            plegada = titulo in self.plegadas
            self._agregar({"tipo": "seccion", "titulo": titulo, "cuenta": sum(1 for f in filas if f.get("tipo") != "nota"),
                           "extra": extra, "plegada": plegada})
            for f in filas:
                self._agregar(f).setHidden(plegada)
        self.setUpdatesEnabled(True)

    def plegar(self, titulo: str, plegada: bool | None = None) -> None:
        """Contrae o expande una seccion (sin plegada: la alterna)."""
        plegada = (titulo not in self.plegadas) if plegada is None else plegada
        (self.plegadas.add if plegada else self.plegadas.discard)(titulo)
        dentro = False
        for i in range(self.count()):
            it = self.item(i)
            d = it.data(ROL) or {}
            if d.get("tipo") == "seccion":
                dentro = d.get("titulo") == titulo
                if dentro:
                    d["plegada"] = plegada
                    it.setData(ROL, d)
            elif dentro:
                it.setHidden(plegada)
        self.plegado.emit(titulo, plegada)

    def mouseReleaseEvent(self, e):
        it = self.itemAt(e.position().toPoint())
        d = it.data(ROL) if it else None
        if e.button() == Qt.LeftButton and d and d.get("tipo") == "seccion":
            self.plegar(d["titulo"])
            return
        super().mouseReleaseEvent(e)

    def mouseMoveEvent(self, e):
        it = self.itemAt(e.position().toPoint())
        d = it.data(ROL) if it else None
        self.viewport().setCursor(Qt.PointingHandCursor if d and d.get("tipo") == "seccion" else Qt.ArrowCursor)
        super().mouseMoveEvent(e)

    def _agregar(self, d):
        it = QListWidgetItem()
        it.setData(ROL, d)
        if d.get("tipo") == "seccion":
            it.setFlags(Qt.NoItemFlags)
        self.addItem(it)
        return it

    def progreso(self, d) -> float:
        clave = f"{d.get('tipo')}:{d.get('id')}"
        if clave in self._anim:
            return self._anim[clave]
        return 1.0 if d.get("hecho") else 0.0

    def alternar(self, d, rect):
        clave = f"{d.get('tipo')}:{d.get('id')}"
        hecho = not d.get("hecho")
        punto = rect.topRight()
        if not hecho or movimiento_reducido():
            self._anim.pop(clave, None)
            self.marcado.emit(d, hecho, punto)
            return
        a = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=520)
        a.valueChanged.connect(lambda v: (self._anim.__setitem__(clave, v), self.viewport().update()))

        def fin():                              # pausa breve para ver el tachado antes de reacomodar
            d["hecho"] = True
            from PySide6.QtCore import QTimer
            QTimer.singleShot(260, lambda: (self._anim.pop(clave, None), self.marcado.emit(d, True, punto)))
        a.finished.connect(fin)
        a.start(QVariantAnimation.DeleteWhenStopped)
