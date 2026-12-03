"""Punto de entrada del Agente Enaap."""

from __future__ import annotations

import html
import os
from .feriados import es_habil
import random
import threading
import sys
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QLockFile, Qt, QTimer
from PySide6.QtGui import QAction, QFontDatabase, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QMenu, QMessageBox,
                               QScrollArea, QSystemTrayIcon, QVBoxLayout)

from .config import NOMBRE_PERFIL, PERFILES, Config, dir_datos
from .core import Nucleo
from .models import NOMBRE_PRIORIDAD
from .storage import CarpetaCompartida
from .ui.ajustes import FormAjustes
from .ui.estilo import QSS
from .ui.overlay import Overlay
from .ui.panel import Panel


def ruta_asset(nombre: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    p = base / "enaap" / "assets" / nombre
    return str(p if p.exists() else Path(__file__).resolve().parent / "assets" / nombre)


class Asistente(QDialog):
    """Primer inicio: nombre, perfil, carpeta de red (\\\\10.10.100.12\\...) y correo."""

    def __init__(self, cfg: Config):
        super().__init__()
        self.setWindowTitle("Bienvenido al Agente Enaap")
        self.setWindowIcon(QIcon(ruta_asset("enaap.ico")))
        self.setStyleSheet(QSS)
        self.resize(720, 760)
        v = QVBoxLayout(self)
        cab = QHBoxLayout()
        img = QLabel()
        img.setPixmap(QPixmap(ruta_asset("enaap_feliz.png")).scaled(96, 96, Qt.KeepAspectRatio,
                                                                      Qt.SmoothTransformation))
        cab.addWidget(img)
        from .ui.estilo import encabezado
        txt = QLabel(encabezado("¡Hola! Soy Enaap", "Te ayudaré con tus correos, recordatorios y la agenda del equipo. "
                                "Cuéntame quién eres y dónde está la carpeta compartida."), wordWrap=True)
        cab.addWidget(txt, 1)
        v.addLayout(cab)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QScrollArea.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.form = FormAjustes(cfg, asistente=True)
        self.form.guardado.connect(lambda _: self.accept())
        sc.setWidget(self.form)
        v.addWidget(sc)


class App:
    def __init__(self, qapp: QApplication):
        self.qapp = qapp
        for f in ("Archivo-Regular.ttf", "Archivo-SemiBold.ttf", "Archivo-ExtraBold.ttf"):
            QFontDatabase.addApplicationFont(ruta_asset(f))
        self.icono = QIcon(ruta_asset("enaap.ico"))
        qapp.setWindowIcon(self.icono)
        qapp.setQuitOnLastWindowClosed(False)

        self.cfg = Config.cargar()
        if not self.cfg.configurado:
            if Asistente(self.cfg).exec() != QDialog.Accepted:
                sys.exit(0)
            self.cfg = Config.cargar()
        self._aplicar_roles_fijados()

        self.n = Nucleo(self.cfg)
        self.overlay = Overlay(self.cfg.tam_avatar)
        self._reunion_actual = None                 # silencio durante reuniones
        self._cola_reunion: list[str] = []
        self._decir_original = self.overlay.decir
        self.overlay.decir = self._decir_filtrado
        self.panel = Panel(self.n, self.icono)
        self.panel.ajustes_cambiados = self._ajustes_cambiados
        self._iniciar_actualizaciones()
        self._ultimo_estado = None
        self._cola_foco: list = []
        self._seg_pendiente: list = []
        self._diferidos: list = []          # avisos y actas que esperan a que termine la concentracion
        self._urgentes_vistos: set | None = None   # correos criticos ya conocidos (para reaccionar a los nuevos)
        self._pendientes_antes: int | None = None
        self._ultimo_error = ""
        self._espera_google = None

        from .atajos import AtajosGlobales
        from .ui.paleta import Paleta
        self.paleta = Paleta(self)
        self.panel.pedir_paleta.connect(self.abrir_paleta)
        self.panel.pedir_reporte.connect(lambda: self.reporte_semanal(self.panel))
        self.panel.pedir_plan.connect(lambda: self.abrir_plan(self.panel))
        self.panel.pedir_historial.connect(lambda: self.abrir_historial(self.panel))
        self.panel.pedir_plantillas.connect(lambda: self.abrir_plantillas_respuesta(self.panel))
        self.panel.pedir_retos.connect(lambda: self.abrir_retos(self.panel))
        self.panel.pedir_plantillas_tareas.connect(lambda: self.abrir_plantillas_tareas(self.panel))
        self.panel.pedir_ausencia.connect(lambda: self.abrir_ausencia(self.panel))
        self.barra = None
        self.atajos = AtajosGlobales()
        self.atajos.activado.connect(lambda origen: self.capturar_portapapeles() if origen == "capturar"
                                     else self.abrir_copiloto() if origen == "llamada" else self.abrir_paleta())
        self.atajos.iniciar()
        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence("Ctrl+K"), self.overlay, activated=self.abrir_paleta)

        self._bandeja()
        self._conectar()
        self.overlay.posicion_inicial(self.cfg.posicion)
        self.overlay.show()
        self.n.iniciar()

        self._tema_actual = None
        self._aplicar_tema(anunciar=False)
        self._cargar_modulos_disfraz()
        self.t_tema = QTimer(timeout=self._aplicar_tema, interval=10 * 60_000)   # cambia a medianoche, de noche…
        self.t_tema.start()
        self.t_reporte = QTimer(timeout=lambda: (self._ofrecer_reporte(), self._ofrecer_plan(), self._ofrecer_cierre()),
                                interval=10 * 60_000)
        QTimer.singleShot(45_000, self._ofrecer_plan)
        self.t_reporte.start()
        self.t_charla = QTimer(timeout=self._charla, interval=15 * 60_000)
        self.t_charla.start()
        self._alerta_bandeja = None
        self.t_bandeja = QTimer(timeout=self._actualizar_bandeja, interval=30_000)   # punto de alerta en el icono
        self.t_bandeja.start()
        QTimer.singleShot(5_000, self._actualizar_bandeja)
        QTimer.singleShot(1200, self._saludo)

    # ------------------------------------------------------------------
    def _aplicar_roles_fijados(self):
        if not self.cfg.carpeta_red:
            return
        from . import autorizados as AU
        try:
            red = CarpetaCompartida(self.cfg.carpeta_red)
            fijo = red.roles_fijados().get(self.cfg.usuario)
            lista = AU.leer(red.raiz) if red.raiz and red.disponible else None
        except OSError:
            fijo, lista = None, None
        if fijo in PERFILES and fijo != self.cfg.perfil:
            self.cfg.perfil = fijo
            self.cfg.guardar()
        establecido = self.cfg.perfil_establecido or fijo or "agente"
        valido = AU.perfil_valido(lista, self.cfg.usuario, self.cfg.perfil, establecido)
        if valido != self.cfg.perfil:                     # intento de perfil de lider sin autorizacion
            intentado = self.cfg.perfil
            self.cfg.perfil = valido
            self.cfg.guardar()
            QMessageBox.warning(None, "Agente Enaap",
                                f"No estás en la lista de líderes autorizados para el perfil "
                                f"«{NOMBRE_PERFIL.get(intentado, intentado)}».\n\nEnaap rechazó la conexión con ese "
                                f"perfil y volvió a tu perfil establecido: «{NOMBRE_PERFIL.get(valido, valido)}».\n\n"
                                "Si debes ser líder, pide al ejecutivo que te agregue en «Líderes autorizados».")
        if self.cfg.perfil_establecido != self.cfg.perfil:
            self.cfg.perfil_establecido = self.cfg.perfil
            self.cfg.guardar()
        if hasattr(self, "n"):
            self.n._autorizados = lista

    def _bandeja(self):
        self.tray = QSystemTrayIcon(self.icono)
        self.tray.setToolTip("Agente Enaap")
        self.menu = QMenu()
        self.menu.setStyleSheet(QSS)
        acciones = [("Abrir panel", self.abrir_panel),
                    ("Buscar o crear…  (Ctrl+Alt+K)", self.abrir_paleta),
                    ("Nuevo recordatorio…", lambda: self.abrir_panel("⏰")),
                    ("Tarea o caso desde lo copiado  (Ctrl+Alt+T)", self.capturar_portapapeles),
                    ("Copiloto de llamada  (Ctrl+Alt+L)", self.abrir_copiloto),
                    ("Mostrar / ocultar a Enaap", self._alternar_avatar),
                    ("Traer a Enaap aquí", self._traer_avatar),
                    (None, None),
                    ("Revisar correo ahora", self.n.revisar_correo),
                    ("Sincronizar carpeta de red", self.n.sincronizar),
                    (None, None),
                    ("Salir", self.salir)]
        for texto, fn in acciones:
            if texto is None:
                self.menu.addSeparator()
                continue
            a = QAction(texto, self.menu)
            a.triggered.connect(fn)
            self.menu.addAction(a)
            if fn == self.abrir_paleta:
                self._accion_foco = QAction(f"Concentrarme {self.cfg.foco_minutos} min", self.menu)
                self._accion_foco.triggered.connect(lambda: self.concentrarse())
                self.menu.addAction(self._accion_foco)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda r: self.abrir_panel() if r == QSystemTrayIcon.DoubleClick else None)
        self.tray.show()

    def _conectar(self):
        n, ov = self.n, self.overlay
        n.recordar.connect(self._recordar)
        n.decir.connect(lambda t, s: None if self.n.foco else ov.decir(html.escape(t).replace("\n", "<br>"), s))
        n.animo_cambio.connect(self._animo)
        n.resumen_listo.connect(self._resumen)
        n.asignados.connect(self._asignados)
        n.comentados.connect(self._comentados)
        n.delegados_listos.connect(self._delegados_listos)
        n.escalados.connect(self._escalados)
        n.aprobacion_resuelta.connect(self._aprobacion_resuelta)
        n.caso_alerta.connect(self._caso_alerta)
        n.perfil_revocado.connect(self._perfil_revocado)
        n.reconocido.connect(self._reconocido)
        n.espera_clave.connect(self._espera_clave)
        n.sugerir_google.connect(self._sugerir_google)
        n.racha_evento.connect(self._racha)
        n.google_url.connect(self._google_url)
        n.google_conectado.connect(self._google_resultado)
        n.error.connect(self._error)
        ov.abrir_panel.connect(self.abrir_panel)
        ov.pedir_menu.connect(lambda p: self.menu.exec(p))
        ov.pedir_barra.connect(self.mostrar_barra)
        n.seguimiento_aviso.connect(self._seguimiento_aviso)
        n.foco_cambio.connect(self._foco_cambio)
        n.preparar_reunion.connect(self._preparar_reunion)
        n.aviso_recibido.connect(self._aviso_recibido)
        n.correos_cambio.connect(self._correos_cambio)
        n.reto_ganado.connect(self._reto_ganado)
        n.correo_volvio.connect(self._correo_volvio)
        n.compromisos_hoy.connect(self._compromisos_hoy)
        n.ofrecer_acta.connect(self._ofrecer_acta)
        ov.interaccion.connect(self._interaccion)
        ov.globo.accion.connect(self._accion_globo)
        self.qapp.aboutToQuit.connect(self._guardar_posicion)

    # ------------------------------------------------------------------ reacciones
    def _saludo(self):
        nombre = html.escape(self.cfg.nombre_visible)
        a = self.n.recalcular_animo()
        self.overlay.celebrar()
        self.overlay.decir(f"¡Hola, <b>{nombre}</b>! Perfil {NOMBRE_PERFIL[self.cfg.perfil]}.<br>"
                           f"{html.escape(a.frase)}<br><small>Doble clic para abrir mi panel.</small>", 8)
        g = self.n.google
        if self.n.google_modo == "api" and not g.conectado():
            QTimer.singleShot(9000, lambda: self.overlay.decir(
                "¿Conecto tu Google Calendar? Solo tienes que entrar con tu Gmail.", 0,
                [("conectar_google", "Conectar"), ("cerrar", "Luego")]))

    def _sonar(self, nombre: str):
        from . import sonidos
        if not self.n.foco or nombre == "alerta":
            sonidos.tocar(self.cfg, nombre)

    def _recordar(self, rec):
        if self.n.foco and rec.prioridad != "critica":      # concentrado: se guarda para despues
            self._cola_foco.append(rec)
            return
        self._sonar("campana")
        self._rec_actual = rec
        self.overlay.llamar_atencion()
        urgente = rec.prioridad in ("critica", "alta") or rec.es_reunion or rec.origen == "externo"
        if rec.origen == "externo":            # evento de Google / Outlook / Thunderbird
            ini = rec.inicio_dt
            self.overlay.decir(
                f"<b>📅 En unos minutos:</b> <span style='color:#5C8B71'>{ini:%H:%M} · "
                f"{html.escape(rec.detalle)}</span><br>{html.escape(rec.titulo)}"
                + (f"<br><small>📍 {html.escape(rec.lugar)}</small>" if rec.lugar else ""),
                0, [("atendida", "✔ Atendida"), ("agenda", "Ver agenda"), ("cerrar", "Ok")], urgente)
            self.tray.showMessage("Agente Enaap", f"{ini:%H:%M} {rec.titulo}", self.icono, 8000)
            return
        cuando = rec.dt.strftime("%H:%M") if rec.dt else ""
        self.overlay.decir(
            f"<b>⏰ ¡Recordatorio!</b> <span style='color:#5C8B71'>{cuando} · "
            f"{NOMBRE_PRIORIDAD[rec.prioridad]}</span><br>{html.escape(rec.titulo)}"
            + (f"<br><small>{html.escape(rec.detalle[:160])}</small>" if rec.detalle else ""),
            0, [("hecho", "✔ Hecho"), ("posponer", "⏸ 10 min"), ("abrir", "Abrir")], urgente)
        self.tray.showMessage("Agente Enaap", rec.titulo, self.icono, 8000)

    # ------------------------------------------------------------------ reacciones al correo
    def _correos_cambio(self):
        if not self.cfg.puede("correo"):
            return
        pend = self.n.correos_pendientes()
        urgentes = {c.id: c for c in pend if c.prioridad == "critica"}
        if self._urgentes_vistos is None:                    # primera lectura: no reaccionar a lo viejo
            self._urgentes_vistos, self._pendientes_antes = set(urgentes), len(pend)
            return
        reciente = datetime.now() - timedelta(hours=2)        # lo viejo que aparece al leer subcarpetas no cuenta
        nuevos = [c for i, c in urgentes.items() if i not in self._urgentes_vistos and c.recibido >= reciente]
        self._urgentes_vistos |= set(urgentes)
        antes, self._pendientes_antes = self._pendientes_antes, len(pend)
        if not pend and self.n.correos and not self.n.historial._dia().get("bandeja_cero"):
            self.n.historial.evento("bandeja_cero")          # cuenta para el reto «Bandeja en cero»
        if not self.cfg.reacciones_correo:
            return
        if nuevos and not self.n.foco:
            c = max(nuevos, key=lambda c: c.recibido)
            self._correo_rapido = c
            self.overlay.render_.reaccion("sorpresa", 22)
            self.overlay._particula("!", 5)
            self._sonar("alerta")
            de = html.escape(c.remitente.split("<")[0].strip()[:40])
            self.overlay.decir(f"<b>😱 ¡Llegó un correo urgente!</b><br>{html.escape(c.asunto[:90])}<br>"
                               f"<small>{de}" + (f" · y {len(nuevos) - 1} más" if len(nuevos) > 1 else "") + "</small>",
                               0, [("q_recibido", "Recibido, lo reviso hoy"), ("q_plazo", "Pedir plazo"),
                                   ("q_abrir", "Abrir")], True)
        elif antes and antes > 0 and len(pend) == 0:
            self.overlay.celebrar()
            self.overlay._particula("♪", 8)
            self._sonar("yay")
            self.overlay.decir("<b>🎉 ¡Bandeja en cero!</b><br>No te queda ningún correo por atender.", 6)

    def _reto_ganado(self, r):
        self.overlay.celebrar()
        self.overlay._particula("★", 10)
        self._sonar("yay")
        extra = ("<br>Desbloqueaste el disfraz <b>Campeón</b> 👑" if r.get("premio_nuevo") else "")
        self.overlay.decir(f"<b>🏆 ¡Ganaste el reto «{html.escape(r['titulo'])}»!</b>{extra}", 0,
                           [("premio_poner", "Ponérmelo") if r.get("premio_nuevo") else ("cerrar", "¡Bien!"),
                            ("cerrar", "Ok")])

    def abrir_retos(self, parent=None):
        from .ui.retos import DialogoRetos
        DialogoRetos(self.n, parent).exec()

    def abrir_plantillas_tareas(self, parent=None):
        from .ui.plantillas_tareas import DialogoPlantillasTareas
        DialogoPlantillasTareas(self.n, parent).exec()

    def respuesta_rapida(self, c, plantilla: str):
        if self.n.responder_plantilla(c, plantilla):
            self.overlay.decir(f"Abrí la respuesta «{html.escape(plantilla)}» lista para enviar y marqué el correo "
                               "como atendido ✔", 5)
        else:
            self.overlay.decir("No encontré esa plantilla; revísala en Ctrl+K → «Plantillas de respuesta».", 5)

    # ------------------------------------------------------------------ seguimiento de enviados
    def _seguimiento_aviso(self, lista):
        if self.n.foco:
            self._seg_pendiente = lista
            return
        self._seg_actual = lista
        filas = "".join(f"<br>• {html.escape(x.asunto[:60])} <small>— {html.escape(x.destino)}, "
                        f"{x.dias} día{'s' if x.dias != 1 else ''} hábil{'es' if x.dias != 1 else ''}</small>"
                        for x in lista[:4])
        mas = f"<br><small>… y {len(lista) - 4} más</small>" if len(lista) > 4 else ""
        acciones = [("seg_insistir", "Insistir"), ("seg_ver", "Ver"), ("cerrar", "Luego")] if len(lista) == 1 \
            else [("seg_ver", "Ver todos"), ("cerrar", "Luego")]
        self.overlay.decir(f"<b>📨 Esperando respuesta</b>{filas}{mas}", 0, acciones)

    # ------------------------------------------------------------------ avisos del supervisor y actas
    # ------------------------------------------------------------------ casos: pop-ups
    def _popup(self, nivel, titulo, lineas, dato, tomado=True):
        from .ui.casos import PopupCaso
        self._popups = [p for p in getattr(self, "_popups", []) if p.isVisible()][-3:]
        p = PopupCaso(nivel, titulo, lineas, dato, tomado)
        p.accion.connect(self._accion_caso)
        p.mostrar(sum(x.height() + 10 for x in self._popups))
        self._popups.append(p)
        self._sonar("alerta" if nivel in ("vencido", "ejecutivo") else "campana")
        self.tray.showMessage("Agente Enaap", titulo[:120], QSystemTrayIcon.Warning if nivel != "nuevo"
                              else QSystemTrayIcon.Information, 6000)

    def _perfil_revocado(self, perfil):
        if getattr(self, "_revocando", False):
            return
        self._revocando = True
        antes = self.cfg.perfil
        self._aplicar_roles_fijados()
        if self.cfg.perfil != antes:
            QTimer.singleShot(300, self.reiniciar)
        else:
            self._revocando = False

    def _caso_alerta(self, rec, nivel):
        from . import casos as CA
        c = rec.caso
        _, resta = CA.estado(c)
        try:
            vence = datetime.fromisoformat(c["vence"])
        except (KeyError, ValueError):
            vence = None
        lineas = [" · ".join(x for x in (c.get("tipo", ""), f"N° {c['numero']}" if c.get("numero") else "",
                                          c.get("cliente", "")) if x)]
        if c.get("creado_por") and c.get("creado_por") != self.cfg.usuario:
            lineas.append(f"Derivado por {c.get('creado_por_nombre', '')}")
        lineas.append(f"{CA.texto_restante(resta)}" + (f" (a las {vence:%H:%M})" if vence else ""))
        if nivel == "reincidente":
            lineas.insert(0, f"Lleva {c.get('dias_seguidos', 2)} días seguidos con alertas de plazo. "
                             "Avisé también al ejecutivo.")
        if nivel in ("promesa", "promesa_incumplida") and c.get("promesa"):
            lineas.insert(0, f"Se le prometió respuesta a {c.get('cliente') or 'el cliente'} a las {c['promesa'][11:16]}"
                             + (" y no se cumplió: avisé al líder." if nivel == "promesa_incumplida" else "."))
        elif not c.get("tomado") and not c.get("seguimiento"):
            lineas.append("Aún no lo tomaste.")
        self._popup(nivel, rec.titulo, lineas, rec, tomado=bool(c.get("tomado")))

    def _accion_caso(self, clave, dato):
        if isinstance(dato, dict):                       # aviso al ejecutivo
            if clave == "reasignar" and dato.get("caso_id"):
                from .ui.casos import elegir_lider
                u = elegir_lider(self.n, None, excluir=dato.get("duenio", ""))
                if u:
                    self.n.reasignar_caso(dato["caso_id"], dato.get("duenio", ""), u,
                                          f"sin líder disponible ({dato.get('motivo', '')})")
                    self.overlay.decir(f"Listo: el caso pasa a {html.escape(u.get('nombre', ''))}.", 4)
                else:
                    return                               # el aviso sigue pendiente
            if clave == "abrir":
                self.abrir_panel()
                if hasattr(self.panel, "tablero"):
                    self.panel.ir_a("tablero")
            self.n.confirmar_aviso(dato["id"])
            return
        rec = dato
        if clave == "tomar":
            self.n.tomar_caso(rec)
            self.overlay.decir(f"Tomaste «{html.escape(rec.titulo[:60])}». Avisé a quien lo derivó.", 4)
        elif clave == "abrir":
            self.abrir_panel()
            self.panel.abrir_detalle(rec)
        elif clave == "cerrar":
            from .ui.casos import cerrar
            if cerrar(self.n, rec, None):
                self.overlay.decir("Caso cerrado ✔", 3)
        elif clave == "luego":
            self.n.posponer_alerta_caso(rec, 10)
        elif clave == "cumplida":
            self.n.cumplir_promesa(rec)
            self.overlay.decir("Anotado: promesa cumplida ✔", 3)

    def _aviso_recibido(self, a):
        if a.get("tipo") == "caso_sin_lider":
            lineas = [f"Tipo: {a.get('caso_tipo', '')}", f"Estaba con: {a.get('lider', '')}",
                      f"Motivo: {a.get('motivo', '')}", "Reasígnalo a un líder disponible."]
            self._popup("sin_lider", a.get("titulo") or "Caso sin líder", lineas, a)
            return
        if a.get("tipo") == "caso_reincidente":
            lineas = [f"Tipo: {a.get('caso_tipo', '')}", f"Líder: {a.get('lider', '')}" if a.get("lider") else "",
                      a.get("texto", "")]
            self._popup("reincidente_aviso", a.get("titulo") or "Caso reincidente", [x for x in lineas if x], a)
            return
        if a.get("tipo") == "caso_vencido":
            lineas = [f"Tipo: {a.get('caso_tipo', '')}", f"Líder: {a.get('lider', '')}" if a.get("lider") else "",
                      a.get("texto", "")]
            self._popup("ejecutivo", a.get("titulo") or "Caso vencido", [x for x in lineas if x], a)
            return
        if self.n.foco and not a.get("urgente"):
            self._diferidos.append(("aviso", a))
            return
        self._aviso_actual = a
        if a.get("urgente"):
            self.overlay.llamar_atencion()
        self.overlay.decir(f"<b>📣 Aviso de {html.escape(a.get('de_nombre', ''))}</b>"
                           + (" <span style='color:#C0433C'>· urgente</span>" if a.get("urgente") else "")
                           + f"<br>{html.escape(a['texto'])}", 0,
                           [("aviso_ok", "Entendido"), ("aviso_resp", "Responder")], bool(a.get("urgente")))
        self.tray.showMessage(f"Aviso de {a.get('de_nombre', '')}", a["texto"][:200], self.icono, 10000)

    def _ofrecer_acta(self, r):
        if self.n.foco:
            self._diferidos.append(("acta", r))
            return
        self._acta_actual = r
        self.overlay.decir(f"<b>📝 Terminó «{html.escape(r['titulo'])}».</b><br>¿Anotamos los acuerdos y tareas?",
                           0, [("acta_si", "Anotar acta"), ("cerrar", "No")])

    def abrir_acta(self, reunion: dict | None = None):
        from .ui.avisos_acta import DialogoActa
        if reunion is None:                  # la ultima reunion que ya empezo (hoy)
            pasadas = [r for r in self.n.reuniones_proximas(dias=0, atras_horas=12, incluir_hechas=True)
                       if r["inicio"] <= datetime.now()]
            reunion = pasadas[-1] if pasadas else None
        DialogoActa(self.n, reunion).exec()

    def enviar_aviso(self):
        from .ui.avisos_acta import DialogoAviso
        if not self.n.puede_enviar_avisos():
            self.overlay.decir("Para enviar avisos necesitas perfil Supervisor o Ejecutivo y la carpeta de red.", 6)
            return
        DialogoAviso(self.n).exec()

    # ------------------------------------------------------------------ reporte semanal
    def _ofrecer_reporte(self):
        hoy = datetime.now()
        anio, semana, _ = hoy.isocalendar()
        clave = f"{anio}-S{semana:02d}"
        if not self.cfg.reporte_viernes or hoy.weekday() != 4 or hoy.hour < 16 or self.cfg.reporte_ultima == clave \
                or self.n.foco:
            return
        self.cfg.reporte_ultima = clave
        self.cfg.guardar()
        self.overlay.decir("<b>📊 ¡Es viernes!</b><br>¿Genero tu reporte semanal en Excel"
                           + (" con el avance del equipo?" if self.cfg.permisos["ver_agenda_de"] else "?"), 0,
                           [("reporte_si", "Generar"), ("cerrar", "Luego")])

    # ------------------------------------------------------------------ plan del dia y ausencia
    def _ofrecer_plan(self):
        from datetime import time as _time
        ahora = datetime.now()
        hoy = ahora.date().isoformat()
        try:
            h, m = (int(x) for x in self.cfg.jornada_inicio.split(":")[:2])
        except ValueError:
            h, m = 8, 30
        inicio = datetime.combine(ahora.date(), _time(h, m))
        if (not self.cfg.plan_matutino or self.cfg.plan_ultimo == hoy or not es_habil(ahora) or self.n.foco
                or self.cfg.ausencia_estado == "activa" or ahora < inicio - timedelta(minutes=45)
                or ahora.hour >= 12):
            return
        plan = self.n.plan_del_dia()
        trabajo = [b for b in plan.bloques if b.tipo in ("tarea", "foco", "correos")]
        if not trabajo:
            return
        self.cfg.plan_ultimo = hoy
        self.cfg.guardar()
        filas = "".join(f"<br>• <b>{b.inicio:%H:%M}</b> {html.escape(b.titulo[:48])}" for b in plan.bloques[:4])
        self.overlay.decir(f"<b>☀ Te armé el plan del día</b>{filas}"
                           + (f"<br><small>… {len(plan.bloques) - 4} bloques más</small>" if len(plan.bloques) > 4 else ""),
                           0, [("plan_ver", "Ver plan"), ("cerrar", "Ok")])

    def abrir_notas(self, elegir: str | None = None, parent=None):
        from .ui.notas_plantillas import DialogoNotas
        DialogoNotas(self.n, elegir, parent).exec()

    def abrir_plantillas_respuesta(self, parent=None):
        from .ui.notas_plantillas import DialogoPlantillasRespuesta
        DialogoPlantillasRespuesta(self.n, parent).exec()

    def _ofrecer_cierre(self, forzar: bool = False):
        ahora = datetime.now()
        hoy = ahora.date().isoformat()
        try:
            h, m = (int(x) for x in self.cfg.jornada_fin.split(":")[:2])
        except ValueError:
            h, m = 17, 30
        fin = ahora.replace(hour=h, minute=m, second=0, microsecond=0)
        if not forzar and (not self.cfg.cierre_activo or self.cfg.cierre_ultimo == hoy or not es_habil(ahora)
                           or self.n.foco or self.cfg.ausencia_estado == "activa"
                           or not (fin - timedelta(minutes=10) <= ahora <= fin + timedelta(minutes=90))):
            return
        self.cfg.cierre_ultimo = hoy
        self.cfg.guardar()
        r = self.n.resumen_cierre()
        pend = r["pendientes"]
        texto = (f"<b>🌙 Cierre del día</b><br>Hoy resolviste <b>{r['logros']}</b>"
                 + (" — ¡meta cumplida! 🔥" if r["logros"] >= r["meta"] else f" (meta {r['meta']})"))
        if r["foco_min"]:
            texto += f" · {r['foco_min']} min concentrado"
        if pend:
            texto += f"<br>Quedan <b>{len(pend)}</b> para mañana" + (f", {r['vencidos']} vencido(s)" if r["vencidos"] else "") \
                + ":" + "".join(f"<br>• {html.escape(x.titulo[:50])}" for x in pend[:3]) \
                + (f"<br><small>… y {len(pend) - 3} más</small>" if len(pend) > 3 else "")
        else:
            texto += "<br>No te queda nada pendiente para hoy. ¡A descansar! 🎉"
        if r["correos"]:
            texto += f"<br><small>{r['correos']} correo(s) por atender</small>"
        acciones = ([("cierre_manana", f"Pasarlos al {r['manana']:%d/%m}"), ("panel", "Ver"), ("cerrar", "Ok")]
                    if pend else [("cerrar", "¡Hasta mañana!")])
        if not pend:
            self.overlay.celebrar()
        self.overlay.decir(texto, 0, acciones)

    def _compromisos_hoy(self, lista):
        from .compromiso import texto
        vencidos = [x for x in lista if "vencido" in texto(x[2])]
        filas = "".join(
            f"<br>• {html.escape((x[1].titulo if x[0] == 'rec' else x[1].asunto)[:52])} "
            f"<small style='color:{'#C0433C' if 'vencido' in texto(x[2]) else '#5C8B71'}'>— {texto(x[2])}</small>"
            for x in lista[:5])
        cab = (f"<b>📌 Hoy vencen {len(lista) - len(vencidos)} compromiso(s)</b>" if len(lista) > len(vencidos)
               else "<b>📌 Tienes compromisos vencidos</b>")
        if vencidos and len(lista) > len(vencidos):
            cab += f" <small>y {len(vencidos)} ya vencido(s)</small>"
        self.overlay.decir(cab + filas + (f"<br><small>… y {len(lista) - 5} más</small>" if len(lista) > 5 else ""),
                           0, [("plan_ver", "Ver plan del día"), ("panel", "Ver"), ("cerrar", "Ok")],
                           bool(vencidos))

    def _correo_volvio(self, correos):
        c = max(correos, key=lambda x: x.recibido)
        self._correo_rapido = c
        mas = f" <small>(y {len(correos) - 1} más)</small>" if len(correos) > 1 else ""
        self._sonar("campana")
        self.overlay.decir(f"<b>⏰ Volvió el correo que dejaste para después</b>{mas}<br>{html.escape(c.asunto[:90])}",
                           0, [("q_abrir", "Abrir"), ("q_recibido", "Recibido, lo reviso hoy"), ("cerrar", "Ok")])

    def abrir_historial(self, parent=None):
        from .ui.historial import DialogoHistorial
        DialogoHistorial(self.n, parent).exec()

    def abrir_plan(self, parent=None):
        from .ui.plan_ausencia import DialogoPlan
        DialogoPlan(self.n, parent).exec()

    def abrir_ausencia(self, parent=None):
        from .ui.plan_ausencia import DialogoAusencia
        DialogoAusencia(self.n, parent).exec()

    def reporte_semanal(self, parent=None):
        from pathlib import Path as _P
        from PySide6.QtWidgets import QFileDialog
        from . import reporte
        docs = _P.home() / "Documents"
        sugerido = (docs if docs.is_dir() else _P.home()) / reporte.nombre_archivo()
        ruta, _ = QFileDialog.getSaveFileName(parent, "Reporte semanal", str(sugerido), "Libro de Excel (*.xlsx)")
        if not ruta:
            return
        try:
            final = reporte.generar(self.n, ruta)
        except PermissionError:
            QMessageBox.warning(parent, "Reporte", "No pude guardar: ¿el archivo está abierto en Excel?")
            return
        except Exception as e:
            QMessageBox.warning(parent, "Reporte", f"No pude generar el reporte:\n{e}")
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(final)))
        self.overlay.decir(f"Listo: reporte guardado en<br><small>{html.escape(str(final))}</small>", 6)

    # ------------------------------------------------------------------ preparar reunion
    def _preparar_reunion(self, p):
        self._prep_actual = p
        minutos = max(1, int((p.inicio - datetime.now()).total_seconds() // 60))
        lugar = f" · {html.escape(p.lugar)}" if p.lugar else ""
        texto = (f"<b>📋 En {minutos} min: {html.escape(p.titulo)}</b>"
                 f"<br><span style='color:#5C8B71'>{p.inicio:%H:%M}{lugar}</span>")
        abiertas = getattr(p, "tareas_abiertas", [])
        if abiertas:
            fecha = (p.acta_anterior or {}).get("inicio", "")[:10]
            fecha = f"{fecha[8:10]}/{fecha[5:7]}" if fecha else ""
            texto += f"<br><b>Sigue pendiente del acta del {fecha}:</b>" + "".join(
                f"<br>• {html.escape(t['titulo'][:50])} <small>— {html.escape(t.get('responsable_nombre', ''))}"
                + (" · <span style='color:#C0433C'>vencida</span>" if t.get("vencida") else "") + "</small>"
                for t in abiertas[:4])
        if p.correos:
            texto += "<br>Correos relacionados:" + "".join(
                f"<br>• {html.escape(c.asunto[:58])} <small>— {html.escape(c.remitente.split('<')[0].strip()[:28])}"
                f", {c.recibido:%d/%m}</small>" for c in p.correos[:3])
            if len(p.correos) > 3:
                texto += f"<br><small>… y {len(p.correos) - 3} más</small>"
            acciones = [("prep_abrir", "Abrir el último"), ("prep_ver", "Ver todos"), ("cerrar", "Ok")]
        else:
            acciones = [("cerrar", "Ok")]
        self.overlay.decir(texto, 0, acciones)

    # ------------------------------------------------------------------ concentracion
    def _foco_cambio(self, f):
        if f and "fin_de" not in f:
            self.overlay.poner_foco(f["fin"])
            self.overlay.decir(f"🎧 <b>Concentración: {f['minutos']} min.</b><br>Te guardo los avisos que no "
                               "sean críticos hasta que termines.", 5)
            self._actualizar_menu_foco()
            return
        self.overlay.poner_foco(None)
        self._actualizar_menu_foco()
        if not f:
            return
        fin = f["fin_de"]
        cola, self._cola_foco = self._cola_foco, []
        if fin["completo"]:
            self.overlay.celebrar()
            texto = f"🎉 <b>¡Terminaste {fin['minutos']} min de concentración!</b>"
        else:
            texto = f"Bloque terminado: {fin['hechos']} min concentrado."
        hoy = self.n.minutos_foco_hoy()
        texto += f"<br><small>Hoy llevas {hoy} min concentrado.</small>"
        if cola:
            texto += f"<br>Te guardé {len(cola)} aviso(s):" + "".join(
                f"<br>• {html.escape(r.titulo[:60])}" for r in cola[:4])
        self.overlay.decir(texto, 0 if cola else 7, [("panel", "Ver pendientes"), ("cerrar", "Ok")] if cola else None)
        if self._seg_pendiente:
            lista, self._seg_pendiente = self._seg_pendiente, []
            QTimer.singleShot(9000, lambda: self._seguimiento_aviso(lista))
        diferidos, self._diferidos = self._diferidos, []
        for k, (tipo, dato) in enumerate(diferidos):
            fn = self._aviso_recibido if tipo == "aviso" else self._ofrecer_acta
            QTimer.singleShot(12000 * (k + 1), lambda fn=fn, dato=dato: fn(dato))

    def concentrarse(self, minutos: int | None = None):
        if self.n.foco:
            self.n.terminar_foco(False)
        else:
            self.n.iniciar_foco(minutos)

    def _actualizar_menu_foco(self):
        a = getattr(self, "_accion_foco", None)
        if a is not None:
            a.setText("Terminar concentración" if self.n.foco else
                      f"Concentrarme {self.cfg.foco_minutos} min")

    def _accion_globo(self, clave):
        if clave == "act_reiniciar":
            self.reiniciar()
            return
        if clave == "act_portable":
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl("https://github.com/BDMDY/agente_Enaap/releases/tag/portable-latest"))
            return
        if clave == "cierre_manana":
            n = self.n.pasar_a_manana()
            self.overlay.decir(f"Listo: pasé {n} pendiente(s) a mañana desde las {self.cfg.jornada_inicio}. ¡Descansa! 🌙", 5)
            return
        if clave == "premio_poner":
            self.poner_tema("campeon")
            return
        if clave in ("q_recibido", "q_plazo", "q_abrir"):
            c = getattr(self, "_correo_rapido", None)
            if c is None:
                return
            if clave == "q_abrir":
                self.n.abrir_correo(c)
            else:
                from .plantillas_respuesta import RAPIDAS
                self.respuesta_rapida(c, RAPIDAS[0] if clave == "q_recibido" else RAPIDAS[1])
            return
        if clave in ("aviso_ok", "aviso_resp"):
            a = getattr(self, "_aviso_actual", None)
            if a and clave == "aviso_ok":
                self.n.confirmar_aviso(a["id"])
                self.overlay.decir("Listo, le aviso que lo leíste 👍", 3)
            elif a:
                from .ui.avisos_acta import responder_aviso
                responder_aviso(self.n, a)
            return
        if clave == "captura_tarea":
            self._captura_como_tarea()
            return
        if clave == "captura_caso":
            self._captura_como_caso()
            return
        if clave == "captura_deshacer":
            rec = getattr(self, "_captura", None)
            if rec:
                self.n.eliminar(rec)
                self._captura = None
                self.overlay.decir("Listo, la quité.", 3)
            return
        if clave == "captura_ver":
            rec = getattr(self, "_captura", None)
            if rec:
                self.abrir_panel()
                self.panel.abrir_detalle(rec)
            return
        if clave in ("pausa_si", "pausa_luego"):
            from datetime import timedelta as _td
            if clave == "pausa_si":
                self._pausas.posponer_hasta = datetime.now() + _td(minutes=5)
                self._pausas.reiniciar(datetime.now() + _td(minutes=5))
                QTimer.singleShot(5 * 60_000, lambda: self._decir_original("¡De vuelta! 💪 ¿Seguimos?", 5))
                self.overlay.decir("Perfecto, te aviso en 5 minutos. 🌿", 3)
            else:
                self._pausas.posponer_hasta = datetime.now() + _td(minutes=20)
            return
        if clave.startswith("pulso_"):
            valor = clave[len("pulso_"):]
            self.n.poner_pulso(valor)
            self.overlay.decir({"tranquilo": "¡Qué bien! A seguir así. 😌",
                                "a_tope": "Ánimo: prioriza lo crítico y apóyate en el Plan del día. 💪",
                                "ayuda": "Le avisé a tu supervisor que necesitas apoyo. 🙋"}.get(valor, "Anotado."), 5)
            return
        if clave == "objetivos_ver":
            self.abrir_vista("objetivos")
            return
        if clave == "opc_ver":
            self.abrir_resumen_opcionales()
            return
        if clave in ("escalar_reasignar", "escalar_ver"):
            r = getattr(self, "_escalado_actual", None)
            if clave == "escalar_reasignar" and r is not None:
                self.abrir_panel()
                self.panel.reasignar_rec(r)
            else:
                self.abrir_panel()
                if hasattr(self.panel, "tablero"):
                    self.panel.ir_a("tablero")
            return
        if clave == "reparto_ver":
            self.abrir_panel()
            if hasattr(self.panel, "tablero"):
                self.panel.ir_a("tablero")
                self.panel.tablero.refrescar()
                self.panel.tablero.reparto_sugerido()
            return
        if clave == "plan_ver":
            self.abrir_plan()
            return
        if clave == "reporte_si":
            self.reporte_semanal()
            return
        if clave == "acta_si":
            self.abrir_acta(getattr(self, "_acta_actual", None))
            return
        if clave in ("prep_abrir", "prep_ver"):
            p = getattr(self, "_prep_actual", None)
            if p and clave == "prep_abrir" and p.correos:
                self.n.abrir_correo(max(p.correos, key=lambda c: c.recibido))
            elif p:
                self.abrir_panel()
                self.panel.ver_correos_filtrados(p.filtro)
            return
        if clave in ("seg_ver", "seg_insistir"):
            lista = getattr(self, "_seg_actual", [])
            if clave == "seg_insistir" and lista:
                self.n.insistir(lista[0].id)
            else:
                self.abrir_panel("✔")
            return
        rec = getattr(self, "_rec_actual", None)
        if clave == "resumen":
            self.abrir_panel("☀")
            return
        if clave == "panel":
            self.abrir_panel()
            return
        if clave == "agenda":
            self.abrir_panel("📅")
            return
        if rec is not None and rec.origen == "externo":
            if clave == "atendida":                  # sesion de Thunderbird / Outlook / Google: no volver a recordarla
                ev = next((e for e in self.n.eventos_externos() if e["id"] == rec.id), None)
                if ev is not None:
                    self.n.atender_externo(ev)
                self.overlay.decir("Listo, la di por atendida ✔", 3)
            return
        if clave == "google_conv":
            self.n.abrir_en_google(getattr(self, "_para_google", []))
            return
        if clave == "conectar_google":
            if not self.n.conectar_google():
                self.overlay.decir("Este portable no trae credencial de Google: uso el modo navegador.", 6)
            return
        if not rec:
            return
        if clave == "hecho":
            self.n.completar(rec, True)
            self.overlay.celebrar()
            self.overlay.decir("¡Bien hecho! Tachado de la lista ✔", 3)
        elif clave == "posponer":
            self.n.posponer(rec, 10)
            self.overlay.decir("Ok, te lo recuerdo en 10 minutos.", 3)
        elif clave == "abrir":
            self.abrir_panel()

    def _animo(self, a):
        self.overlay.aplicar_animo(a)
        if self.n.foco:
            self._ultimo_estado = a.estado
            return
        if self._ultimo_estado and a.estado != self._ultimo_estado:
            if a.estado == "feliz":
                self.overlay.celebrar()
            if a.estado in ("alerta", "triste", "feliz"):
                self.overlay.decir(html.escape(a.frase), 5, urgente=a.estado == "alerta")
        self._ultimo_estado = a.estado

    def _resumen(self, r):
        self.overlay.celebrar()          # sin pasar al frente: solo los recordatorios saltan
        urg = "".join(f"<br>• {html.escape(u[:60])}" for u in r["urgentes"][:3])
        self.overlay.decir(f"<b>☀ Buenos días.</b> {html.escape(r['frase'])}{urg}", 0,
                           [("resumen", "Ver resumen"), ("cerrar", "Luego")])

    def _google_url(self, url):
        if self._espera_google is None:
            from .ui.google_espera import EsperaGoogle
            self._espera_google = EsperaGoogle(self.icono)
        self._espera_google.mostrar_url(url)

    def _google_resultado(self, ok, error):
        if self._espera_google is not None:
            self._espera_google.hide()
        if ok:
            self.overlay.celebrar()
            self.overlay.decir("¡Listo! Tu Google Calendar quedó conectado 📅", 6)
        else:
            QMessageBox.warning(None, "Google Calendar", f"No se pudo conectar con Google.\n\n{error}\n\n"
                                f"Detalle técnico en: {dir_datos() / 'enaap.log'}")

    def _racha(self, tipo, mensaje):
        if tipo in ("meta", "medalla"):
            self._sonar("yay")
            self.overlay.celebrar()
            self.overlay.decir(f"<b>{html.escape(mensaje)}</b>", 7 if tipo == "meta" else 9)
        else:                                   # aviso de la tarde: sin sacarlo del fondo
            self.overlay.decir(html.escape(mensaje), 10, [("panel", "Ver pendientes"), ("cerrar", "Ok")])

    def _sugerir_google(self, recs):
        self._para_google = recs
        lista = "".join(f"<br>• {html.escape(r.titulo)} <small>({r.dt:%d/%m %H:%M})</small>"
                        for r in recs[:4] if r.dt)
        self.overlay.celebrar()
        self.overlay.decir(f"<b>📅 Llegaron {len(recs)} convocatoria(s).</b> Ya están en tu agenda local."
                           f"{lista}", 0, [("google_conv", "Agregar a Google"), ("cerrar", "No")])

    def _asignados(self, recs):
        recs = [r for r in recs if not r.caso]           # los casos llegan con su propio pop-up
        if not recs:
            return
        self.overlay.celebrar()
        lista = "".join(f"<br>• {html.escape(r.titulo)} <small>({html.escape(r.creado_por_nombre)})</small>"
                        for r in recs[:4])
        self.overlay.decir(f"<b>Te asignaron {len(recs)} tarea(s):</b>{lista}", 0,
                           [("panel", "Ver"), ("cerrar", "Ok")])

    def _decir_filtrado(self, texto: str, segundos: int = 6, acciones=None, urgente: bool = False):
        """Durante una reunion el avatar no habla: guarda lo que iba a decir y lo resume al salir."""
        if self._reunion_actual and self.cfg.silencio_reuniones and not urgente:
            import re as _re
            plano = _re.sub(r"<[^>]+>", " ", texto.replace("<br>", " · "))
            plano = " ".join(html.unescape(plano).split())
            if plano and plano not in self._cola_reunion:
                self._cola_reunion.append(plano)
            return
        self._decir_original(texto, segundos, acciones, urgente)

    def _revisar_reunion(self):
        if not self.cfg.silencio_reuniones:
            self._reunion_actual = None
            return
        try:
            r = self.n.reunion_en_curso()
        except Exception:
            r = None
        previa = self._reunion_actual
        self._reunion_actual = r
        if previa and not r:                                  # termino: resumen de lo que paso
            desde = previa["inicio"]
            nuevos = [c for c in self.n.correos_pendientes() if c.recibido >= desde]
            cola, self._cola_reunion = self._cola_reunion, []
            if not nuevos and not cola:
                return
            partes = []
            if nuevos:
                partes.append(f"{len(nuevos)} correo(s) por atender nuevos")
            if cola:
                partes.append(f"{len(cola)} aviso(s) que guardé")
            lista = "".join(f"<br>• {html.escape(x[:90])}" for x in cola[:3])
            self._decir_original(f"<b>Saliste de «{html.escape(previa['titulo'][:40])}».</b> Mientras tanto: "
                                 + " y ".join(partes) + "." + lista, 0, [("panel", "Ver"), ("cerrar", "Ok")])

    # ------------------------------------------------------------------ captura desde el portapapeles
    def capturar_portapapeles(self):
        """Ctrl+Alt+T: pregunta si el texto copiado es una tarea o un caso."""
        texto = (self.qapp.clipboard().text() or "").strip()
        if not texto:
            self._decir_original("Copia primero un texto (Ctrl+C) y luego pulsa <b>Ctrl+Alt+T</b>: lo convierto "
                                 "en tarea o en caso.", 5)
            return
        self._texto_captura = texto
        primera = next((x.strip() for x in texto.splitlines() if x.strip()), texto)
        self._decir_original(f"<b>📋 ¿Qué hago con lo copiado?</b><br><small>«{html.escape(primera[:90])}»</small>", 0,
                             [("captura_tarea", "✔ Tarea"), ("captura_caso", "📁 Caso"), ("cerrar", "Cancelar")])

    def abrir_copiloto(self):
        """Ctrl+Alt+L: copiloto de llamada (si ya hay uno abierto, lo trae al frente)."""
        actual = getattr(self, "_copiloto", None)
        if actual is not None and actual.isVisible():
            actual.raise_()
            actual.activateWindow()
            return
        from .ui.copiloto import Copiloto
        self._copiloto = Copiloto(self.n)
        self._copiloto.terminado.connect(self._copiloto_fin)
        self._copiloto.mostrar()

    def _copiloto_fin(self, como: str):
        rec = getattr(self._copiloto, "resultado", None)
        if como == "caso" and rec is not None:
            c = rec.caso
            self.overlay.decir(f"<b>📁 Caso registrado</b> · {html.escape(c.get('tipo', ''))} · vence {c['vence'][11:16]}"
                               + (f" · a {html.escape(c.get('lider_nombre', ''))}" if c.get("seguimiento") else "")
                               + (f"<br><small>📞 promesa {c['promesa'][8:10]}/{c['promesa'][5:7]} "
                                  f"{c['promesa'][11:16]}</small>" if c.get("promesa") else ""), 5)
        elif como == "tarea" and rec is not None:
            self.overlay.decir(f"<b>✔ Tarea creada:</b> {html.escape(rec.titulo[:60])}", 4)
        self.panel.refrescar()

    def _captura_como_caso(self):
        texto = getattr(self, "_texto_captura", "")
        if not texto:
            return
        self.abrir_panel()
        from .ui.casos import DialogoCaso
        d = DialogoCaso(self.n, self.panel, texto=texto)
        if d.exec():
            c = d.rec.caso
            self.overlay.decir(f"<b>📁 Caso registrado</b> · vence {c['vence'][11:16]}"
                               + (f" · derivado a {html.escape(c.get('lider_nombre', ''))}" if c.get("seguimiento") else ""),
                               4)
            self.panel.refrescar()

    def _captura_como_tarea(self):
        """Crea la tarea con el texto copiado (plazo y #proyecto detectados)."""
        from .lenguaje import interpretar
        from .plazos import detectar
        texto = getattr(self, "_texto_captura", "")
        if not texto:
            return
        primera = next((x.strip() for x in texto.splitlines() if x.strip()), texto)[:160]
        i = interpretar(primera)
        titulo = (i.titulo or primera)[:120]
        plazo = detectar(texto)
        parecidas = self.n.similares(titulo)
        destinos = ["local"] + (["red"] if self.cfg.carpeta_red else [])
        fecha = i.fecha.isoformat() if i.fecha and i.con_hora else None
        rec = self.n.crear(titulo, destinos, prioridad=i.prioridad, fecha=fecha, repetir=i.repetir,
                           proyecto=i.proyecto, compromiso=plazo[0].isoformat() if plazo and not fecha else None,
                           detalle=texto if (len(texto) > len(primera) + 5) else "", origen="portapapeles")
        self._captura = rec
        extra = []
        if plazo and not fecha:
            extra.append(f"📅 compromiso {plazo[0]:%d/%m} («{html.escape(plazo[1])}»)")
        if i.descripcion:
            extra.append(html.escape(i.descripcion))
        aviso = (f"<br><small>⚠ Ya tienes algo parecido: «{html.escape(parecidas[0].titulo[:50])}»</small>"
                 if parecidas else "")
        self.overlay.decir(f"<b>📋 Tarea creada:</b> {html.escape(titulo)}"
                           + (f"<br><small>{' · '.join(extra)}</small>" if extra else "") + aviso, 0,
                           [("captura_ver", "Ver"), ("captura_deshacer", "Deshacer"), ("cerrar", "Ok")])

    # ------------------------------------------------------------------ pausas activas, pulso y opcionales
    def _revisar_pausa(self):
        from . import pausas as PA
        if not hasattr(self, "_pausas"):
            self._pausas = PA.Contador()
        ahora = datetime.now()
        if not self.cfg.pausas_activas or self.n.foco or self._reunion_actual:
            self._pausas.tick(ahora, PA.segundos_inactivo())
            return
        if self._pausas.toca(ahora, PA.segundos_inactivo(), max(30, self.cfg.pausa_minutos)):
            self._pausas.posponer_hasta = ahora + timedelta(minutes=20)
            idea = random.choice(PA.IDEAS)
            horas = int(self.cfg.pausa_minutos) // 60
            self._decir_original(f"<b>🧘 Llevas {'más de ' + str(horas) + ' h' if horas else 'un buen rato'} "
                                 f"trabajando seguido.</b><br>{idea}", 0,
                                 [("pausa_si", "Pausa de 5 min"), ("pausa_luego", "En 20 min")])

    def _preguntar_pulso(self):
        from datetime import date as _date
        hoy = _date.today()
        if (not self.cfg.pulso_activo or not self.cfg.carpeta_red or self.cfg.pulso_fecha == hoy.isoformat()
                or not es_habil(hoy) or self.n.foco or self._reunion_actual
                or getattr(self, "_pulso_preguntado", "") == hoy.isoformat()):
            return
        try:
            h, m = (int(x) for x in self.cfg.jornada_inicio.split(":")[:2])
        except ValueError:
            h, m = 8, 30
        ahora = datetime.now()
        if ahora < ahora.replace(hour=h, minute=m) + timedelta(minutes=45) or ahora.hour >= 17:
            return
        self._pulso_preguntado = hoy.isoformat()
        self._decir_original("<b>¿Cómo vas hoy?</b><br><small>Solo lo ve tu supervisor en el tablero.</small>", 0,
                             [("pulso_tranquilo", "😌 Tranquilo"), ("pulso_a_tope", "😅 A tope"),
                              ("pulso_ayuda", "🙋 Necesito ayuda")])

    def _ofrecer_opcionales(self):
        from datetime import date as _date
        hoy = _date.today()
        lunes = (hoy - timedelta(days=hoy.weekday())).isoformat()
        ahora = datetime.now()
        if (not self.cfg.opcionales_resumen or self.cfg.opcionales_ultimo == lunes or ahora.weekday() != 4
                or ahora.hour < 15 or self.n.foco or self._reunion_actual or not self.cfg.puede("correo")):
            return
        from .resumen_opcionales import de_la_semana
        semana = de_la_semana(self.n.correos_opcionales())
        if not semana:
            return
        self.cfg.opcionales_ultimo = lunes
        self.cfg.guardar()
        self._decir_original(f"<b>📰 Resumen de la semana:</b> tienes {len(semana)} comunicado(s) y correo(s) en "
                             "copia. ¿Los repasamos en 2 minutos?", 0, [("opc_ver", "Ver resumen"), ("cerrar", "Luego")])

    def abrir_pantalla_vivo(self):
        if not self.n.soy_lider():
            self.overlay.decir("La pantalla en vivo es solo para líderes autorizados.", 4)
            return
        from .ui.casos import PantallaVivo
        self._pantalla = PantallaVivo(self.n, None)
        self._pantalla.show()

    def enviar_reporte_casos(self, forzar: bool = False):
        """Lider: el PDF de casos (dia anterior o semana anterior) le llega por correo."""
        from datetime import date as _date, time as _time
        if not self.n.soy_lider() or (not self.cfg.reporte_casos and not forzar):
            return
        hoy = _date.today()
        if not forzar:
            if not es_habil(hoy) or (self.cfg.reporte_casos == "semanal" and hoy.weekday() != 0):
                return
            clave = hoy.isoformat()
            if self.cfg.reporte_casos_ultimo == clave:
                return
            try:
                h, m = (int(x) for x in self.cfg.jornada_inicio.split(":")[:2])
            except ValueError:
                h, m = 8, 30
            if datetime.now() < datetime.combine(hoy, _time(h, m)) + timedelta(minutes=15):
                return
            self.cfg.reporte_casos_ultimo = clave
            self.cfg.guardar()
        para = self.cfg.reporte_casos_para or self.cfg.resumen_correo_para or (self.cfg.mis_correos[0]
                                                                                if self.cfg.mis_correos else "")
        if not para:
            if forzar:
                self.overlay.decir("Dime a qué correo enviar el reporte: Configuración → Jornada.", 5)
            return
        semanal = self.cfg.reporte_casos == "semanal"
        desde = hoy - timedelta(days=7 if semanal else 1)
        from . import bitacora_casos as BC
        from .config import dir_datos
        from .ui.casos import DialogoCasosEquipo
        todos = DialogoCasosEquipo.todos(self)  # usa self.n
        recs = BC.filtrar(todos, datetime.combine(desde, _time.min), datetime.combine(hoy, _time.min) - timedelta(seconds=1))
        abiertos = [r for r in todos if r.pendiente and not r.caso.get("cerrado") and r not in recs]
        recs = recs + abiertos
        titulo = f"Casos {'de la semana' if semanal else 'del día'} · {desde:%d/%m}" + \
            ("" if not semanal else f" al {hoy - timedelta(days=1):%d/%m}")
        ruta = dir_datos() / f"reporte_casos_{hoy:%Y%m%d}.pdf"
        BC.exportar_pdf(recs, str(ruta), titulo)
        cuerpo = BC.html_reporte(recs, titulo)

        def tarea():
            try:
                import pythoncom
                pythoncom.CoInitialize()
            except ImportError:
                pass
            from .resumen_correo import enviar_con_adjunto
            estado = enviar_con_adjunto(self.n, para, f"Enaap · {titulo}", cuerpo, str(ruta))
            self.n.decir.emit("📊 Te envié el reporte de casos por correo." if estado == "enviado" else
                              "📊 Dejé listo el correo con el reporte de casos: solo pulsa «Enviar».", 5)
        self.n._en_fondo(tarea, pool=self.n.pool_correo)

    def abrir_autorizados(self):
        from .ui.autorizados import DialogoAutorizados
        DialogoAutorizados(self.n, self._padre()).exec()

    def _padre(self):
        return self.panel if self.panel.isVisible() else None

    def abrir_kanban(self):
        from .ui.kanban import DialogoKanban
        DialogoKanban(self.n, self._padre()).exec()

    def abrir_mi_tiempo(self):
        from .ui.mi_tiempo import DialogoMiTiempo
        DialogoMiTiempo(self.n, self._padre()).exec()

    def agenda_pdf(self):
        from .ui.mi_tiempo import exportar_agenda_pdf
        exportar_agenda_pdf(self.n, self._padre())

    def abrir_tiempos_respuesta(self):
        from .ui.respuesta import DialogoRespuesta
        DialogoRespuesta(self.n, self._padre()).exec()

    def abrir_vista(self, cual: str, dato: str = ""):
        padre = self._padre()
        if cual == "matriz":
            from .ui.matriz import DialogoMatriz
            DialogoMatriz(self.n, padre).exec()
        elif cual == "objetivos":
            from .ui.objetivos import DialogoObjetivos
            DialogoObjetivos(self.n, padre).exec()
        elif cual == "expedientes":
            from .ui.expedientes import DialogoExpedientes
            DialogoExpedientes(self.n, padre, dato).exec()
        elif cual == "jornada":
            from .ui.jornada import DialogoJornada
            DialogoJornada(self.n, padre).exec()
        self.panel.refrescar()

    def enviar_resumen_correo(self, forzar: bool = False):
        from . import resumen_correo as RC
        if not forzar and not RC.toca(self.cfg):
            return
        para = self.cfg.resumen_correo_para or (self.cfg.mis_correos[0] if self.cfg.mis_correos else "")
        if not para:
            if forzar:
                self.overlay.decir("Dime a qué correo te lo envío: Configuración → Jornada → «Resumen del día por "
                                   "correo».", 6)
            return
        self.cfg.resumen_correo_ultimo = datetime.now().date().isoformat()
        self.cfg.guardar()

        def tarea():
            try:
                import pythoncom
                pythoncom.CoInitialize()
            except ImportError:
                pass
            estado = RC.enviar(self.n, para)
            self.n.decir.emit("📧 Te envié el resumen del día a tu correo." if estado == "enviado" else
                              "📧 Dejé listo el correo con tu resumen del día: solo pulsa «Enviar».", 5)
        self.n._en_fondo(tarea, pool=self.n.pool_correo)

    def _registrar_jornada(self):
        if not self.cfg.registro_jornada:
            return
        from . import pausas as PA
        if PA.segundos_inactivo() < 120:
            self.n.jornada().actividad(datetime.now())

    def _pedir_objetivos(self):
        from datetime import date as _date
        from .objetivos import semana_de
        hoy = _date.today()
        semana = semana_de(hoy)
        if (not self.cfg.objetivos_preguntar or self.cfg.objetivos_ultimo == semana or not es_habil(hoy)
                or hoy.weekday() > 2 or self.n.foco or self._reunion_actual or self.n.objetivos().de(semana)):
            return
        try:
            h, m = (int(x) for x in self.cfg.jornada_inicio.split(":")[:2])
        except ValueError:
            h, m = 8, 30
        ahora = datetime.now()
        if ahora < ahora.replace(hour=h, minute=m) + timedelta(minutes=20):
            return
        self.cfg.objetivos_ultimo = semana
        self.cfg.guardar()
        self._decir_original("<b>🎯 Nueva semana:</b> ¿cuáles son tus 3 objetivos? Vincúlales tareas y te muestro el "
                             "avance cada día.", 0, [("objetivos_ver", "Definirlos"), ("cerrar", "Luego")])

    def _aprobacion_resuelta(self, recs):
        r = recs[0]
        a = r.aprobacion or {}
        if a.get("estado") == "aprobada":
            self.overlay.celebrar()
            texto = f"<b>✅ {html.escape(a.get('por_nombre', ''))} aprobó</b> «{html.escape(r.titulo[:60])}»."
        else:
            texto = (f"<b>✏ {html.escape(a.get('por_nombre', ''))} observó</b> «{html.escape(r.titulo[:60])}»:"
                     f"<br>{html.escape(a.get('comentario', '')[:200])}")
        self.overlay.decir(texto + (f"<br><small>y {len(recs) - 1} más</small>" if len(recs) > 1 else ""), 0,
                           [("panel", "Ver"), ("cerrar", "Ok")])

    def abrir_resumen_opcionales(self):
        from .ui.opcionales import DialogoOpcionales
        DialogoOpcionales(self.n, self.panel if self.panel.isVisible() else None).exec()

    # ------------------------------------------------------------------ avisos nuevos
    def _escalados(self, recs):
        self._escalado_actual = recs[0]
        r = recs[0]
        quien = html.escape((r.asignado_a_nombre or r.asignado_a).split(" ")[0])
        self.overlay.decir(f"<b>⚠ Sigue abierta y vencida:</b> «{html.escape(r.titulo[:60])}» de {quien}. "
                           "Ya le avisé ayer." + (f"<br><small>y {len(recs) - 1} más</small>" if len(recs) > 1 else ""),
                           0, [("escalar_reasignar", "Reasignar…"), ("escalar_ver", "Ver tablero"), ("cerrar", "Luego")])

    def _reconocido(self, items):
        self.overlay.celebrar()
        self._sonar("yay")
        r = items[-1]
        self.overlay.decir(f"<b>👏 {html.escape(r.get('de_nombre', ''))}:</b> {html.escape(r.get('texto', ''))}"
                           + (f"<br><small>por «{html.escape(r['tarea'][:60])}»</small>" if r.get("tarea") else "")
                           + (f"<br><small>y {len(items) - 1} reconocimiento(s) más</small>" if len(items) > 1 else ""),
                           10)

    def _espera_clave(self, dato):
        c, habitual, espera = dato
        self._correo_rapido = c
        self.overlay.decir(f"<b>⏳ {html.escape(c.remitente.split('<')[0].strip()[:40])}</b> (remitente clave) espera "
                           f"hace {espera}; sueles responderle en {habitual}.<br>«{html.escape(c.asunto[:60])}»", 0,
                           [("q_abrir", "Abrir"), ("q_recibido", "Recibido"), ("cerrar", "Luego")])

    def _actualizar_bandeja(self):
        self._revisar_reunion()
        self._revisar_pausa()
        self._preguntar_pulso()
        self._ofrecer_opcionales()
        self._registrar_jornada()
        self.enviar_reporte_casos()
        self._pedir_objetivos()
        self.enviar_resumen_correo()
        from . import alerta_bandeja as AB
        try:
            equipo = self.n.equipo if self.n.cfg.permisos["ver_agenda_de"] else None
            nivel, tip = AB.estado(self.n.recordatorios(), self.n.correos_pendientes(), equipo, self.n.agendas_equipo)
        except Exception:              # nunca romper la app por la alerta
            return
        self._ofrecer_reparto(equipo)
        if nivel != self._alerta_bandeja:
            self._alerta_bandeja = nivel
            self.tray.setIcon(AB.icono_con_punto(self.icono, nivel))
        if self._reunion_actual and self.cfg.silencio_reuniones:
            tip = "Agente Enaap · en reunión (silencio)\n" + tip.split("\n", 1)[-1]
        self.tray.setToolTip(tip[:120])          # Windows corta el tooltip de la bandeja en ~128

    def _ofrecer_reparto(self, equipo):
        """Supervisor: una vez al dia, si alguien esta en rojo, ofrecer el reparto sugerido."""
        from datetime import date as _date
        from . import tablero as T
        hoy = _date.today().isoformat()
        if not equipo or getattr(self, "_reparto_ofrecido", "") == hoy or self.n.foco or not es_habil(_date.today()):
            return
        sug = T.reparto_rojo(T.filas(equipo, self.n.agendas_equipo))
        if not sug:
            return
        self._reparto_ofrecido = hoy
        rojos = sorted({s.de.nombre.split(" ")[0] for s in sug})
        s = sug[0]
        self.overlay.decir(f"<b>{', '.join(rojos)} {'está' if len(rojos) == 1 else 'están'} en rojo.</b><br>"
                           f"¿Paso «{html.escape(s.rec.titulo[:50])}» a {html.escape(s.a.nombre.split(' ')[0])}"
                           + (f" y {len(sug) - 1} más" if len(sug) > 1 else "") + "?", 0,
                           [("reparto_ver", "Ver propuesta"), ("cerrar", "Luego")])

    def _delegados_listos(self, recs):
        self.overlay.celebrar()
        lista = "".join(f"<br>• {html.escape(r.titulo.replace('Seguimiento: ', '')[:60])} "
                        f"<small>({html.escape(r.delegado.get('nombre', ''))})</small>" for r in recs[:4])
        self.overlay.decir(f"<b>Ya cerraron lo que delegaste:</b>{lista}", 0, [("panel", "Ver"), ("cerrar", "Ok")])

    def _comentados(self, items):
        if self.n.foco:
            return
        lista = "".join(f"<br>• <b>{html.escape(c.get('por_nombre', ''))}</b> en «{html.escape(r.titulo[:40])}»: "
                        f"{html.escape(c.get('texto', '')[:80])}" for r, c in items[:3])
        self.overlay.decir(f"<b>Nuevo comentario en tus tareas:</b>{lista}", 0, [("panel", "Ver"), ("cerrar", "Ok")])

    def _error(self, msg):
        if msg != self._ultimo_error:
            self._ultimo_error = msg
            self.tray.showMessage("Agente Enaap", msg[:200], QSystemTrayIcon.Warning, 6000)

    def _interaccion(self, tipo):
        if tipo in ("soltar", "tam"):
            self._guardar_posicion()

    def _charla(self):
        if self.overlay.isVisible() and not self.n.foco and random.random() < 0.7:
            a = self.n.recalcular_animo()
            self.overlay.decir(html.escape(a.frase), 5)

    # ------------------------------------------------------------------ util
    def abrir_panel(self, pestaña: str = ""):
        self.panel.refrescar()
        if hasattr(self.panel, "l_usuarios"):
            self.panel.refrescar_equipo()      # copia en memoria, instantaneo
            self.n.refrescar_equipo()          # y pide una nueva en segundo plano
        self.n.refrescar_agendas_externas()
        if pestaña:
            for i in range(self.panel.tabs.count()):
                if self.panel.tabs.tabText(i).startswith(pestaña):
                    self.panel.lateral.elegir(i)
        self.panel.showNormal()
        self.panel.raise_()
        self.panel.activateWindow()

    # ------------------------------------------------------------------ disfraces
    def _aplicar_tema(self, anunciar: bool = True):
        from .ui import temas
        clave = temas.elegido(self.cfg)
        self.overlay.render_.tema = clave
        if clave != self._tema_actual:
            previo, self._tema_actual = self._tema_actual, clave
            if anunciar and previo is not None and clave:
                frases = {"cumple": "¡Feliz cumpleaños! 🎂 Hoy me puse mi gorrito de fiesta.",
                          "pagado": "¡Llegó la quincena! 💸",
                          "pijama": "Ya es de noche… me puse mi gorro de dormir 😴",
                          "anio_nuevo": "¡Feliz Año Nuevo! 🎉"}
                self.overlay.decir(frases.get(clave, f"¡Mira mi disfraz: {temas.TEMAS[clave].nombre}!"), 6)
                self.overlay.celebrar()
        self.overlay.update()

    def _cargar_modulos_disfraz(self):
        """Lee los modulos de disfraces (la carpeta de red puede tardar: en segundo plano)."""
        import threading

        from PySide6.QtCore import QObject, Signal

        from . import modulos_disfraz

        class _Aviso(QObject):
            listo = Signal(object, object)
        self._aviso_mod = _Aviso()
        self._aviso_mod.listo.connect(self._modulos_listos)
        cfg = self.cfg

        def leer():
            try:
                self._aviso_mod.listo.emit(*modulos_disfraz.escanear(cfg))
            except Exception:
                pass
        threading.Thread(target=leer, daemon=True, name="enaap-disfraces").start()

    def _modulos_listos(self, modulos, extra):
        from . import modulos_disfraz
        modulos_disfraz.aplicar(modulos, extra)
        self._aplicar_tema(anunciar=False)
        form = getattr(self.panel, "form", None)
        if form is not None and hasattr(form, "l_modulos"):
            form._llenar_modulos(self.cfg.modulos_inactivos)
            form._llenar_temas(self.cfg.tema_avatar)

    def poner_tema(self, clave: str):
        """clave de temas.py, 'auto' o 'ninguno'."""
        self.cfg.tema_avatar = clave
        self.cfg.guardar()
        self._aplicar_tema()

    def abrir_paleta(self):
        self.paleta.alternar()

    def nueva_reunion(self):
        self.abrir_panel("📅")
        self.panel.agenda_personal._nueva()

    def mostrar_barra(self):
        if self.barra is None:
            from .ui.barra_enaap import BarraEnaap
            acciones = [("Recordatorio", "recordatorio", lambda: self.abrir_panel("⏰"), ""),
                        ("Reunión", "reunion", self.nueva_reunion, "#3E7CB1"),
                        ("Buscar", "buscar", self.abrir_paleta, ""),
                        ("Hoy", "hoy", lambda: self.abrir_panel("✔"), ""),
                        ("Agenda", "agenda", lambda: self.abrir_panel("📅"), "#3E7CB1"),
                        ("Avance", "avance", lambda: self.abrir_panel("📊"), "#C6821E")]
            if self.cfg.puede("correo"):
                acciones.append(("Correo", "refrescar", self.n.revisar_correo, ""))
            acciones.append(("Concentrar", "foco", lambda: self.concentrarse(), "#3E7CB1"))
            acciones.append(("Disfraz", "disfraz", lambda: self.paleta.mostrar("disfraz "), "#B05CC8"))
            acciones.append(("Ocultar", "ocultar", self._alternar_avatar, "#6B8A78"))
            self.barra = BarraEnaap(acciones)
        if self.barra.isVisible():
            self.barra.hide()
        else:
            self.barra.mostrar_junto_a(self.overlay.frameGeometry())

    def _alternar_avatar(self):
        self.overlay.setVisible(not self.overlay.isVisible())

    def _traer_avatar(self):
        self.overlay.posicion_inicial(None)
        self.overlay.show()
        self.overlay.celebrar()

    def _ajustes_cambiados(self, cfg):
        self.cfg = cfg
        self.barra = None                       # se rehace con las opciones del nuevo perfil
        self._aplicar_tema()
        self._cargar_modulos_disfraz()
        antes = cfg.perfil
        self._aplicar_roles_fijados()
        if self.cfg.perfil != antes:                     # cambio rechazado: se reinicia con el perfil establecido
            QTimer.singleShot(300, self.reiniciar)
            return
        self.overlay.cambiar_tam(cfg.tam_avatar)
        from .ui import tema as _tema
        if cfg.tema not in _tema.TEMAS:                          # version anterior: guardaba un disfraz aqui
            cfg.tema = "claro"
        from .ui import marco as _marco
        cambio_ventana = bool(getattr(cfg, "ventana_integrada", True)) != _marco.APLICADA
        if cfg.tema != _tema.actual() or cambio_ventana:          # tema y marco se aplican al iniciar
            nombre = _tema.TEMAS.get(cfg.tema, cfg.tema)
            que = f"el tema «{nombre}»" if cfg.tema != _tema.actual() else "el nuevo estilo de ventana"
            if QMessageBox.question(None, "Apariencia", f"Para usar {que}, Enaap se reinicia (tarda unos "
                                    "segundos y no pierdes nada).\n\n¿Reiniciar ahora?") == QMessageBox.Yes:
                QTimer.singleShot(300, self.reiniciar)
                return
        self.n.t_correo.stop()
        if cfg.puede("correo"):
            self.n.t_correo.start(max(1, cfg.minutos_revision_correo) * 60_000)
            self.n.revisar_correo()
        self.n.sincronizar()

    def _guardar_posicion(self):
        self.cfg.posicion = [self.overlay.x(), self.overlay.y()]
        self.cfg.tam_avatar = self.overlay.tam
        self.cfg.guardar()

    # ------------------------------------------------------------------ actualizaciones
    def _iniciar_actualizaciones(self):
        from PySide6.QtCore import QObject, Signal

        class _Aviso(QObject):
            listo = Signal(object, str)
        self._aviso_act = _Aviso()
        self._aviso_act.listo.connect(self._actualizacion_lista)
        from . import actualizar
        QTimer.singleShot(8_000, actualizar.marcar_arranque_ok)        # arranco bien con la actualizacion
        QTimer.singleShot(60_000, self.buscar_actualizacion)
        self._t_act = QTimer(self.qapp, interval=3 * 3600 * 1000, timeout=self.buscar_actualizacion)
        self._t_act.start()

    def buscar_actualizacion(self, manual: bool = False):
        """En segundo plano: busca, y si hay una compatible la descarga e instala para el proximo arranque."""
        if not manual and not getattr(self.cfg, "buscar_actualizaciones", True):
            return
        if getattr(self, "_buscando_act", False):
            return
        self._buscando_act = True
        cfg = self.cfg

        def tarea():
            from . import actualizar
            try:
                n, que = actualizar.buscar(cfg)
                if n is not None and que == "nueva":
                    actualizar.descargar(cfg, n)
                actualizar.compartir_canales(cfg)          # deja estable y pruebas en la carpeta de red
                from . import diagnostico
                malo = "permiso" in que or "No pude" in que
                diagnostico.registrar("Actualizaciones", not malo,
                                      {"nueva": "Actualización descargada: se aplica al reiniciar",
                                       "requiere_portable": "Hay una versión que necesita el portable completo"}.get(que, que))
                self._aviso_act.listo.emit(n, que)
            except Exception as e:
                from . import diagnostico
                diagnostico.error("Actualizaciones", e)
                self._aviso_act.listo.emit(None, f"error: {e}")
            finally:
                self._buscando_act = False
        threading.Thread(target=tarea, name="enaap-actualizar", daemon=True).start()

    def _actualizacion_lista(self, n, que: str):
        import html as _html
        if n is None:
            return
        notas = "".join(f"<br>• {_html.escape(x)}" for x in (n.notas or [])[:4])
        if que == "nueva":
            self.overlay.decir(f"<b>🎁 Actualización de Enaap lista</b>{notas}<br>Se aplica al reiniciar "
                               "(unos segundos, no pierdes nada).", 0,
                               [("act_reiniciar", "Reiniciar ahora"), ("cerrar", "Después")])
        elif que == "requiere_portable" and getattr(self, "_aviso_portable", None) != n.numero:
            self._aviso_portable = n.numero
            self.overlay.decir("<b>Hay una versión nueva de Enaap</b> que necesita descargar el portable completo "
                               "(cambió una pieza de base)." + notas, 0,
                               [("act_portable", "Descargar"), ("cerrar", "Después")])

    def reiniciar(self):
        """Cierra y vuelve a abrir Enaap (p. ej. para restaurar una copia de seguridad)."""
        from PySide6.QtCore import QProcess
        extra = [a for a in sys.argv[1:] if a != "--reinicio"] + ["--reinicio"]
        args = extra if getattr(sys, "frozen", False) else ["-m", "enaap.app"] + extra
        self.salir()
        QProcess.startDetached(sys.executable, args)

    def salir(self):
        if self.cfg.registro_jornada:
            try:
                self.n.jornada().actividad(datetime.now(), forzar_guardado=True)
            except OSError:
                pass
        self._guardar_posicion()
        self.atajos.detener()
        self.n.detener()
        self.tray.hide()
        self.qapp.quit()


def _registro() -> None:
    """En el .exe (sin consola) los errores se perdian: se guardan en datos/enaap.log."""
    import logging
    ruta = dir_datos() / "enaap.log"
    try:
        if ruta.exists() and ruta.stat().st_size > 1_000_000:
            ruta.unlink()
        fh = open(ruta, "a", encoding="utf-8", buffering=1)
    except OSError:
        return
    if sys.stderr is None or getattr(sys, "frozen", False):
        sys.stderr = fh
        sys.stdout = fh
    logging.basicConfig(stream=fh, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.excepthook = lambda t, v, tb: logging.getLogger("enaap").error("Error no controlado",
                                                                      exc_info=(t, v, tb))


def _preparar_prueba_arranque() -> str:
    """--prueba-arranque <archivo>: abre Enaap COMPLETO (todas sus ventanas) en una carpeta de datos temporal y
    sale a los pocos segundos con 0 si todo arranco, o con 1 y el error en <archivo>. La usa la compilacion:
    un error al iniciar ya no puede llegar a un portable publicado."""
    import json
    import tempfile
    import traceback
    i = sys.argv.index("--prueba-arranque")
    salida = sys.argv[i + 1] if len(sys.argv) > i + 1 else str(Path(tempfile.gettempdir()) / "enaap_prueba.json")
    if not os.environ.get("ENAAP_DATOS"):
        os.environ["ENAAP_DATOS"] = tempfile.mkdtemp(prefix="enaap_prueba_")
    datos = Path(os.environ["ENAAP_DATOS"])
    datos.mkdir(parents=True, exist_ok=True)
    cfg_ruta = datos / "config.json"
    if not cfg_ruta.exists():
        cfg_ruta.write_text(json.dumps({"nombre": "Prueba", "configurado": True, "perfil": "supervisor",
                                        "buscar_actualizaciones": False}), encoding="utf-8")

    def fallo(tipo, valor, tb):
        Path(salida).write_text(json.dumps({"ok": False, "error": "".join(
            traceback.format_exception(tipo, valor, tb))[-4000:]}), encoding="utf-8")
        os._exit(1)
    return salida, fallo


def main():
    prueba = _preparar_prueba_arranque() if "--prueba-arranque" in sys.argv else None
    _registro()
    from . import diagnostico
    diagnostico.instalar()                       # los errores del registro tambien se ven en «Estado de Enaap»
    if prueba:                                   # despues del registro (que pone su propio manejador)
        prueba, sys.excepthook = prueba
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MDY.AgenteEnaap")
        except Exception:
            pass
    qapp = QApplication(sys.argv)
    qapp.setApplicationName("Agente Enaap")
    from .ui.estilo import aplicar_global
    aplicar_global(qapp)                     # mismo estilo en todas las ventanas, mensajes y menus
    lock = QLockFile(str(dir_datos() / "instancia.lock"))
    if not lock.tryLock(15_000 if "--reinicio" in sys.argv else 100):   # al reiniciar, esperar a que cierre
        QMessageBox.information(None, "Agente Enaap", "Enaap ya está abierto (busca el ícono en la bandeja).")
        return 0
    from . import respaldo
    restaurados = respaldo.restaurar_pendiente(dir_datos())      # restauracion pedida desde Configuracion
    qapp._enaap = App(qapp)     # mantener referencia viva
    if prueba:
        import json
        qapp._enaap.panel.show()
        for k in list(getattr(qapp._enaap.panel, "_claves", [])):     # recorrer todas las secciones
            QTimer.singleShot(500, lambda k=k: qapp._enaap.panel.ir_a(k))
        QTimer.singleShot(12_000, lambda: (Path(prueba).write_text(json.dumps({"ok": True}), encoding="utf-8"),
                                           qapp.exit(0)))
    if restaurados:
        qapp._enaap.tray.showMessage("Agente Enaap", f"Se restauró la copia de seguridad ({restaurados} archivos).",
                                     qapp._enaap.icono, 8000)
    return qapp.exec()


if __name__ == "__main__":
    sys.exit(main())
