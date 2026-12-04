"""
Descubre las cuentas de correo disponibles en el equipo para elegir con cual trabajar.

Cada cuenta es un dict:
  {"cliente": "outlook"|"thunderbird", "id": str, "nombre": str, "detalle": str,
   "perfil": str}            # perfil = carpeta del perfil de Thunderbird
`id` vacio significa "todas las cuentas" de ese cliente.
"""

from __future__ import annotations

import configparser
import json
import os
import re
import sys
from pathlib import Path

from .thunderbird import bandeja_de, bandejas, bases_thunderbird, perfiles_en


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
def perfiles_ini(extra: list[str] | None = None) -> list[tuple[str, Path]]:
    """(nombre, carpeta) de cada perfil: los de profiles.ini de cada instalacion
    (normal, Microsoft Store, Linux/Mac) y los de las carpetas elegidas a mano."""
    out = []
    for base in bases_thunderbird(extra):
        ini = base / "profiles.ini"
        if not ini.is_file():
            out += [(p.name, p) for p in perfiles_en(base)]    # portable / perfil suelto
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
            try:                    # cadena JS: json respeta tildes y \\ de rutas Windows
                valor = json.loads(valor)
            except ValueError:
                valor = valor[1:-1].replace("\\\\", "\\")
        datos.setdefault(srv, {})[clave] = valor
    return datos


def _carpeta_servidor(perfil: Path, s: dict) -> Path | None:
    rel = s.get("directory-rel", "")
    if rel.startswith("[ProfD]"):
        return perfil / rel[len("[ProfD]"):]
    if s.get("directory"):
        return Path(s["directory"])
    return None


def cuentas_thunderbird(extra: list[str] | None = None) -> list[dict]:
    out = []
    vistos = set()
    perfiles = list(dict.fromkeys(perfiles_ini(extra)))
    for nombre_perfil, perfil in perfiles:
        encontrados = 0
        for s in servidores_prefs(perfil).values():
            carpeta = _carpeta_servidor(perfil, s)
            if not carpeta or not carpeta.is_dir() or not bandeja_de(carpeta):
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


# ---------------------------------------------------------------- todas las unidades
_SALTAR = {"windows", "$recycle.bin", "system volume information", "recovery", "programdata",
           "program files", "program files (x86)", "msocache", "perflogs", "$windows.~bt",
           "$windows.~ws", "intel", "amd", "nvidia", "drivers", "node_modules", ".git",
           "appdata\\local\\temp", "onedrive"}


def unidades_locales() -> list[Path]:
    """Unidades fijas y extraibles (C:, D:, USB...). Se omiten las de red y CD."""
    if sys.platform != "win32":
        return []
    import ctypes
    import string
    k32 = ctypes.windll.kernel32
    mascara = k32.GetLogicalDrives()
    out = []
    for i, letra in enumerate(string.ascii_uppercase):
        if mascara & (1 << i):
            raiz = f"{letra}:\\"
            if k32.GetDriveTypeW(raiz) in (2, 3):     # 2 = extraible, 3 = fija
                out.append(Path(raiz))
    return out


def buscar_en_unidades(raices: list[Path] | None = None, profundidad: int = 7,
                       limite_s: float = 25.0) -> list[Path]:
    """Busca perfiles de Thunderbird (carpeta con prefs.js y Mail/ImapMail, o con
    profiles.ini) en todas las unidades. Acotado en profundidad y tiempo."""
    import time
    raices = unidades_locales() if raices is None else raices
    fin = time.time() + limite_s
    hallados: list[Path] = []
    for raiz in raices:
        pila = [(raiz, 0)]
        while pila and time.time() < fin:
            carpeta, nivel = pila.pop()
            try:
                with os.scandir(carpeta) as it:
                    hijos = [e for e in it if e.is_dir(follow_symlinks=False)]
            except OSError:
                continue
            nombres = {e.name.lower() for e in hijos}
            try:
                tiene_prefs = (carpeta / "prefs.js").is_file()
                tiene_ini = (carpeta / "profiles.ini").is_file()
            except OSError:
                tiene_prefs = tiene_ini = False
            if tiene_prefs and ({"mail", "imapmail"} & nombres):
                hallados.append(carpeta)
                continue                      # no bajar dentro de un perfil
            if tiene_ini:
                hallados.append(carpeta)
                continue
            if nivel >= profundidad:
                continue
            for e in hijos:
                n = e.name.lower()
                if n in _SALTAR or n.startswith(("$", ".")) and n not in (".thunderbird",):
                    continue
                ruta = Path(e.path)
                if str(ruta).lower().endswith(("appdata\\local\\temp", "appdata\\local\\microsoft")):
                    continue
                pila.append((ruta, nivel + 1))
    return list(dict.fromkeys(hallados))


def descubrir(extra_thunderbird: list[str] | None = None,
              todas_las_unidades: bool = False) -> tuple[list[dict], list[str]]:
    """Todas las cuentas de ambos clientes + avisos de lo que no se pudo leer.
    Con `todas_las_unidades`, busca tambien perfiles de Thunderbird en D:, E:, USB..."""
    cuentas, avisos = [], []
    extra_thunderbird = list(extra_thunderbird or [])
    if todas_las_unidades:
        try:
            extra_thunderbird += [str(p) for p in buscar_en_unidades()]
        except Exception as e:
            avisos.append(f"Búsqueda en unidades: {e}")
    for nombre, fn in (("Outlook", cuentas_outlook),
                       ("Thunderbird", lambda: cuentas_thunderbird(extra_thunderbird))):
        try:
            cuentas += fn()
        except Exception as e:
            avisos.append(f"{nombre}: {e}")
    return cuentas, avisos


def donde_busque(extra: list[str] | None = None) -> list[str]:
    """Ubicaciones de Thunderbird revisadas (para el mensaje de ayuda)."""
    return [str(b) for b in bases_thunderbird(extra)]
