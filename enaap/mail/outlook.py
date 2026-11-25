"""
Lector de Microsoft Outlook de escritorio via COM (pywin32). Solo Windows.

Lee la Bandeja de entrada del perfil por defecto. Las convocatorias llegan como
MeetingItem (Class 53); se usa GetAssociatedAppointment para obtener hora/lugar.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from ..models import Correo

OL_FOLDER_INBOX = 6
OL_FOLDER_SENT = 5
OL_MAIL = 43
OL_MEETING_REQUEST = 53
OL_IMPORTANCE_HIGH = 2
MAX_CORREOS = 3000


def _dt(v) -> datetime:
    try:
        return datetime(v.year, v.month, v.day, v.hour, v.minute, v.second)
    except Exception:
        return datetime.now()


def _texto(it, prop: str) -> str:
    try:
        return str(getattr(it, prop) or "")
    except Exception:
        return ""


def _conversacion(it) -> str:
    try:
        return str(it.ConversationID or "")
    except Exception:
        return ""


class LectorOutlook:
    nombre = "Outlook"

    def __init__(self, cuenta="", nombres: dict | None = None, todas_carpetas: bool = True,
                 en_proceso: bool = False):
        # StoreID elegido, o lista de StoreIDs; "" / [] = todas las cuentas
        self.cuentas = [cuenta] if isinstance(cuenta, str) and cuenta else list(cuenta or [])
        self.nombres = nombres or {}    # StoreID -> nombre a mostrar
        self.todas_carpetas = todas_carpetas   # incluir subcarpetas de la Bandeja de entrada
        self.en_proceso = en_proceso           # leer en el proceso trabajador (no traba la interfaz)
        self.estadisticas: list[dict] = []
        self._ns = None

    def _namespace(self):
        if self._ns is None:
            import pythoncom            # noqa: F401  (pywin32)
            import win32com.client
            pythoncom.CoInitialize()
            self._ns = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
        return self._ns

    def _bandejas(self):
        ns = self._namespace()
        bandejas = []
        for i in range(1, ns.Stores.Count + 1):
            st = ns.Stores.Item(i)
            if self.cuentas and st.StoreID not in self.cuentas:
                continue
            try:
                inbox = st.GetDefaultFolder(OL_FOLDER_INBOX)
            except Exception:
                continue            # archivos .pst sin bandeja, carpetas publicas
            nombre = self.nombres.get(st.StoreID) or st.DisplayName
            bandejas.append((inbox, nombre, False))
            if self.todas_carpetas:              # subcarpetas (reglas que mueven correo)
                self._subcarpetas(inbox, nombre, bandejas, 0)
        if not bandejas:            # cuenta elegida ya no existe: usar la predeterminada
            bandejas.append((ns.GetDefaultFolder(OL_FOLDER_INBOX), "Outlook", False))
        return bandejas

    def _subcarpetas(self, carpeta, prefijo, out, nivel):
        if nivel > 4 or len(out) > 150:
            return
        try:
            subs = carpeta.Folders
            for i in range(1, subs.Count + 1):
                f = subs.Item(i)
                nombre = f"{prefijo} · {f.Name}"
                out.append((f, nombre, True))
                self._subcarpetas(f, nombre, out, nivel + 1)
        except Exception:
            pass

    def ultimos(self, n: int = 50, dias: int = 0, solo_bandeja: bool = False,
                presupuesto_s: float = 20.0) -> list[Correo]:
        if self.en_proceso:
            from .trabajador import leer_outlook_en_proceso
            correos, self.estadisticas = leer_outlook_en_proceso(
                self.cuentas, self.nombres, self.todas_carpetas, n, dias, solo_bandeja)
            return correos
        return self._ultimos_local(n, dias, solo_bandeja, presupuesto_s)

    def _ultimos_local(self, n: int = 50, dias: int = 0, solo_bandeja: bool = False,
                       presupuesto_s: float = 20.0) -> list[Correo]:
        """Los `n` mas recientes por cuenta y, ademas, todos los de los ultimos `dias`
        (para no perder pendientes antiguos). Tope de seguridad: MAX_CORREOS por cuenta."""
        limite = datetime.now() - timedelta(days=dias) if dias else None
        out: list[Correo] = []
        self.estadisticas = []
        import time as _t
        inicio = _t.monotonic()
        for bandeja, nombre_cuenta, es_sub in self._bandejas():
            if es_sub and (solo_bandeja or _t.monotonic() - inicio > presupuesto_s):
                continue
            antes = len(out)
            n_min = 0 if (es_sub and limite) else n      # subcarpetas: solo el periodo pedido
            items = bandeja.Items
            items.Sort("[ReceivedTime]", True)
            it, cuantos = items.GetFirst(), 0
            while it is not None and cuantos < MAX_CORREOS:
                try:
                    clase = it.Class
                    if clase in (OL_MAIL, OL_MEETING_REQUEST):
                        recibido = _dt(it.ReceivedTime)
                        if cuantos >= n_min and (limite is None or solo_bandeja or recibido < limite):
                            break               # ya tenemos los recientes y el periodo pedido
                        # el texto (Body) es lo mas lento de COM: solo para los mas recientes
                        c = self._convertir(it, clase, con_cuerpo=cuantos < 100 and not es_sub)
                        c.cuenta = nombre_cuenta
                        out.append(c)
                        cuantos += 1
                except Exception:
                    pass
                it = items.GetNext()
            propios = out[antes:]
            self.estadisticas.append({"cuenta": nombre_cuenta.split(" · ")[0], "carpeta": nombre_cuenta,
                                      "ruta": getattr(bandeja, "FolderPath", ""), "correos": len(propios),
                                      "desde": min((c.recibido for c in propios), default=None),
                                      "hasta": max((c.recibido for c in propios), default=None)})
        return sorted(out, key=lambda c: c.recibido, reverse=True)

    def _convertir(self, it, clase, con_cuerpo: bool = True) -> Correo:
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
            cuerpo = (it.Body or "")[:4000] if con_cuerpo else ""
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
            hilo=_conversacion(it),
            para=_texto(it, "To"),
            cc=_texto(it, "CC"),
        )

    def enviados(self, dias: int = 14) -> list[Correo]:
        if self.en_proceso:
            from .trabajador import enviados_outlook_en_proceso
            return enviados_outlook_en_proceso(self.cuentas, self.nombres, dias)
        return self._enviados_local(dias)

    def _enviados_local(self, dias: int = 14) -> list[Correo]:
        limite = datetime.now() - timedelta(days=max(1, dias))
        ns = self._namespace()
        out: list[Correo] = []
        for i in range(1, ns.Stores.Count + 1):
            st = ns.Stores.Item(i)
            if self.cuentas and st.StoreID not in self.cuentas:
                continue
            try:
                carpeta = st.GetDefaultFolder(OL_FOLDER_SENT)
            except Exception:
                continue
            nombre = self.nombres.get(st.StoreID) or st.DisplayName
            items = carpeta.Items
            items.Sort("[SentOn]", True)
            it, cuantos = items.GetFirst(), 0
            while it is not None and cuantos < 1500:
                try:
                    if it.Class == OL_MAIL:
                        enviado = _dt(it.SentOn)
                        if enviado < limite:
                            break
                        out.append(Correo(id=it.EntryID, asunto=it.Subject or "(sin asunto)",
                                          remitente=nombre, recibido=enviado, leido=True,
                                          origen="outlook", cuenta=nombre, para=it.To or "",
                                          hilo=_conversacion(it)))
                        cuantos += 1
                except Exception:
                    pass
                it = items.GetNext()
        return out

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
