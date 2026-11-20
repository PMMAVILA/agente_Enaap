"""
Lector de Mozilla Thunderbird.

Thunderbird guarda cada carpeta como un archivo mbox dentro del perfil:
  %APPDATA%\\Thunderbird\\Profiles\\<perfil>\\Mail\\<cuenta>\\Inbox
  %APPDATA%\\Thunderbird\\Profiles\\<perfil>\\ImapMail\\<servidor>\\INBOX
Para no cargar bandejas de varios GB solo se lee el final del archivo.
El estado leido/no leido sale de la cabecera X-Mozilla-Status (bit 0x0001).
"""

from __future__ import annotations

import email
import email.policy
import hashlib
import os
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Optional

from ..ics import parsear_convocatoria
from ..models import Correo

MSG_READ = 0x0001
MSG_EXPUNGED = 0x0008
COLA_BYTES = 12 * 1024 * 1024


def perfiles_thunderbird() -> list[Path]:
    bases = []
    if os.environ.get("APPDATA"):
        bases.append(Path(os.environ["APPDATA"]) / "Thunderbird" / "Profiles")
    bases += [Path.home() / ".thunderbird", Path.home() / "Library/Thunderbird/Profiles"]
    out = []
    for b in bases:
        if b.is_dir():
            out += [p for p in b.iterdir() if p.is_dir()]
    return sorted(out, key=lambda p: p.stat().st_mtime, reverse=True)


def bandejas(perfil: Path) -> list[Path]:
    out = []
    for raiz in ("Mail", "ImapMail"):
        d = perfil / raiz
        if not d.is_dir():
            continue
        for cuenta in d.iterdir():
            for nombre in ("INBOX", "Inbox"):
                f = cuenta / nombre
                if f.is_file():
                    out.append(f)
                    break
    return out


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


class LectorThunderbird:
    nombre = "Thunderbird"

    def __init__(self, perfil: str = "", cuenta: str = "", nombre: str = ""):
        self.perfil = Path(perfil) if perfil else None
        self.cuenta = Path(cuenta) if cuenta else None     # carpeta de la cuenta elegida
        self.nombre_cuenta = nombre

    def _perfil(self) -> Optional[Path]:
        if self.perfil and self.perfil.is_dir():
            return self.perfil
        ps = perfiles_thunderbird()
        return ps[0] if ps else None

    def ultimos(self, n: int = 50) -> list[Correo]:
        if self.cuenta and self.cuenta.is_dir():
            lista = [self.cuenta / x for x in ("INBOX", "Inbox") if (self.cuenta / x).is_file()][:1]
        else:
            perfil = self._perfil()
            if not perfil:
                raise FileNotFoundError("No se encontró un perfil de Thunderbird")
            lista = bandejas(perfil)
        correos: list[Correo] = []
        for bandeja in lista:
            for crudo in leer_cola_mbox(bandeja)[-n * 2:]:
                c = mensaje_a_correo(crudo, str(bandeja))
                if c:
                    c.cuenta = self.nombre_cuenta or bandeja.parent.name
                    correos.append(c)
        vistos, unicos = set(), []
        for c in sorted(correos, key=lambda c: c.recibido, reverse=True):
            if c.id not in vistos:
                vistos.add(c.id)
                unicos.append(c)
        return unicos[:n]

    def marcar_leido(self, correo_id: str) -> None:
        pass        # Thunderbird bloquea sus mbox; el estado se gestiona en la app

    def abrir(self, correo_id: str) -> None:
        pass
