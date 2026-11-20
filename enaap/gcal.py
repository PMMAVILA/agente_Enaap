"""
Google Calendar (cuenta personal) - solo perfil Ejecutivo.

Requiere un `credentials.json` de tipo "App de escritorio" creado en Google Cloud
Console (API de Google Calendar habilitada). La primera vez abre el navegador
para autorizar; el token queda en %APPDATA%\\AgenteEnaap\\google_token.json.

Cada evento creado por el agente lleva extendedProperties.private.enaap_id = id del
recordatorio: asi el evento de Google, el recordatorio local y el de la carpeta de
red quedan enlazados.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .config import dir_datos
from .models import Recordatorio

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]


class GoogleCalendar:
    def __init__(self, credenciales: str, calendario: str = "primary"):
        self.credenciales = credenciales
        self.calendario = calendario or "primary"
        self._srv = None

    @property
    def token_path(self):
        return dir_datos() / "google_token.json"

    def conectado(self) -> bool:
        return self.token_path.exists()

    def servicio(self, interactivo: bool = False):
        if self._srv is not None:
            return self._srv
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = None
        if self.token_path.exists():
            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        if not creds or not creds.valid:
            if not interactivo:
                raise RuntimeError("Google Calendar no autorizado (Configuración > Conectar Google)")
            from google_auth_oauthlib.flow import InstalledAppFlow
            flow = InstalledAppFlow.from_client_secrets_file(self.credenciales, SCOPES)
            creds = flow.run_local_server(port=0)
        self.token_path.write_text(creds.to_json(), encoding="utf-8")
        self._srv = build("calendar", "v3", credentials=creds, cache_discovery=False)
        return self._srv

    def conectar(self) -> None:
        self.servicio(interactivo=True)

    def desconectar(self) -> None:
        self._srv = None
        self.token_path.unlink(missing_ok=True)

    # --- eventos ------------------------------------------------------------
    @staticmethod
    def _cuerpo(rec: Recordatorio) -> dict:
        ini = rec.dt or datetime.now()
        fin = (datetime.fromisoformat(rec.fin) if rec.fin else ini + timedelta(minutes=30))
        tz = datetime.now().astimezone().tzinfo
        return {
            "summary": rec.titulo,
            "description": (rec.detalle or "") + f"\n\n[Agente Enaap · prioridad {rec.prioridad}]",
            "start": {"dateTime": ini.replace(tzinfo=tz).isoformat()},
            "end": {"dateTime": fin.replace(tzinfo=tz).isoformat()},
            "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 10}]},
            "extendedProperties": {"private": {"enaap_id": rec.id}},
        }

    def crear_evento(self, rec: Recordatorio) -> str:
        ev = self.servicio().events().insert(calendarId=self.calendario,
                                             body=self._cuerpo(rec)).execute()
        return ev["id"]

    def actualizar_evento(self, rec: Recordatorio) -> None:
        cuerpo = self._cuerpo(rec)
        if not rec.pendiente:
            cuerpo["summary"] = "✔ " + rec.titulo
        self.servicio().events().patch(calendarId=self.calendario,
                                       eventId=rec.enlaces["google"], body=cuerpo).execute()

    def eliminar_evento(self, event_id: str) -> None:
        self.servicio().events().delete(calendarId=self.calendario, eventId=event_id).execute()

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
        ev = self.servicio().events().import_(calendarId=self.calendario, body=cuerpo).execute()
        return ev["id"]

    def proximos(self, dias: int = 7) -> list[dict]:
        ahora = datetime.now().astimezone()
        res = self.servicio().events().list(
            calendarId=self.calendario, timeMin=ahora.isoformat(),
            timeMax=(ahora + timedelta(days=dias)).isoformat(),
            singleEvents=True, orderBy="startTime", maxResults=50).execute()
        return res.get("items", [])
