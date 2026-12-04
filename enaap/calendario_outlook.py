"""
Calendario de Outlook de escritorio (COM, solo Windows).

- crear / actualizar / eliminar las citas que genera Enaap (directo, sin confirmacion)
- leer las citas del calendario para "Mi agenda" (incluye repeticiones)

Cada hilo crea su propia conexion COM (Outlook es un servidor fuera de proceso), asi
se puede usar desde el hilo de red o el de correo sin compartir objetos COM.
"""

from __future__ import annotations

import ctypes
import sys
import threading
from datetime import datetime, timedelta

OL_FOLDER_CALENDAR = 9
OL_APPOINTMENT = 1
_local = threading.local()


def disponible() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Outlook.Application"))
        return True
    except OSError:
        return False


def _app():
    app = getattr(_local, "app", None)
    if app is None:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        app = win32com.client.Dispatch("Outlook.Application")
        _local.app = app
    return app


def _fecha_jet(d: datetime) -> str:
    """Fecha en el formato corto del sistema, que es el que espera Items.Restrict."""
    class SYSTEMTIME(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ushort) for n in ("wYear", "wMonth", "wDayOfWeek", "wDay", "wHour",
                                                   "wMinute", "wSecond", "wMilliseconds")]
    st = SYSTEMTIME(d.year, d.month, 0, d.day, d.hour, d.minute, 0, 0)
    k32 = ctypes.windll.kernel32
    buf_f, buf_h = ctypes.create_unicode_buffer(80), ctypes.create_unicode_buffer(80)
    k32.GetDateFormatW(0x0400, 0, ctypes.byref(st), None, buf_f, 80)
    k32.GetTimeFormatW(0x0400, 0x2, ctypes.byref(st), None, buf_h, 80)     # sin segundos
    return f"{buf_f.value} {buf_h.value}"


def _dt(v) -> datetime:
    return datetime(v.year, v.month, v.day, v.hour, v.minute, v.second)


class CalendarioOutlook:
    modo = "outlook"

    def _calendario(self):
        return _app().GetNamespace("MAPI").GetDefaultFolder(OL_FOLDER_CALENDAR)

    # --- escribir ---------------------------------------------------------------
    def _llenar(self, cita, rec) -> None:
        ini = rec.inicio_dt or datetime.now()
        fin = rec.fin_dt or ini + timedelta(minutes=30)
        cita.Subject = rec.titulo
        cita.Start = ini.strftime("%Y-%m-%d %H:%M")
        cita.End = fin.strftime("%Y-%m-%d %H:%M")
        cita.Location = rec.lugar or ""
        cita.Body = (rec.detalle or "") + "\n\n[Agente Enaap]"
        aviso = int((ini - rec.dt).total_seconds() // 60) if rec.dt and rec.dt <= ini else 10
        cita.ReminderSet = True
        cita.ReminderMinutesBeforeStart = max(0, aviso)
        try:
            cita.Categories = "Agente Enaap"
        except Exception:
            pass

    def crear_evento(self, rec) -> str:
        cita = _app().CreateItem(OL_APPOINTMENT)
        self._llenar(cita, rec)
        cita.Save()
        return cita.EntryID

    def actualizar_evento(self, rec) -> None:
        try:
            cita = _app().GetNamespace("MAPI").GetItemFromID(rec.enlaces["outlook"])
        except Exception:
            rec.enlaces["outlook"] = self.crear_evento(rec)      # la borraron en Outlook: recrear
            return
        self._llenar(cita, rec)
        if not rec.pendiente and not cita.Subject.startswith("✔ "):
            cita.Subject = "✔ " + cita.Subject
            cita.ReminderSet = False
        cita.Save()

    def eliminar_evento(self, entry_id: str) -> None:
        try:
            _app().GetNamespace("MAPI").GetItemFromID(entry_id).Delete()
        except Exception:
            pass

    # --- leer -------------------------------------------------------------------
    def eventos(self, desde: datetime, hasta: datetime) -> list[dict]:
        items = self._calendario().Items
        items.Sort("[Start]")
        items.IncludeRecurrences = True
        filtro = f"[Start] <= '{_fecha_jet(hasta)}' AND [End] >= '{_fecha_jet(desde)}'"
        out = []
        res = items.Restrict(filtro)
        it = res.GetFirst()
        n = 0
        while it is not None and n < 2000:
            n += 1
            try:
                ini, fin = _dt(it.Start), _dt(it.End)
                if ini > hasta:
                    break
                try:
                    uid = it.GlobalAppointmentID
                except Exception:
                    uid = ""
                out.append({"id": f"ol:{it.EntryID}:{ini:%Y%m%d%H%M}", "entry_id": it.EntryID,
                            "uid": uid, "titulo": it.Subject or "(sin título)", "inicio": ini, "fin": fin,
                            "todo_el_dia": bool(it.AllDayEvent), "lugar": it.Location or "",
                            "calendario": "Outlook", "fuente": "outlook",
                            "enaap": "Agente Enaap" in (getattr(it, "Categories", "") or "")})
            except Exception:
                pass
            it = res.GetNext()
        return out
