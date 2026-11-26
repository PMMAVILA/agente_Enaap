"""Modelo virtual para la tabla de correos: solo se dibujan las filas visibles,
asi miles de correos no traban la interfaz al refrescar.

Con `agrupar`, cada conversacion es una fila («▸ (3) Asunto») que se despliega en sus correos."""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor, QFont

from ..models import NOMBRE_PRIORIDAD, PESO_PRIORIDAD
from .estilo import COLOR_PRIORIDAD

COLUMNAS = ["Prioridad", "Asunto", "De", "Cuenta", "Recibido", "Estado", "Motivo"]
ANCHO_FLECHA = 30          # px a la izquierda del asunto donde un clic despliega / pliega


@dataclass
class Fila:
    correo: object                       # el correo que se muestra (el mas reciente si es conversacion)
    grupo: list = field(default_factory=list)    # todos los correos de la conversacion (cabecera)
    hijo: bool = False                   # fila de un correo dentro de una conversacion abierta
    clave: str = ""                      # id de la conversacion (para recordar si esta abierta)

    @property
    def es_conversacion(self) -> bool:
        return len(self.grupo) > 1


def _nombre(remitente: str) -> str:
    n = (remitente or "").split("<")[0].strip().strip('"') or remitente or ""
    return n.split(",")[-1].strip().split(" ")[0] if "," in n else n.split(" ")[0]


class ModeloCorreos(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.correos: list = []
        self.filas: list[Fila] = []
        self.atendidos: set = set()
        self.abiertos: set = set()
        self.agrupar = False
        self._negrita = QFont()
        self._negrita.setBold(True)
        self._gris = QColor("#5C7A69")

    # ------------------------------------------------------------------ datos
    def poner(self, correos: list, atendidos: set, agrupar: bool = False) -> None:
        self.beginResetModel()
        self.correos, self.atendidos, self.agrupar = correos, atendidos, agrupar
        self._armar()
        self.endResetModel()

    def _armar(self) -> None:
        if not self.agrupar:
            self.filas = [Fila(c, [c]) for c in self.correos]
            return
        from ..hilos import agrupar
        filas = []
        for g in agrupar(self.correos):
            clave = g[-1].id                          # el primer correo del hilo: estable aunque lleguen mas
            filas.append(Fila(g[0], g, clave=clave))
            if len(g) > 1 and clave in self.abiertos:
                filas += [Fila(c, [c], hijo=True, clave=clave) for c in g]
        self.filas = filas

    def alternar(self, fila: int) -> bool:
        """Abre o cierra la conversacion de esa fila. True si cambio algo."""
        f = self.fila(fila)
        if f is None or not (f.es_conversacion or f.hijo):
            return False
        self.beginResetModel()
        self.abiertos ^= {f.clave}
        self._armar()
        self.endResetModel()
        return True

    def abrir_todas(self, abrir: bool) -> None:
        self.beginResetModel()
        self.abiertos = {f.clave for f in self.filas if f.es_conversacion} if abrir else set()
        self._armar()
        self.endResetModel()

    def fila(self, i: int) -> Fila | None:
        return self.filas[i] if 0 <= i < len(self.filas) else None

    def correo(self, fila: int):
        f = self.fila(fila)
        return f.correo if f else None

    def grupo(self, fila: int) -> list:
        """Los correos a los que aplica una accion sobre esa fila (toda la conversacion si es cabecera)."""
        f = self.fila(fila)
        return list(f.grupo) if f else []

    def fila_de(self, correo_id: str) -> int:
        return next((i for i, f in enumerate(self.filas) if f.correo.id == correo_id and not f.hijo),
                    next((i for i, f in enumerate(self.filas) if any(c.id == correo_id for c in f.grupo)), -1))

    @property
    def conversaciones(self) -> int:
        return sum(1 for f in self.filas if not f.hijo)

    # ------------------------------------------------------------------ Qt
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.filas)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLUMNAS)

    def headerData(self, seccion, orientacion, rol=Qt.DisplayRole):
        if rol == Qt.DisplayRole and orientacion == Qt.Horizontal:
            return COLUMNAS[seccion]
        return None

    def _prioridad(self, f: Fila) -> str:
        return max((c.prioridad for c in f.grupo), key=lambda p: PESO_PRIORIDAD.get(p, 0)) if f.grupo else f.correo.prioridad

    def _estado(self, f: Fila) -> str:
        if f.es_conversacion:
            pend = sum(1 for c in f.grupo if c.id not in self.atendidos)
            if not pend:
                return "atendida"
            sin_leer = sum(1 for c in f.grupo if not c.leido)
            return f"{sin_leer} sin leer" if sin_leer else f"{pend} por atender"
        c = f.correo
        return "atendido" if c.id in self.atendidos else ("leído" if c.leido else "sin leer")

    def data(self, indice, rol=Qt.DisplayRole):
        if not indice.isValid():
            return None
        f = self.filas[indice.row()]
        c = f.correo
        col = indice.column()
        if rol == Qt.DisplayRole:
            if col == 0:
                return "" if f.hijo else NOMBRE_PRIORIDAD[self._prioridad(f)]
            if col == 1:
                asunto = ("📅 " if c.es_convocatoria else "") + c.asunto
                if f.hijo:
                    return f"      ↳ {asunto}"
                if f.es_conversacion:                     # el asunto original, sin «RE: RV:»
                    asunto = ("📅 " if c.es_convocatoria else "") + f.grupo[-1].asunto
                    return f"{'▾' if f.clave in self.abiertos else '▸'} ({len(f.grupo)})  {asunto}"
                return asunto
            if col == 2:
                if f.es_conversacion:
                    nombres = list(dict.fromkeys(_nombre(x.remitente) for x in f.grupo))
                    return ", ".join(nombres[:3]) + (f" +{len(nombres) - 3}" if len(nombres) > 3 else "")
                return c.remitente
            if col == 3:
                return c.cuenta
            if col == 4:
                return c.recibido.strftime("%d/%m/%y %H:%M")
            if col == 5:
                return self._estado(f)
            return c.motivo
        if rol == Qt.ForegroundRole:
            if col == 0 and not f.hijo:
                return QColor(COLOR_PRIORIDAD[self._prioridad(f)])
            if f.hijo:
                return self._gris
        if rol == Qt.FontRole and not f.hijo and (col == 0 or (col == 1 and any(not x.leido for x in f.grupo))):
            return self._negrita
        if rol == Qt.ToolTipRole and col in (1, 2, 6):
            if f.es_conversacion and col in (1, 2):
                return (f"Conversación de {len(f.grupo)} correos (clic en ▸ para verlos):\n"
                        + "\n".join(f"{x.recibido:%d/%m %H:%M} · {x.remitente}" for x in f.grupo[:12]))
            return c.asunto if col == 1 else (c.remitente if col == 2 else c.motivo)
        return None
