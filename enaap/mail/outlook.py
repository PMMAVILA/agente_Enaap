"""
Lector de Microsoft Outlook de escritorio via COM (pywin32). Solo Windows.

Lee la Bandeja de entrada del perfil por defecto. Las convocatorias llegan como
MeetingItem (Class 53); se usa GetAssociatedAppointment para obtener hora/lugar.
"""

from __future__ import annotations

from datetime import datetime

from ..models import Correo

OL_FOLDER_INBOX = 6
OL_MAIL = 43
OL_MEETING_REQUEST = 53
OL_IMPORTANCE_HIGH = 2


def _dt(v) -> datetime:
    try:
        return datetime(v.year, v.month, v.day, v.hour, v.minute, v.second)
    except Exception:
        return datetime.now()


class LectorOutlook:
    nombre = "Outlook"

    def __init__(self):
        self._ns = None

    def _namespace(self):
        if self._ns is None:
            import pythoncom            # noqa: F401  (pywin32)
            import win32com.client
            pythoncom.CoInitialize()
            self._ns = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
        return self._ns

    def ultimos(self, n: int = 50) -> list[Correo]:
        ns = self._namespace()
        bandeja = ns.GetDefaultFolder(OL_FOLDER_INBOX)
        items = bandeja.Items
        items.Sort("[ReceivedTime]", True)
        out: list[Correo] = []
        it = items.GetFirst()
        while it is not None and len(out) < n:
            try:
                clase = it.Class
                if clase in (OL_MAIL, OL_MEETING_REQUEST):
                    out.append(self._convertir(it, clase))
            except Exception:
                pass
            it = items.GetNext()
        return out

    def _convertir(self, it, clase) -> Correo:
        conv = None
        if clase == OL_MEETING_REQUEST:
            try:
                ap = it.GetAssociatedAppointment(False)
                conv = {
                    "uid": getattr(ap, "GlobalAppointmentID", "") or it.EntryID,
                    "titulo": ap.Subject,
                    "inicio": _dt(ap.Start),
                    "fin": _dt(ap.End),
                    "lugar": ap.Location or "",
                    "organizador": ap.Organizer or "",
                    "metodo": "REQUEST",
                }
            except Exception:
                conv = None
        try:
            remitente = it.SenderName or it.SenderEmailAddress
        except Exception:
            remitente = ""
        try:
            cuerpo = (it.Body or "")[:4000]
        except Exception:
            cuerpo = ""
        return Correo(
            id=it.EntryID,
            asunto=it.Subject or "(sin asunto)",
            remitente=remitente,
            recibido=_dt(it.ReceivedTime),
            leido=not bool(it.UnRead),
            importante=getattr(it, "Importance", 1) == OL_IMPORTANCE_HIGH,
            cuerpo=cuerpo,
            es_convocatoria=conv is not None,
            convocatoria=conv,
            origen="outlook",
        )

    def marcar_leido(self, correo_id: str) -> None:
        try:
            it = self._namespace().GetItemFromID(correo_id)
            it.UnRead = False
            it.Save()
        except Exception:
            pass

    def abrir(self, correo_id: str) -> None:
        try:
            self._namespace().GetItemFromID(correo_id).Display()
        except Exception:
            pass
