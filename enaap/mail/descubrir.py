"""
Descubre las cuentas de correo disponibles en el equipo para elegir con cual trabajar.

Cada cuenta es un dict:
  {"cliente": "outlook"|"thunderbird", "id": str, "nombre": str, "detalle": str,
   "perfil": str}            # perfil = carpeta del perfil de Thunderbird
`id` vacio significa "todas las cuentas" de ese cliente.
"""

from __future__ import annotations

import configparser
import os
import re
import sys
from pathlib import Path

from .thunderbird import bandejas


# ---------------------------------------------------------------- Outlook
# CO_E_CLASSSTRING / REGDB_E_CLASSNOTREG: la clase Outlook.Application no existe
_SIN_OUTLOOK = (-2147221005, -2147221164)


def cuentas_outlook() -> list[dict]:
    """Cuentas y buzones del perfil de Outlook (usa COM; solo Windows)."""
    if sys.platform != "win32":
        return []
    import pythoncom
    import pywintypes
    import win32com.client
    pythoncom.CoInitialize()
    try:
        try:
            app = win32com.client.Dispatch("Outlook.Application")
        except pywintypes.com_error as e:
            if e.args and e.args[0] in _SIN_OUTLOOK:
                return []                       # Outlook no esta instalado: no es un error
            raise RuntimeError("Outlook no respondió (¿está abierto con un diálogo pendiente?)") from e
        ns = app.GetNamespace("MAPI")
        nombres = {}
        try:
            for i in range(1, ns.Accounts.Count + 1):
                a = ns.Accounts.Item(i)
                try:
                    nombres[a.DeliveryStore.StoreID] = a.SmtpAddress or a.DisplayName
                except Exception:
                    pass
        except Exception:
            pass
        out = []
        for i in range(1, ns.Stores.Count + 1):
            st = ns.Stores.Item(i)
            try:
                st.GetDefaultFolder(6)          # solo buzones con Bandeja de entrada
            except Exception:
                continue
            sid = st.StoreID
            out.append({"cliente": "outlook", "id": sid,
                        "nombre": nombres.get(sid) or st.DisplayName,
                        "detalle": f"Outlook · {st.DisplayName}", "perfil": ""})
        return out
    finally:
        pythoncom.CoUninitialize()


# ---------------------------------------------------------------- Thunderbird
def _bases_thunderbird() -> list[Path]:
    bases = []
    if os.environ.get("APPDATA"):
        bases.append(Path(os.environ["APPDATA"]) / "Thunderbird")
    bases += [Path.home() / ".thunderbird", Path.home() / "Library/Thunderbird"]
    return [b for b in bases if b.is_dir()]


def perfiles_ini() -> list[tuple[str, Path]]:
    """(nombre, carpeta) de cada perfil declarado en profiles.ini."""
    out = []
    for base in _bases_thunderbird():
        ini = base / "profiles.ini"
        if not ini.is_file():
            continue
        cp = configparser.ConfigParser(interpolation=None)
        try:
            cp.read(ini, encoding="utf-8")
        except (configparser.Error, OSError):
            continue
        for sec in cp.sections():
            if not sec.lower().startswith("profile") or "Path" not in cp[sec]:
                continue
            ruta = cp[sec]["Path"]
            p = (base / ruta) if cp[sec].get("IsRelative", "1") == "1" else Path(ruta)
            if p.is_dir():
                out.append((cp[sec].get("Name", p.name), p))
    return out


_PREF = re.compile(r'user_pref\("mail\.server\.(server\d+)\.([\w.-]+)",\s*(.+?)\);')


def servidores_prefs(perfil: Path) -> dict[str, dict]:
    """Lee mail.server.serverN.* de prefs.js."""
    datos: dict[str, dict] = {}
    try:
        texto = (perfil / "prefs.js").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return datos
    for srv, clave, valor in _PREF.findall(texto):
        valor = valor.strip()
        if valor.startswith('"') and valor.endswith('"'):
            valor = valor[1:-1].encode().decode("unicode_escape", "ignore")
        datos.setdefault(srv, {})[clave] = valor
    return datos


def _carpeta_servidor(perfil: Path, s: dict) -> Path | None:
    rel = s.get("directory-rel", "")
    if rel.startswith("[ProfD]"):
        return perfil / rel[len("[ProfD]"):]
    if s.get("directory"):
        return Path(s["directory"])
    return None


def cuentas_thunderbird() -> list[dict]:
    out = []
    vistos = set()
    perfiles = perfiles_ini()
    if not perfiles:                       # sin profiles.ini: buscar carpetas sueltas
        from .thunderbird import perfiles_thunderbird
        perfiles = [(p.name, p) for p in perfiles_thunderbird()]
    for nombre_perfil, perfil in perfiles:
        encontrados = 0
        for s in servidores_prefs(perfil).values():
            carpeta = _carpeta_servidor(perfil, s)
            if not carpeta or not any((carpeta / n).is_file() for n in ("INBOX", "Inbox")):
                continue
            clave = str(carpeta).lower()
            if clave in vistos:
                continue
            vistos.add(clave)
            nombre = s.get("name") or s.get("userName") or carpeta.name
            tipo = s.get("type", "").upper()
            out.append({"cliente": "thunderbird", "id": str(carpeta), "nombre": nombre,
                        "detalle": f"Thunderbird · perfil {nombre_perfil}" + (f" · {tipo}" if tipo else ""),
                        "perfil": str(perfil)})
            encontrados += 1
        if not encontrados:                # prefs.js ilegible: una entrada por bandeja
            for bandeja in bandejas(perfil):
                carpeta = bandeja.parent
                if str(carpeta).lower() in vistos:
                    continue
                vistos.add(str(carpeta).lower())
                out.append({"cliente": "thunderbird", "id": str(carpeta), "nombre": carpeta.name,
                            "detalle": f"Thunderbird · perfil {nombre_perfil}", "perfil": str(perfil)})
    return out


def descubrir() -> tuple[list[dict], list[str]]:
    """Todas las cuentas de ambos clientes + avisos de lo que no se pudo leer."""
    cuentas, avisos = [], []
    for nombre, fn in (("Outlook", cuentas_outlook), ("Thunderbird", cuentas_thunderbird)):
        try:
            cuentas += fn()
        except Exception as e:
            avisos.append(f"{nombre}: {e}")
    return cuentas, avisos
