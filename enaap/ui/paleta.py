"""
Paleta de comandos (Ctrl+K): ventana flotante para buscar opciones del app, pendientes, correos
y reuniones, o crear algo escribiendo en lenguaje natural («Llamar a Juan mañana 10am»).
Se abre desde cualquier ventana de Enaap, desde el escritorio (Ctrl+K) o desde cualquier
programa (Ctrl+Alt+K).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from ..priority import normalizar
from .estilo import COLOR_PRIORIDAD, COLORS
from .iconos import pixmap
from .modernos import movimiento_reducido

ROL = Qt.UserRole + 7


@dataclass
class Opcion:
    titulo: str
    icono: str
    accion: Callable[[], None]
    detalle: str = ""
    grupo: str = "Acciones"
    atajo: str = ""
    claves: str = ""                 # palabras extra para la busqueda
    color: str = COLORS["accent"]
    orden: int = 0
    extra: dict = field(default_factory=dict)


class _Delegado(QStyledItemDelegate):
    def sizeHint(self, opt, idx):
        d = idx.data(ROL)
        return QSize(opt.rect.width(), 30 if isinstance(d, str) else 48)

    def paint(self, p: QPainter, opt, idx):
        d = idx.data(ROL)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(opt.rect).adjusted(6, 1, -6, -1)
        if isinstance(d, str):                       # cabecera de grupo
            f = QFont("Archivo")
            f.setPixelSize(11)
            f.setWeight(QFont.Bold)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 0.6)
            p.setFont(f)
            p.setPen(QColor(COLORS["text_muted"]))
            p.drawText(r.adjusted(12, 6, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, d.upper())
            p.restore()
            return
        o: Opcion = d
        sel = bool(opt.state & QStyle.State_Selected)
        if sel:
            camino = QPainterPath()
            camino.addRoundedRect(r, 12, 12)
            p.fillPath(camino, QColor("#E3F1E8"))
        cuadro = QRectF(r.left() + 10, r.center().y() - 15, 30, 30)
        camino = QPainterPath()
        camino.addRoundedRect(cuadro, 9, 9)
        fondo = QColor(o.color)
        fondo.setAlpha(34 if not sel else 52)
        p.fillPath(camino, fondo)
        p.drawPixmap(int(cuadro.left() + 6), int(cuadro.top() + 6), pixmap(o.icono, o.color, 18, 2.1))
        izq = cuadro.right() + 12
        der = r.right() - 12
        if o.atajo or sel:
            f = QFont("Archivo")
            f.setPixelSize(11)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            txt = o.atajo or "Enter ↵"
            w = QFontMetrics(f).horizontalAdvance(txt) + 14
            chip = QRectF(der - w, r.center().y() - 11, w, 22)
            camino = QPainterPath()
            camino.addRoundedRect(chip, 7, 7)
            p.fillPath(camino, QColor("#FFFFFF" if sel else "#F4F8F5"))
            p.setPen(QColor(COLORS["text_dim"]))
            p.drawText(chip, Qt.AlignCenter, txt)
            der = chip.left() - 10
        f = QFont("Archivo")
        f.setPixelSize(14)
        f.setWeight(QFont.DemiBold if sel else QFont.Medium)
        p.setFont(f)
        p.setPen(QColor(COLORS["jade_dark"] if sel else COLORS["text"]))
        fm = QFontMetrics(f)
        alto = r.height()
        ty = r.top() + (6 if o.detalle else (alto - fm.height()) / 2)
        p.drawText(QRectF(izq, ty, der - izq, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(o.titulo, Qt.ElideRight, int(der - izq)))
        if o.detalle:
            f.setPixelSize(12)
            f.setWeight(QFont.Normal)
            p.setFont(f)
            p.setPen(QColor(COLORS["text_dim"]))
            fm2 = QFontMetrics(f)
            p.drawText(QRectF(izq, ty + fm.height() + 1, der - izq, fm2.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       fm2.elidedText(o.detalle, Qt.ElideRight, int(der - izq)))
        p.restore()


class Paleta(QWidget):
    """Ventana sin bordes, siempre encima, centrada arriba en la pantalla activa."""
    ANCHO = 640

    def __init__(self, app):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.app = app
        self.n = app.n
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Enaap · Buscar")
        self.setFixedWidth(self.ANCHO + 40)

        afuera = QVBoxLayout(self)
        afuera.setContentsMargins(20, 14, 20, 26)              # espacio para la sombra
        self.caja = QFrame(objectName="caja")
        self.caja.setStyleSheet(
            "QFrame#caja { background: #FFFFFF; border: 1px solid #DCE7DE; border-radius: 20px; }"
            "QLineEdit { border: none; background: transparent; font-size: 17px; padding: 4px 2px;"
            " color: #16301F; font-family: 'Archivo', 'Segoe UI'; }"
            "QListWidget { border: none; background: transparent; outline: none; padding: 2px 4px; }"
            "QListWidget::item, QListWidget::item:selected, QListWidget::item:hover { background: transparent; }"
            "QLabel { background: transparent; }"
            "QScrollBar:vertical { background: transparent; width: 8px; margin: 4px 2px; }"
            "QScrollBar::handle:vertical { background: #CFDDD4; border-radius: 3px; min-height: 30px; }"
            "QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page"
            " { height: 0; background: transparent; }")
        sombra = QGraphicsDropShadowEffect(self.caja, blurRadius=40, xOffset=0, yOffset=12)
        sombra.setColor(QColor(13, 90, 60, 70))
        self.caja.setGraphicsEffect(sombra)
        afuera.addWidget(self.caja)

        v = QVBoxLayout(self.caja)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        cab = QHBoxLayout()
        cab.setContentsMargins(18, 14, 14, 12)
        cab.setSpacing(10)
        lupa = QLabel()
        lupa.setPixmap(pixmap("buscar", COLORS["accent"], 20, 2.2))
        self.e = QLineEdit(placeholderText="Busca una opción, un pendiente o escribe para crear…")
        self.e.textChanged.connect(lambda _: self._t.start())
        self.e.installEventFilter(self)
        esc = QLabel("Esc")
        esc.setStyleSheet("color: #6B8A78; background: #F4F8F5; border-radius: 6px; padding: 2px 7px;"
                          " font-size: 11px; font-weight: 600;")
        cab.addWidget(lupa)
        cab.addWidget(self.e, 1)
        cab.addWidget(esc)
        v.addLayout(cab)
        linea = QFrame()
        linea.setFixedHeight(1)
        linea.setStyleSheet("background: #EDF3EE;")
        v.addWidget(linea)
        self.lista = QListWidget()
        self.lista.setItemDelegate(_Delegado(self.lista))
        self.lista.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.lista.setFocusPolicy(Qt.NoFocus)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.itemClicked.connect(self._ejecutar_item)
        self.lista.setMouseTracking(True)
        self.lista.itemEntered.connect(lambda it: it.flags() & Qt.ItemIsSelectable and self.lista.setCurrentItem(it))
        v.addWidget(self.lista)
        pie = QLabel("↑↓ para moverte · Enter para elegir · escribe «mañana 10am» o «reunión jueves 15:30» para crear")
        pie.setStyleSheet("color: #6B8A78; font-size: 11px; padding: 8px 18px 10px;")
        v.addWidget(pie)

        self._t = QTimer(self, singleShot=True, interval=60, timeout=self._buscar)
        self._anim = None

    # ------------------------------------------------------------------ opciones
    def _acciones(self) -> list[Opcion]:
        a, cfg = self.app, self.n.cfg
        ops = [
            Opcion("Ir a Hoy", "hoy", lambda: a.abrir_panel("✔"), "Tus pendientes del día", "Ir a",
                   claves="pendientes checklist inicio panel"),
            Opcion("Mi agenda", "agenda", lambda: a.abrir_panel("📅"), "Calendario y reuniones", "Ir a",
                   claves="calendario semana mes"),
            Opcion("Avance", "avance", lambda: a.abrir_panel("📊"), "Racha, meta y gráficos", "Ir a",
                   claves="dashboard estadisticas racha"),
            Opcion("Recordatorios", "recordatorio", lambda: a.abrir_panel("⏰"), "Todos tus recordatorios", "Ir a"),
            Opcion("Configuración", "ajustes", lambda: a.abrir_panel("⚙"), "Perfil, correo, carpeta de red, Google",
                   "Ir a", claves="ajustes opciones preferencias cuenta"),
            Opcion("Nuevo recordatorio", "mas", lambda: a.abrir_panel("⏰"), "Con fecha, prioridad y destinos",
                   "Crear", claves="crear tarea alarma"),
            Opcion("Nueva reunión o sesión", "reunion", a.nueva_reunion, "Se sincroniza con tu agenda", "Crear",
                   claves="crear evento sesion convocatoria"),
            Opcion("Cambiar el disfraz de Enaap", "disfraz", lambda: QTimer.singleShot(0, lambda: self.mostrar("disfraz ")),
                   "Halloween, Navidad, cumpleaños, anime…", "Enaap", color="#B05CC8",
                   claves="tema traje halloween navidad avatar"),
            Opcion("Historial de atendidos", "resumen", lambda: a.abrir_historial(),
                   "Correos atendidos y tareas terminadas, día por día", "Acciones",
                   claves="historial registro atendidos hechos ayer semana bitacora"),
            Opcion("Cierre del día", "resumen", lambda: a._ofrecer_cierre(forzar=True),
                   "Lo que resolviste hoy y lo que queda para mañana", "Acciones",
                   claves="cierre resumen dia salida terminar mañana"),
            Opcion("Plan del día", "agenda", lambda: a.abrir_plan(), "Tus pendientes acomodados en los huecos libres",
                   "Crear", claves="plan dia organizar agenda huecos priorizar"),
            Opcion("Me ausento (vacaciones, licencia…)" if cfg.ausencia_estado != "activa" else "Ya volví de mi ausencia",
                   "salir", lambda: a.abrir_ausencia(), "Paso tus pendientes al equipo y te los devuelvo al volver",
                   "Crear", claves="ausencia vacaciones licencia traspaso viaje descanso volvi"),
            Opcion("Reporte semanal (Excel)", "avance", lambda: a.reporte_semanal(), "Tu semana" +
                   (", el equipo, actas y avisos" if cfg.permisos["ver_agenda_de"] else ", actas y concentración"),
                   "Crear", claves="reporte informe semana excel gerencia resumen"),
            Opcion("Copiloto de llamada (Ctrl+Alt+L)", "reunion", a.abrir_copiloto,
                   "Anota durante la llamada; al colgar queda el caso registrado", "Crear",
                   claves="llamada telefono copiloto cliente caso notas"),
            Opcion("Tarea o caso desde lo copiado (Ctrl+Alt+T)", "mas", a.capturar_portapapeles,
                   "Te pregunto si el texto copiado es una tarea o un caso", "Crear",
                   claves="portapapeles copiar pegar capturar clipboard texto caso"),
            Opcion("Kanban: mis tareas en columnas", "tablero", lambda: a.abrir_kanban(),
                   "Por hacer · En curso · Bloqueada · Hecho", "Ir a", claves="kanban columnas tablero tarjetas"),
            Opcion("Mi tiempo por proyecto", "avance", lambda: a.abrir_mi_tiempo(),
                   "En qué se te fue la semana (cronómetro)", "Acciones", claves="tiempo horas proyecto cronometro"),
            Opcion("Nuevo caso", "tablero", lambda: (a.abrir_panel(), a.panel.nuevo_caso()),
                   "Cancelación, NC, OCC, escalamiento de visita… con plazo y alerta al líder", "Crear",
                   claves="caso ticket cancelacion nc occ visita escalamiento reclamo"),
            Opcion("Casos del equipo (líderes)", "tablero", lambda: (a.abrir_panel(), a.panel._casos_equipo()),
                   "Todos los casos, filtros y bitácora en PDF / Excel", "Ir a",
                   claves="casos equipo bitacora reporte exportar pdf excel lideres"),
            Opcion("Mapa de calor de la operación", "avance", lambda: (a.abrir_panel(), a.panel.tablero._mapa())
                   if hasattr(a.panel, "tablero") else None, "Cuándo entran los casos y cuántos líderes hay",
                   "Ir a", claves="mapa calor horas dias turnos carga lideres"),
            Opcion("Pantalla en vivo de casos", "tablero", lambda: a.abrir_pantalla_vivo(),
                   "Para un monitor de la sala: por vencer, vencidos y cuenta regresiva", "Ir a",
                   claves="pantalla vivo monitor sala casos wallboard"),
            Opcion("Líder de turno", "agenda", lambda: (a.abrir_panel(), a.panel.tablero._turnos())
                   if hasattr(a.panel, "tablero") else None, "Quién recibe los casos fuera del horario del líder",
                   "Acciones", claves="turno guardia lider casos horario"),
            Opcion("Líderes autorizados", "ajustes", lambda: a.abrir_autorizados(),
                   "Quiénes pueden usar el perfil Supervisor o Ejecutivo", "Acciones",
                   claves="lideres autorizados perfil supervisor ejecutivo permisos"),
            Opcion("Tipos de caso y plantillas", "ajustes", lambda: (a.abrir_panel(), a.panel._tipos_caso()),
                   "Plazos y plantillas de cada tipo", "Acciones", claves="caso tipos plazo plantilla"),
            Opcion("Matriz urgente / importante", "hoy", lambda: a.abrir_vista("matriz"),
                   "Hacer ya · planificar · delegar · descartar", "Ir a", claves="matriz eisenhower urgente importante"),
            Opcion("Objetivos de la semana", "avance", lambda: a.abrir_vista("objetivos"),
                   "Hasta 5, con tareas vinculadas y avance", "Ir a", claves="objetivos metas semana okr"),
            Opcion("Expedientes y documentos", "resumen", lambda: a.abrir_vista("expedientes"),
                   "Todo lo de un mismo Exp., Oficio, Memo, HR…", "Ir a",
                   claves="expediente oficio memorando informe hoja ruta resolucion documento"),
            Opcion("Mi jornada (entradas y salidas)", "agenda", lambda: a.abrir_vista("jornada"),
                   "Registro aproximado del mes, solo para ti", "Acciones", claves="jornada horas entrada salida asistencia"),
            Opcion("Enviarme el resumen del día por correo", "correo", lambda: a.enviar_resumen_correo(forzar=True),
                   "Pendientes, compromisos y reuniones de hoy", "Acciones", claves="resumen correo celular email dia"),
            Opcion("Agenda de la semana en PDF", "agenda", lambda: a.agenda_pdf(),
                   "Una página para imprimir o enviar", "Crear", claves="pdf imprimir agenda semana"),
            Opcion("Anotar acta de reunión", "resumen", a.abrir_acta, "Acuerdos y tareas de la última reunión",
                   "Crear", claves="acta acuerdos minuta reunion tareas"),
            Opcion("Mostrar u ocultar a Enaap", "ocultar", a._alternar_avatar, "El avatar del escritorio", "Enaap",
                   claves="avatar mascota esconder"),
            Opcion("Traer a Enaap al frente", "panel", a._traer_avatar, "", "Enaap", claves="avatar mascota"),
            Opcion("Salir de Enaap", "salir", a.salir, "Cierra el agente", "Enaap", color=COLORS["danger"],
                   claves="cerrar apagar"),
        ]
        if cfg.puede("correo"):
            ops[4:4] = [
                Opcion("Correos", "correo", lambda: a.abrir_panel("✉"), "Todos los correos, filtro y Excel", "Ir a",
                       claves="mail bandeja thunderbird outlook"),
                Opcion("Resumen del día", "resumen", lambda: a.abrir_panel("☀"), "Tus últimos 20 correos", "Ir a"),
            ]
            ops.append(Opcion("Resumen de opcionales de la semana", "resumen", a.abrir_resumen_opcionales,
                              "Comunicados y correos en copia, con lo importante resaltado", "Acciones",
                              claves="opcionales comunicados copia resumen semana"))
            ops.append(Opcion("Tiempos de respuesta", "avance", lambda: a.abrir_tiempos_respuesta(),
                              "Cuánto tardas en atender por remitente o área", "Acciones",
                              claves="tiempo respuesta demora remitente area sla"))
            ops.append(Opcion("Revisar correo ahora", "refrescar", self.n.revisar_correo, "Lee de nuevo tus buzones",
                              "Acciones", claves="actualizar refrescar mail"))
        # bloques de concentracion
        if self.n.foco:
            resto = max(0, int((self.n.foco["fin"] - datetime.now()).total_seconds() // 60))
            ops.insert(0, Opcion("Terminar concentración", "foco", lambda: a.concentrarse(),
                                 f"Quedan {resto} min · te muestro los avisos guardados", "Concentración",
                                 color="#3E7CB1", claves="foco concentrar pomodoro parar"))
        else:
            for k, m in enumerate(sorted({cfg.foco_minutos, 25, 50, 90})):
                ops.insert(k, Opcion(f"Concentrarme {m} min", "foco", lambda m=m: a.n.iniciar_foco(m),
                                     "Enaap guarda los avisos no críticos hasta que termines", "Concentración",
                                     color="#3E7CB1", claves="foco concentrar pomodoro enfocar silencio"))
        if cfg.permisos["ver_agenda_de"]:
            ops.insert(5, Opcion("Enviar aviso al equipo", "enviado", a.enviar_aviso,
                                 "Mensaje en el globo de Enaap de cada persona", "Crear",
                                 claves="aviso comunicado mensaje equipo anuncio"))
            ops.insert(6, Opcion("Tablero del equipo", "tablero", lambda: a.abrir_panel("📋"),
                                 "Carga por persona, vencidos y balanceo", "Ir a",
                                 claves="dashboard equipo carga supervisor balancear"))
            ops.insert(7, Opcion("Agenda del equipo", "equipo", lambda: a.abrir_panel("👥"),
                                 "Ver y reasignar tareas", "Ir a", claves="reasignar equipo usuarios"))
        ops += [
            Opcion("Mis notas", "resumen", lambda: a.abrir_notas(), "Notas rápidas; conviértelas en tarea",
                   "Acciones", claves="notas apuntes libreta"),
            Opcion("Plantillas de tareas", "tablero", lambda: a.abrir_plantillas_tareas(),
                   "Procesos que se repiten (cierre de mes…) repartidos al equipo", "Crear",
                   claves="plantilla tareas proceso cierre mes repartir"),
            Opcion("Reto de la semana", "avance", lambda: a.abrir_retos(), "Tu avance y el del equipo", "Acciones",
                   claves="reto desafio competencia premio campeon"),
            Opcion("Plantillas de respuesta", "correo", lambda: a.abrir_plantillas_respuesta(),
                   "Textos frecuentes con {nombre} y {fecha}", "Acciones", claves="plantilla respuesta correo texto"),
        ]
        texto = self._portapapeles()
        if texto:
            linea = texto.strip().splitlines()[0][:70]
            ops.insert(0, Opcion("Crear desde lo copiado", "mas", lambda t=texto: self._crear_copiado(t),
                                 f"«{linea}»", "Crear", claves="portapapeles copiado pegar clipboard"))
        return ops

    @staticmethod
    def _portapapeles() -> str:
        from PySide6.QtWidgets import QApplication
        t = (QApplication.clipboard().text() or "").strip()
        return t if 3 <= len(t) <= 4000 else ""

    def _crear_copiado(self, texto: str):
        from ..lenguaje import interpretar
        lineas = [x.strip() for x in texto.splitlines() if x.strip()]
        i = interpretar(lineas[0][:160])
        destinos = ["local"] + (["red"] if self.n.cfg.carpeta_red else [])
        detalle = texto if len(lineas) > 1 or len(lineas[0]) > 160 else ""
        self.n.crear(i.titulo[:160] or lineas[0][:160], destinos, prioridad=i.prioridad, repetir=i.repetir,
                     fecha=i.fecha.isoformat() if i.fecha and i.con_hora else None, detalle=detalle[:4000])
        self.app.overlay.decir(f"Creé el pendiente desde lo copiado: <b>{i.titulo[:60]}</b>"
                               + (f" · {i.descripcion}" if i.descripcion else ""), 5)

    def _globales(self) -> list[Opcion]:
        """Busqueda global: notas, actas, avisos, correos ya atendidos y tareas hechas."""
        a, n = self.app, self.n
        ops = []
        for nota in n.notas().items[:200]:
            ops.append(Opcion(nota["texto"].splitlines()[0][:90], "resumen", lambda x=nota: a.abrir_notas(x["id"]),
                              f"Nota · {nota['fecha'][8:10]}/{nota['fecha'][5:7]} · Enter la abre", "Notas",
                              color="#7A4FC9", claves=nota["texto"]))
        for acta in reversed(n.indice_actas().actas[-200:]):
            ops.append(Opcion(f"Acta: {acta['titulo']}", "resumen", lambda x=acta: self._abrir_archivo(x["archivo"]),
                              f"{acta['inicio'][8:10]}/{acta['inicio'][5:7]} · {len(acta.get('tareas', []))} tarea(s)",
                              "Actas", color="#3E7CB1", claves="acta " + " ".join(t["titulo"] for t in acta.get("tareas", []))))
        for av in list(getattr(n, "avisos_pendientes", [])) + list(getattr(n, "avisos_enviados", [])):
            ops.append(Opcion(av["texto"][:90], "enviado", lambda x=av: a.overlay.decir(
                f"<b>📣 {x.get('de_nombre', '')}</b><br>{x['texto']}", 10), f"Aviso de {av.get('de_nombre', '')} · "
                f"{av.get('creado', '')[8:10]}/{av.get('creado', '')[5:7]}", "Avisos", color="#C6821E", claves="aviso"))
        if n.cfg.puede("correo"):
            pendientes = {c.id for c in n.correos_pendientes()}
            for c in n.correos[:1500]:
                if c.id in pendientes:
                    continue
                ops.append(Opcion(c.asunto or "(sin asunto)", "correo", lambda c=c: n.abrir_correo(c),
                                  f"{c.remitente} · {c.recibido:%d/%m} · atendido", "Correos atendidos",
                                  color=COLORS["text_muted"],
                                  claves=" ".join([c.remitente, " ".join(c.expedientes or []), (c.cuerpo or "")[:400]])))
        for r in n.agenda.mis_recordatorios():
            if r.estado == "hecho":
                ops.append(Opcion(r.titulo, "check", lambda r=r: n.completar(r, False),
                                  f"Hecho {(r.hecho_en or '')[8:10]}/{(r.hecho_en or '')[5:7]} · Enter lo reabre",
                                  "Hechos", color=COLORS["text_muted"],
                                  claves=" ".join([r.detalle or "", r.proyecto or ""]
                                                  + [c.get("texto", "") for c in r.bitacora or []])))
        leidos = {c.id for c in n.correos}
        for cid, d in list(n.registro.datos.items())[-3000:]:          # atendidos antiguos (ya no se leen)
            if cid in leidos:
                continue
            ops.append(Opcion(d.get("asunto") or "(sin asunto)", "correo", lambda: a.abrir_historial(),
                              f"{d.get('remitente', '')} · atendido el {d.get('fecha', '')[8:10]}/{d.get('fecha', '')[5:7]}"
                              " · Enter abre el historial", "Correos atendidos", color=COLORS["text_muted"],
                              claves=d.get("remitente", "")))
        try:
            from ..expedientes import agrupar
            exps = agrupar(n.correos, n.agenda.mis_recordatorios(), [], {})
        except Exception:
            exps = {}
        for k, g in exps.items():
            ops.append(Opcion(k, "resumen", lambda k=k: a.abrir_vista("expedientes", k),
                              f"{len(g['correos'])} correo(s) · {len(g['tareas'])} tarea(s) · Enter muestra todo",
                              "Expedientes", color="#7A4FC9", claves="expediente " + k))
        for p in n.plantillas_respuesta().items:
            ops.append(Opcion(f"Plantilla: {p['nombre']}", "correo", lambda p=p: self._copiar_plantilla(p),
                              "Enter la copia (con la fecha de hoy) para pegarla", "Plantillas", claves=p["texto"]))
        return ops

    def _copiar_plantilla(self, p):
        from PySide6.QtWidgets import QApplication
        from ..plantillas_respuesta import completar
        QApplication.clipboard().setText(completar(p["texto"], None, self.n.cfg.nombre_visible))
        self.app.overlay.decir(f"Copié la plantilla «{p['nombre']}»: pégala con Ctrl+V.", 4)

    @staticmethod
    def _abrir_archivo(ruta: str):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))

    def _datos(self) -> list[Opcion]:
        """Pendientes, reuniones y correos para buscar por texto."""
        a = self.app
        ops = []
        for r in self.n.recordatorios():
            if not r.pendiente:
                continue
            cuando = r.inicio_dt.strftime("%d/%m %H:%M") if r.inicio_dt else "sin hora"
            ops.append(Opcion(r.titulo, "reunion" if r.es_reunion else "recordatorio",
                              lambda r=r: self._completar(r), f"{cuando} · Enter lo marca como hecho",
                              "Pendientes", color=COLOR_PRIORIDAD.get(r.prioridad, COLORS["accent"]),
                              claves=" ".join([r.detalle or "", r.proyecto or "", r.bloqueado_por or ""]
                                              + [c.get("texto", "") for c in r.bitacora or []])))
        ahora = datetime.now()
        for ev in self.n.eventos_externos():
            if ev["inicio"] < ahora - timedelta(hours=1) or ev["inicio"] > ahora + timedelta(days=14):
                continue
            ops.append(Opcion(ev["titulo"], "agenda", lambda: a.abrir_panel("📅"),
                              f"{ev['inicio']:%d/%m %H:%M} · {ev.get('fuente', '').capitalize()}", "Agenda",
                              color="#3E7CB1"))
        for x in getattr(self.n, "seguimientos", []):
            ops.append(Opcion(f"Insistir: {x.asunto}", "enviado", lambda x=x: self.n.insistir(x.id),
                              f"{x.destino} · {x.dias} días hábiles sin respuesta · Enter redacta el seguimiento",
                              "Esperando respuesta", color=COLORS["warning"], claves="seguimiento insistir enviado"))
        if self.n.cfg.puede("correo"):
            for c in self.n.correos_pendientes()[:400]:
                ops.append(Opcion(c.asunto or "(sin asunto)", "correo", lambda c=c: self.n.abrir_correo(c),
                                  f"{c.remitente} · Enter abre el correo", "Correos",
                                  color=COLOR_PRIORIDAD.get(c.prioridad, COLORS["accent"]),
                                  claves=" ".join([c.remitente, " ".join(c.expedientes or []), (c.cuerpo or "")[:600]])))
        return ops

    def _disfraces(self) -> list[Opcion]:
        from .temas import disponibles
        a = self.app
        actual = self.n.cfg.tema_avatar
        ops = [Opcion("Disfraz automático según la fecha", "disfraz", lambda: a.poner_tema("auto"),
                      "Halloween, Navidad, cumpleaños, quincena, noche…", "Disfraces", color="#B05CC8",
                      claves="disfraz tema auto", atajo="actual" if actual == "auto" else ""),
               Opcion("Sin disfraz", "disfraz", lambda: a.poner_tema("ninguno"), "Enaap normal", "Disfraces",
                      color="#B05CC8", claves="disfraz tema ninguno normal",
                      atajo="actual" if actual == "ninguno" else "")]
        for t in disponibles(self.n.cfg):
            ops.append(Opcion(f"Disfraz: {t.nombre}", "disfraz", lambda k=t.clave: a.poner_tema(k), t.grupo,
                              "Disfraces", color="#B05CC8", claves="disfraz tema traje",
                              atajo="actual" if actual == t.clave else ""))
        return ops

    def _completar(self, r):
        self.n.completar(r, True)
        self.app.overlay.decir(f"¡Listo! Marqué «{r.titulo}» como hecho.", 4)

    def _foco_escrito(self, texto: str) -> list[Opcion]:
        """«concentrar 40», «foco 1 hora», «pomodoro»."""
        import re
        t = normalizar(texto)
        if not re.match(r"^(concentr|enfoc|foco|pomodoro)", t):
            return []
        m = re.search(r"(\d+)\s*(h|hora)?", t)
        minutos = (int(m.group(1)) * (60 if m.group(2) else 1)) if m else self.n.cfg.foco_minutos
        minutos = max(5, min(240, minutos))
        return [Opcion(f"Concentrarme {minutos} min", "foco", lambda: self.n.iniciar_foco(minutos),
                       "Enaap guarda los avisos no críticos hasta que termines", "Concentración",
                       color="#3E7CB1", atajo="Enter ↵")]

    def _crear(self, texto: str) -> list[Opcion]:
        from ..lenguaje import interpretar
        from ..notas import es_nota
        nota = es_nota(texto)
        if nota:
            def guardar_nota():
                self.n.notas().agregar(nota)
                self.app.overlay.decir(f"📝 Nota guardada: <b>{nota[:60]}</b>", 3)
            return [Opcion(f"Guardar nota «{nota[:60]}»", "resumen", guardar_nota, "Búscala luego en Ctrl+K", "Crear",
                           color="#7A4FC9", atajo="Enter ↵")]
        i = interpretar(texto)
        if not i.titulo:
            return []
        destinos = ["local"] + (["red"] if self.n.cfg.carpeta_red else [])
        ops = []

        def crear_rec():
            fecha = i.fecha.isoformat() if i.fecha and i.con_hora else None
            self.n.crear(i.titulo, destinos, prioridad=i.prioridad, fecha=fecha, repetir=i.repetir, proyecto=i.proyecto)
            self.app.overlay.decir(f"Anotado: <b>{i.titulo}</b>" + (f" · {i.descripcion}" if i.descripcion else ""), 4)

        def crear_reunion():
            ini = i.fecha if i.fecha and i.con_hora else (datetime.now() + timedelta(hours=1)).replace(minute=0)
            self.n.nueva_reunion(i.titulo, ini, ini + timedelta(hours=1), 15, destinos,
                                 prioridad=i.prioridad if i.prioridad != "media" else "alta", repetir=i.repetir,
                                 proyecto=i.proyecto)
            self.app.overlay.decir(f"Reunión creada: <b>{i.titulo}</b> · {ini:%d/%m %H:%M}", 4)

        desc = i.descripcion or "pendiente de hoy"
        parecidas = [] if i.es_reunion else self.n.similares(i.titulo)
        if parecidas:
            desc = f"⚠ ya tienes «{parecidas[0].titulo[:40]}» · " + desc
        if i.es_reunion:
            ops.append(Opcion(f"Crear reunión «{i.titulo}»", "reunion", crear_reunion, desc, "Crear", atajo="Enter ↵"))
            ops.append(Opcion(f"Crear recordatorio «{i.titulo}»", "recordatorio", crear_rec, desc, "Crear"))
        else:
            ops.append(Opcion(f"Crear «{i.titulo}»", "mas", crear_rec, desc, "Crear", atajo="Enter ↵"))
            if i.con_hora:
                ops.append(Opcion(f"Crear como reunión «{i.titulo}»", "reunion", crear_reunion, desc, "Crear"))
        return ops

    # ------------------------------------------------------------------ busqueda
    def _buscar(self):
        texto = self.e.text().strip()
        q = normalizar(texto)
        grupos: dict[str, list[tuple[int, Opcion]]] = {}
        if not q:
            for o in self._acciones():
                grupos.setdefault(o.grupo, []).append((0, o))
            if "Concentración" in grupos:               # sin texto: solo la opcion habitual
                grupos["Concentración"] = [x for x in grupos["Concentración"]
                                           if str(self.n.cfg.foco_minutos) in x[1].titulo
                                           or x[1].titulo.startswith("Terminar")][:1] or grupos["Concentración"][:1]
            pend = [o for o in self._datos() if o.grupo == "Pendientes"][:5]
            if pend:
                grupos["Pendientes"] = [(0, o) for o in pend]
        else:
            palabras = q.split()
            for o in self._acciones() + self._datos() + self._disfraces() + self._globales():
                heno = normalizar(f"{o.titulo} {o.detalle} {o.claves}")
                if all(p in heno for p in palabras):
                    tit = normalizar(o.titulo)
                    puntos = (0 if tit.startswith(q) else 1 if q in tit else 2)
                    grupos.setdefault(o.grupo, []).append((puntos, o))
            foco = self._foco_escrito(texto)
            if foco:
                grupos["Concentración"] = [(-1, o) for o in foco] + [
                    x for x in grupos.get("Concentración", []) if x[1].titulo != foco[0].titulo]
            crear = [] if foco else self._crear(texto)
            # si nada coincide, crear va primero
            if crear:
                if grupos:
                    grupos["Crear"] = [(9, o) for o in crear]
                else:
                    grupos = {"Crear": [(0, o) for o in crear]}
        orden = ["Crear", "Concentración", "Disfraces", "Esperando respuesta", "Ir a", "Pendientes", "Agenda",
                 "Correos", "Expedientes", "Notas", "Actas", "Avisos", "Plantillas", "Correos atendidos", "Hechos", "Acciones", "Enaap"]
        if q and "Crear" in grupos and len(grupos) > 1:
            orden = orden[1:] + ["Crear"]
        if not q:
            orden = ["Concentración"] + [g for g in orden if g != "Concentración"]
        self.lista.setUpdatesEnabled(False)
        self.lista.clear()
        for g in sorted(grupos, key=lambda g: orden.index(g) if g in orden else 99):
            cab = QListWidgetItem()
            cab.setData(ROL, g)
            cab.setFlags(Qt.NoItemFlags)
            self.lista.addItem(cab)
            limite = 30 if g == "Disfraces" else (8 if q else 20)
            for _, o in sorted(grupos[g], key=lambda x: x[0])[:limite]:
                it = QListWidgetItem()
                it.setData(ROL, o)
                self.lista.addItem(it)
        self.lista.setUpdatesEnabled(True)
        if self.lista.count() == 0:
            cab = QListWidgetItem()
            cab.setData(ROL, "Sin resultados")
            cab.setFlags(Qt.NoItemFlags)
            self.lista.addItem(cab)
        self._mover(0, desde=-1)
        self._ajustar_alto()

    def _ajustar_alto(self):
        alto = sum(self.lista.sizeHintForIndex(self.lista.model().index(i, 0)).height()
                   for i in range(self.lista.count()))
        self.lista.setFixedHeight(min(430, alto + 8))
        self.adjustSize()

    def _mover(self, paso: int, desde: int | None = None):
        n = self.lista.count()
        i = self.lista.currentRow() if desde is None else desde
        for _ in range(n):
            i = (i + (paso or 1)) % max(1, n)
            it = self.lista.item(i)
            if it and it.flags() & Qt.ItemIsSelectable:
                self.lista.setCurrentItem(it)
                self.lista.scrollToItem(it)
                return

    def _ejecutar_item(self, it: QListWidgetItem | None):
        o = it.data(ROL) if it else None
        if not isinstance(o, Opcion):
            return
        self.ocultar()
        QTimer.singleShot(0, o.accion)

    # ------------------------------------------------------------------ teclado y foco
    def eventFilter(self, obj, ev):
        if obj is self.e and ev.type() == QEvent.KeyPress:
            k = ev.key()
            if k == Qt.Key_Down:
                self._mover(1)
                return True
            if k == Qt.Key_Up:
                self._mover(-1)
                return True
            if k in (Qt.Key_Return, Qt.Key_Enter):
                if self._t.isActive():
                    self._t.stop()
                    self._buscar()
                self._ejecutar_item(self.lista.currentItem())
                return True
            if k == Qt.Key_Escape:
                self.ocultar()
                return True
        return super().eventFilter(obj, ev)

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.ActivationChange and not self.isActiveWindow() and self.isVisible():
            QTimer.singleShot(120, lambda: not self.isActiveWindow() and self.ocultar())

    # ------------------------------------------------------------------ mostrar
    def alternar(self):
        if self.isVisible():
            self.ocultar()
        else:
            self.mostrar()

    def mostrar(self, texto: str = ""):
        self.e.setText(texto)
        self._buscar()
        pant = QGuiApplication.screenAt(self.cursor().pos()) or QGuiApplication.primaryScreen()
        g = pant.availableGeometry()
        x = g.x() + (g.width() - self.width()) // 2
        y = g.y() + int(g.height() * 0.16)
        fin = QRect(x, y, self.width(), self.height())
        self.setWindowOpacity(0.0 if not movimiento_reducido() else 1.0)
        self.setGeometry(fin.translated(0, -12))
        self.show()
        self.raise_()
        self.activateWindow()
        _forzar_primer_plano(self)
        self.e.setFocus()
        if movimiento_reducido():
            self.move(fin.topLeft())
            return
        self._anim = QPropertyAnimation(self, b"windowOpacity", self, duration=160, startValue=0.0, endValue=1.0)
        self._anim.start()
        m = QPropertyAnimation(self, b"pos", self, duration=200, easingCurve=QEasingCurve.OutCubic,
                               startValue=fin.topLeft() + _p(0, -12), endValue=fin.topLeft())
        m.start(QPropertyAnimation.DeleteWhenStopped)

    def ocultar(self):
        self.hide()


def _p(x, y):
    from PySide6.QtCore import QPoint
    return QPoint(x, y)


def _forzar_primer_plano(w: QWidget) -> None:
    """Windows no deja robar el foco a un proceso en segundo plano; con el atajo global
    la tecla ya la presiono el usuario, asi que se permite con AttachThreadInput."""
    import sys
    if sys.platform != "win32":
        return
    try:
        import ctypes
        u = ctypes.windll.user32
        hwnd = int(w.winId())
        actual = u.GetForegroundWindow()
        hilo_fg = u.GetWindowThreadProcessId(actual, None)
        hilo = ctypes.windll.kernel32.GetCurrentThreadId()
        if hilo_fg != hilo:
            u.AttachThreadInput(hilo_fg, hilo, True)
            u.SetForegroundWindow(hwnd)
            u.SetFocus(hwnd)
            u.AttachThreadInput(hilo_fg, hilo, False)
        else:
            u.SetForegroundWindow(hwnd)
    except Exception:
        pass
