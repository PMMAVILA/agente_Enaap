"""
Google Calendar (cuenta personal) - solo perfil Ejecutivo.

Dos modos:
  - API (GoogleCalendar): usa una credencial OAuth de "App de escritorio". Puede venir
    INCLUIDA en el portable (enaap/assets/google_client.json, la pone el administrador
    una sola vez al compilar) o elegirse a mano en Configuracion. El usuario solo pulsa
    "Conectar con Google" y entra con su Gmail; el token queda en la carpeta de datos.
  - Navegador (GoogleEnlace): sin credencial. Abre Google Calendar con el evento ya
    escrito y el usuario solo pulsa Guardar. No requiere configurar nada.

Cada evento creado por el agente lleva extendedProperties.private.enaap_id = id del
recordatorio: asi el evento de Google, el recordatorio local y el de la carpeta de
red quedan enlazados.
"""

from __future__ import annotations

import logging
import sys
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from .config import dir_datos
from .models import Recordatorio

log = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
MARCA_NAVEGADOR = "navegador"       # enlace de un evento agregado a mano desde el navegador


def credencial_incluida() -> str:
    """Credencial OAuth empaquetada en el portable por el administrador ('' si no hay)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    for p in (base / "enaap" / "assets" / "google_client.json",
              Path(__file__).resolve().parent / "assets" / "google_client.json"):
        if p.is_file():
            return str(p)
    return ""


def resolver_credenciales(ruta_config: str) -> str:
    if ruta_config and Path(ruta_config).is_file():
        return ruta_config
    return credencial_incluida()


def _utc(d: datetime) -> str:
    local = d.replace(tzinfo=datetime.now().astimezone().tzinfo) if d.tzinfo is None else d
    return local.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def enlace_agregar(titulo: str, inicio: datetime, fin: datetime | None = None,
                   detalle: str = "", lugar: str = "") -> str:
    """URL de Google Calendar con el evento prellenado (el usuario solo pulsa Guardar)."""
    fin = fin or inicio + timedelta(minutes=30)
    q = {"action": "TEMPLATE", "text": titulo, "dates": f"{_utc(inicio)}/{_utc(fin)}",
         "details": (detalle + "\n\n[Agente Enaap]").strip()}
    if lugar:
        q["location"] = lugar
    return "https://calendar.google.com/calendar/render?" + urlencode(q)


def enlace_de_recordatorio(rec: Recordatorio) -> str:
    ini = rec.inicio_dt or datetime.now()
    return enlace_agregar(rec.titulo, ini, rec.fin_dt, rec.detalle, rec.lugar)



PERMISO_VENCIDO = ("El permiso de Google venció o fue revocado. Ve a Configuración → Calendarios "
                   "y pulsa «Conectar con Google» para darlo de nuevo.")


def _permiso_vencido(e: Exception) -> bool:
    """¿El error de renovación es un permiso vencido o revocado (y no un problema de red)?"""
    txt = f"{type(e).__name__} {e}".lower()
    return "invalid_grant" in txt or ("refresherror" in txt and ("expired" in txt or "revoked" in txt))

class GoogleEnlace:
    """Modo sin configuracion: abre el evento prellenado en el navegador."""
    modo = "navegador"

    def conectado(self) -> bool:
        return True

    def crear_evento(self, rec: Recordatorio) -> str:
        webbrowser.open(enlace_de_recordatorio(rec))
        return MARCA_NAVEGADOR

    def actualizar_evento(self, rec: Recordatorio) -> None:
        pass            # el evento lo guardo el usuario; no hay API para actualizarlo

    def eliminar_evento(self, event_id: str) -> None:
        pass

    def importar_convocatoria(self, conv: dict, rec_id: str) -> str:
        webbrowser.open(enlace_agregar(conv.get("titulo", "(Reunión)"), conv["inicio"], conv["fin"],
                                       f"Organiza: {conv.get('organizador', '')}", conv.get("lugar", "")))
        return MARCA_NAVEGADOR


class GoogleCalendar:
    modo = "api"

    def __init__(self, credenciales: str, calendario: str = "primary"):
        import threading
        self.credenciales = credenciales
        self.calendario = calendario or "primary"
        self._srv = None
        # La conexion de Google (httplib2) no admite varios hilos a la vez: compartida en paralelo se
        # corrompe el SSL («decryption failed or bad record mac»). Todas las llamadas pasan de a una.
        self._lock = threading.RLock()

    def _llamar(self, fn, intentos: int = 3):
        """fn(servicio) -> request. Ejecuta de a una; ante un corte de red o SSL pasajero, rehace la
        conexion y reintenta."""
        import socket
        import ssl
        import time
        with self._lock:
            for k in range(intentos):
                try:
                    return fn(self.servicio()).execute()
                except (ssl.SSLError, ConnectionError, socket.timeout, TimeoutError, OSError) as e:
                    if isinstance(e, PermissionError) or k == intentos - 1:
                        raise
                    log.info("Google: reintento tras %s", e)
                    self._srv = None                       # conexion nueva
                    time.sleep(0.6 * (k + 1))

    @property
    def token_path(self):
        return dir_datos() / "google_token.json"

    def conectado(self) -> bool:
        return self.token_path.exists()

    def servicio(self, interactivo: bool = False, al_url=None):
        with self._lock:
            return self._servicio(interactivo, al_url)

    def _servicio(self, interactivo: bool = False, al_url=None):
        if self._srv is not None:
            return self._srv
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = None
        if self.token_path.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
            except Exception:                       # archivo dañado: se vuelve a pedir el permiso
                log.warning("google_token.json ilegible; se pedirá el permiso de nuevo")
                creds = None
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as e:
                if not _permiso_vencido(e):
                    raise
                # «invalid_grant»: el permiso venció o se revocó. Se borra y se pide de nuevo.
                log.warning("El permiso de Google venció o fue revocado: %s", e)
                self.token_path.unlink(missing_ok=True)
                creds = None
                if not interactivo:
                    raise PermissionError(PERMISO_VENCIDO) from e
        if not creds or not creds.valid:
            if not interactivo:
                raise RuntimeError("Google Calendar no autorizado (Configuración > Conectar Google)")
            from google_auth_oauthlib.flow import InstalledAppFlow

            class _Flujo(InstalledAppFlow):
                # Captura la URL de permisos para que la interfaz la abra y la muestre
                # (mas fiable que abrir el navegador desde un hilo de fondo).
                def authorization_url(self, **kw):
                    url, estado = super().authorization_url(**kw)
                    if al_url:
                        al_url(url)
                    return url, estado

            flow = _Flujo.from_client_secrets_file(self.credenciales, SCOPES)
            try:
                creds = flow.run_local_server(
                    host="localhost", port=0, open_browser=al_url is None,
                    authorization_prompt_message="", timeout_seconds=300,
                    success_message="Listo: Agente Enaap ya está conectado a tu Google Calendar. "
                                    "Puedes cerrar esta pestaña.")
            except Exception as e:
                if "Timed out" in str(e) or type(e).__name__ == "WSGITimeoutError":
                    raise TimeoutError("No se completó el permiso en el navegador en 5 minutos") from e
                if "access_denied" in str(e):
                    raise PermissionError("Se canceló o se negó el permiso en Google") from e
                raise
            if creds is None:
                raise TimeoutError("No se completó el inicio de sesión en 5 minutos")
        self.token_path.write_text(creds.to_json(), encoding="utf-8")
        self._srv = build("calendar", "v3", credentials=creds, cache_discovery=False)
        return self._srv

    def conectar(self, al_url=None) -> None:
        """«Conectar con Google» siempre pide el permiso de nuevo: así un permiso vencido o
        revocado nunca bloquea la reconexión."""
        self._srv = None
        self.token_path.unlink(missing_ok=True)
        self._servicio(interactivo=True, al_url=al_url)     # sin el candado: el navegador puede tardar

    def desconectar(self) -> None:
        self._srv = None
        self.token_path.unlink(missing_ok=True)

    # --- eventos ------------------------------------------------------------
    @staticmethod
    def _cuerpo(rec: Recordatorio) -> dict:
        ini = rec.inicio_dt or datetime.now()
        fin = rec.fin_dt or ini + timedelta(minutes=30)
        aviso = int((ini - rec.dt).total_seconds() // 60) if rec.dt and rec.dt <= ini else 10
        tz = datetime.now().astimezone().tzinfo
        return {
            "summary": rec.titulo,
            "description": (rec.detalle or "") + f"\n\n[Agente Enaap · prioridad {rec.prioridad}]",
            "start": {"dateTime": ini.replace(tzinfo=tz).isoformat()},
            "end": {"dateTime": fin.replace(tzinfo=tz).isoformat()},
            "location": rec.lugar or "",
            "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": max(0, aviso)}]},
            "extendedProperties": {"private": {"enaap_id": rec.id}},
        }

    def crear_evento(self, rec: Recordatorio) -> str:
        ev = self._llamar(lambda srv: srv.events().insert(calendarId=self.calendario, body=self._cuerpo(rec)))
        return ev["id"]

    def actualizar_evento(self, rec: Recordatorio) -> None:
        if rec.enlaces.get("google") == MARCA_NAVEGADOR:
            return
        cuerpo = self._cuerpo(rec)
        if not rec.pendiente:
            cuerpo["summary"] = "✔ " + rec.titulo
        self._llamar(lambda srv: srv.events().patch(calendarId=self.calendario,
                                                    eventId=rec.enlaces["google"], body=cuerpo))

    def eliminar_evento(self, event_id: str) -> None:
        if event_id == MARCA_NAVEGADOR:
            return
        self._llamar(lambda srv: srv.events().delete(calendarId=self.calendario, eventId=event_id))

    def importar_convocatoria(self, conv: dict, rec_id: str) -> str:
        """Importa una convocatoria del correo. Usa el iCalUID original, de modo que
        volver a importarla actualiza el mismo evento en vez de duplicarlo."""
        tz = datetime.now().astimezone().tzinfo
        cuerpo = {
            "iCalUID": conv.get("uid") or rec_id,
            "summary": conv.get("titulo", "(Reunión)"),
            "location": conv.get("lugar", ""),
            "description": f"Organiza: {conv.get('organizador', '')}\n[Agente Enaap]",
            "start": {"dateTime": conv["inicio"].replace(tzinfo=tz).isoformat()},
            "end": {"dateTime": conv["fin"].replace(tzinfo=tz).isoformat()},
            "extendedProperties": {"private": {"enaap_id": rec_id}},
        }
        ev = self._llamar(lambda srv: srv.events().import_(calendarId=self.calendario, body=cuerpo))
        return ev["id"]

    def eventos(self, desde: datetime, hasta: datetime) -> list[dict]:
        """Eventos del calendario en el rango, simplificados para "Mi agenda"."""
        tz = datetime.now().astimezone().tzinfo
        items, token = [], None
        while True:
            res = self._llamar(lambda srv, t=token: srv.events().list(
                calendarId=self.calendario, timeMin=desde.replace(tzinfo=tz).isoformat(),
                timeMax=hasta.replace(tzinfo=tz).isoformat(), singleEvents=True,
                orderBy="startTime", maxResults=250, pageToken=t))
            items += res.get("items", [])
            token = res.get("nextPageToken")
            if not token or len(items) > 1000:
                break
        out = []
        for ev in items:
            if ev.get("status") == "cancelled":
                continue
            ini, fin = ev.get("start", {}), ev.get("end", {})
            todo_el_dia = "date" in ini and "dateTime" not in ini

            def _p(x):
                v = x.get("dateTime") or x.get("date")
                d = datetime.fromisoformat(v.replace("Z", "+00:00"))
                return d.astimezone().replace(tzinfo=None) if d.tzinfo else d
            try:
                out.append({"id": ev.get("id"), "titulo": ev.get("summary", "(sin título)"),
                            "inicio": _p(ini), "fin": _p(fin), "todo_el_dia": todo_el_dia,
                            "lugar": ev.get("location", ""), "enlace": ev.get("htmlLink", ""),
                            "uid": ev.get("iCalUID", ""), "fuente": "google",
                            "enaap_id": ev.get("extendedProperties", {}).get("private", {}).get("enaap_id", "")})
            except (ValueError, AttributeError):
                continue
        return out

    def proximos(self, dias: int = 7) -> list[dict]:
        ahora = datetime.now().astimezone()
        res = self._llamar(lambda srv: srv.events().list(
            calendarId=self.calendario, timeMin=ahora.isoformat(),
            timeMax=(ahora + timedelta(days=dias)).isoformat(),
            singleEvents=True, orderBy="startTime", maxResults=50))
        return res.get("items", [])
