"""
Lector de Mozilla Thunderbird.

Thunderbird guarda cada carpeta dentro del perfil:
  <perfil>\\Mail\\<cuenta>\\Inbox  o  <perfil>\\ImapMail\\<servidor>\\INBOX
como un archivo mbox (lo normal) o como carpeta maildir ("un archivo por mensaje").
Los perfiles pueden estar en %APPDATA%\\Thunderbird, en la version de la Microsoft
Store (%LOCALAPPDATA%\\Packages\\...Thunderbird...\\LocalCache\\Roaming\\Thunderbird),
en Linux/Mac, o en una carpeta elegida a mano (Thunderbird portable).
Para no cargar bandejas de varios GB solo se lee el final del archivo.
El estado leido/no leido sale de la cabecera X-Mozilla-Status (bit 0x0001).
"""

from __future__ import annotations

import email
import email.policy
import hashlib
import os
import re
import sys
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Optional

from ..ics import parsear_convocatoria
from ..models import Correo

MSG_READ = 0x0001
MSG_EXPUNGED = 0x0008
COLA_BYTES = 12 * 1024 * 1024
MAX_COLA_BYTES = 256 * 1024 * 1024     # tope al buscar pendientes antiguos en bandejas grandes
MAX_CORREOS = 3000


def bases_thunderbird(extra: list[str] | None = None) -> list[Path]:
    """Carpetas raiz de Thunderbird (las que contienen profiles.ini / Profiles)."""
    cand: list[Path] = [Path(x) for x in (extra or []) if x]
    if os.environ.get("APPDATA"):
        cand.append(Path(os.environ["APPDATA"]) / "Thunderbird")
    local = os.environ.get("LOCALAPPDATA")
    if local:                              # version de la Microsoft Store (MSIX)
        try:
            for pkg in (Path(local) / "Packages").glob("*Thunderbird*"):
                cand.append(pkg / "LocalCache" / "Roaming" / "Thunderbird")
        except OSError:
            pass
    h = Path.home()
    cand += [h / ".thunderbird", h / "snap/thunderbird/common/.thunderbird",
             h / ".var/app/org.mozilla.Thunderbird/.thunderbird", h / "Library/Thunderbird"]
    vistos, out = set(), []
    for c in cand:
        try:
            ok = c.is_dir()
        except OSError:
            ok = False
        if ok and str(c).lower() not in vistos:
            vistos.add(str(c).lower())
            out.append(c)
    return out


def es_perfil(p: Path) -> bool:
    return (p / "prefs.js").is_file() or (p / "Mail").is_dir() or (p / "ImapMail").is_dir()


def perfiles_en(ruta: Path) -> list[Path]:
    """Perfiles dentro de una ruta elegida a mano: el propio perfil, la carpeta
    Profiles o la carpeta raiz de Thunderbird (portable: Data\\profile)."""
    if es_perfil(ruta):
        return [ruta]
    out = []
    for sub in (ruta, ruta / "Profiles", ruta / "Data", ruta / "Data" / "profile"):
        if es_perfil(sub):
            out.append(sub)
        elif sub.is_dir():
            out += [p for p in sub.iterdir() if p.is_dir() and es_perfil(p)]
    return list(dict.fromkeys(out))


def perfiles_thunderbird(extra: list[str] | None = None) -> list[Path]:
    out = []
    for b in bases_thunderbird(extra):
        out += perfiles_en(b)
    return sorted(set(out), key=lambda p: p.stat().st_mtime, reverse=True)


def bandeja_de(carpeta: Path) -> Optional[Path]:
    """Bandeja de entrada de una carpeta de cuenta: archivo mbox o carpeta maildir."""
    for nombre in ("INBOX", "Inbox"):
        f = carpeta / nombre
        if f.is_file() or (f.is_dir() and ((f / "cur").is_dir() or (f / "new").is_dir())):
            return f
    return None


def bandejas(perfil: Path) -> list[Path]:
    out = []
    for raiz in ("Mail", "ImapMail"):
        d = perfil / raiz
        if not d.is_dir():
            continue
        for cuenta in d.iterdir():
            b = bandeja_de(cuenta) if cuenta.is_dir() else None
            if b:
                out.append(b)
    return out


def _fecha_rapida(crudo: bytes):
    m = re.search(rb"^Date:\s*(.+)$", crudo[:4000], re.M | re.I)
    if not m:
        return None
    try:
        d = parsedate_to_datetime(m.group(1).decode("latin-1").strip())
        return d.astimezone().replace(tzinfo=None) if d.tzinfo else d
    except Exception:
        return None


def leer_bandeja_desde(ruta: Path, n: int, limite) -> list[bytes]:
    """Al menos los `n` ultimos mensajes y todos los posteriores a `limite`.
    En mbox grandes va leyendo un trozo final cada vez mayor (12 MB, 24 MB...)."""
    if limite is None or ruta.is_dir():
        return leer_bandeja(ruta, MAX_CORREOS if limite is not None else n)
    tam, trozo = ruta.stat().st_size, COLA_BYTES
    while True:
        crudos = leer_cola_mbox(ruta, trozo)
        primero = next((d for d in map(_fecha_rapida, crudos) if d), None)
        if trozo >= tam or trozo >= MAX_COLA_BYTES or len(crudos) >= MAX_CORREOS or \
                (primero is not None and primero < limite):
            return crudos[-MAX_CORREOS:]
        trozo *= 2


def leer_bandeja(ruta: Path, n: int = 100) -> list[bytes]:
    if ruta.is_dir():                      # maildir: un archivo por mensaje
        archivos = []
        for sub in ("cur", "new"):
            d = ruta / sub
            if d.is_dir():
                archivos += [f for f in d.iterdir() if f.is_file()]
        archivos.sort(key=lambda f: f.stat().st_mtime)
        out = []
        for f in archivos[-n:]:
            try:
                out.append(f.read_bytes())
            except OSError:
                continue
        return out
    return leer_cola_mbox(ruta)[-n:]


def leer_cola_mbox(ruta: Path, max_bytes: int = COLA_BYTES) -> list[bytes]:
    tam = ruta.stat().st_size
    with open(ruta, "rb") as fh:
        if tam > max_bytes:
            fh.seek(tam - max_bytes)
            datos = fh.read()
            corte = datos.find(b"\nFrom ")
            datos = datos[corte + 1:] if corte >= 0 else b""
        else:
            datos = fh.read()
    partes = re.split(rb"(?:^|\n)From [^\n]*\n", datos)
    return [p for p in partes if p.strip()]


def _decodificar(valor) -> str:
    return str(valor or "").strip()


def mensaje_a_correo(crudo: bytes, origen_archivo: str = "") -> Optional[Correo]:
    try:
        msg = email.message_from_bytes(crudo, policy=email.policy.default)
    except Exception:
        return None
    estado = msg.get("X-Mozilla-Status", "0000")
    try:
        flags = int(str(estado).strip(), 16)
    except ValueError:
        flags = 0
    if flags & MSG_EXPUNGED:
        return None
    try:
        recibido = parsedate_to_datetime(str(msg.get("Date")))
        recibido = recibido.astimezone().replace(tzinfo=None) if recibido.tzinfo else recibido
    except Exception:
        recibido = datetime.now()

    cuerpo, conv = "", None
    for parte in msg.walk():
        ctype = parte.get_content_type()
        try:
            if ctype == "text/calendar" or parte.get_filename("").lower().endswith(".ics"):
                contenido = parte.get_content()
                if isinstance(contenido, bytes):
                    contenido = contenido.decode("utf-8", "ignore")
                conv = parsear_convocatoria(contenido) or conv
            elif ctype == "text/plain" and not cuerpo and not parte.get_filename():
                cuerpo = str(parte.get_content())[:4000]
        except Exception:
            continue

    mid = _decodificar(msg.get("Message-ID")) or hashlib.sha1(crudo[:2048]).hexdigest()
    prioridad = str(msg.get("X-Priority", "3")).strip()[:1]
    return Correo(
        id=mid,
        asunto=_decodificar(msg.get("Subject")) or "(sin asunto)",
        remitente=_decodificar(msg.get("From")),
        recibido=recibido,
        leido=bool(flags & MSG_READ),
        importante=prioridad in ("1", "2") or "high" in str(msg.get("Importance", "")).lower(),
        cuerpo=cuerpo,
        es_convocatoria=conv is not None,
        convocatoria=conv,
        origen="thunderbird",
    )


def _id_de(crudo: bytes) -> str:
    m = re.search(rb"^Message-ID:\s*(.+)$", crudo[:16000], re.M | re.I)
    if m:
        return m.group(1).decode("latin-1").strip()
    return hashlib.sha1(crudo[:2048]).hexdigest()


def buscar_crudo(bandeja: Path, correo_id: str) -> Optional[bytes]:
    """Devuelve el mensaje completo con ese id (busca en un trozo final cada vez mayor)."""
    clave = correo_id.encode("latin-1", "ignore")
    if bandeja.is_dir():
        for crudo in leer_bandeja(bandeja, MAX_CORREOS):
            if clave in crudo[:16000] and _id_de(crudo) == correo_id:
                return crudo
        return None
    tam, trozo = bandeja.stat().st_size, COLA_BYTES
    while True:
        crudos = leer_cola_mbox(bandeja, trozo)
        for crudo in reversed(crudos):
            if (clave in crudo[:16000] or len(correo_id) == 40) and _id_de(crudo) == correo_id:
                return crudo
        if trozo >= tam:
            return None
        trozo *= 2


def exe_thunderbird(perfil: Optional[Path] = None) -> Optional[str]:
    """Ruta de thunderbird.exe (instalado, Microsoft Store o portable)."""
    import shutil
    if sys.platform == "win32":
        try:
            import winreg
            for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(raiz, r"Software\Microsoft\Windows\CurrentVersion\App Paths"
                                              r"\thunderbird.exe") as k:
                        ruta = winreg.QueryValue(k, None)
                        if ruta and Path(ruta.strip('"')).is_file():
                            return ruta.strip('"')
                except OSError:
                    continue
        except ImportError:
            pass
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            if base and (Path(base) / "Mozilla Thunderbird" / "thunderbird.exe").is_file():
                return str(Path(base) / "Mozilla Thunderbird" / "thunderbird.exe")
        if perfil:                      # Thunderbird portable: ...\ThunderbirdPortable\Data\profile
            for sube in perfil.parents[:4]:
                for nombre in ("ThunderbirdPortable.exe", "thunderbird.exe"):
                    if (sube / nombre).is_file():
                        return str(sube / nombre)
    return shutil.which("thunderbird")   # incluye el alias de la Microsoft Store


class LectorThunderbird:
    nombre = "Thunderbird"

    def __init__(self, perfil: str = "", cuenta: str = "", nombre: str = ""):
        self.perfil = Path(perfil) if perfil else None
        self.cuenta = Path(cuenta) if cuenta else None     # carpeta de la cuenta elegida
        self.nombre_cuenta = nombre
        self._ubic: dict[str, Path] = {}       # id de correo -> bandeja donde esta

    def _perfil(self) -> Optional[Path]:
        if self.perfil and self.perfil.is_dir():
            return self.perfil
        ps = perfiles_thunderbird()
        return ps[0] if ps else None

    def ultimos(self, n: int = 50, dias: int = 0) -> list[Correo]:
        limite = datetime.now() - timedelta(days=dias) if dias else None
        if self.cuenta and self.cuenta.is_dir():
            b = bandeja_de(self.cuenta)
            lista = [b] if b else []
        else:
            perfil = self._perfil()
            if not perfil:
                raise FileNotFoundError("No se encontró un perfil de Thunderbird")
            lista = bandejas(perfil)
        correos: list[Correo] = []
        for bandeja in lista:
            for crudo in leer_bandeja_desde(bandeja, n * 2, limite):
                c = mensaje_a_correo(crudo, str(bandeja))
                if c:
                    c.cuenta = self.nombre_cuenta or bandeja.parent.name
                    self._ubic[c.id] = bandeja
                    correos.append(c)
        vistos, unicos = set(), []
        for c in sorted(correos, key=lambda c: c.recibido, reverse=True):
            if c.id not in vistos:
                vistos.add(c.id)
                unicos.append(c)
        if limite is None:
            return unicos[:n]
        return [c for i, c in enumerate(unicos) if i < n or c.recibido >= limite]

    def marcar_leido(self, correo_id: str) -> None:
        pass        # Thunderbird bloquea sus mbox; el estado se gestiona en la app

    def abrir(self, correo_id: str) -> None:
        """Abre el mensaje en Thunderbird (como .eml); si no se encuentra Thunderbird,
        con el programa predeterminado para archivos .eml."""
        bandeja = self._ubic.get(correo_id)
        if bandeja is None:
            raise FileNotFoundError("No encuentro ese correo; pulsa «Revisar ahora» e inténtalo de nuevo")
        crudo = buscar_crudo(bandeja, correo_id)
        if crudo is None:
            raise FileNotFoundError("El correo ya no está en la bandeja (¿se movió o se borró?)")
        from ..config import dir_datos
        carpeta = dir_datos() / "correos_abiertos"
        carpeta.mkdir(exist_ok=True)
        for viejo in carpeta.glob("*.eml"):            # limpiar los abiertos antes
            try:
                viejo.unlink()
            except OSError:
                pass
        eml = carpeta / f"correo_{hashlib.sha1(correo_id.encode()).hexdigest()[:10]}.eml"
        eml.write_bytes(crudo)
        exe = exe_thunderbird(self.perfil)
        if exe:
            import subprocess
            subprocess.Popen([exe, str(eml)], close_fds=True,
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        elif sys.platform == "win32":
            os.startfile(str(eml))                       # noqa: S606 (programa predeterminado)
        else:
            import webbrowser
            webbrowser.open(eml.as_uri())
