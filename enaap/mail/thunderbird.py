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
import time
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


# Carpetas que NO son pendientes (enviados, borradores, papelera, spam, archivados...)
EXCLUIR = {"sent", "sent mail", "sent items", "enviados", "elementos enviados", "drafts", "borradores",
           "trash", "papelera", "deleted", "deleted items", "elementos eliminados", "junk", "spam",
           "correo no deseado", "bulk mail", "templates", "plantillas", "outbox", "unsent messages",
           "bandeja de salida", "archives", "archive", "archivo", "archivos", "[gmail]"}


def _es_carpeta_correo(p: Path) -> bool:
    if p.is_file():
        return not p.suffix and (p.with_name(p.name + ".msf").is_file() or p.name.upper() == "INBOX")
    return p.is_dir() and ((p / "cur").is_dir() or (p / "new").is_dir())


def carpetas_cuenta(carpeta: Path, todas: bool = True, limite: int = 200) -> list[tuple[str, Path]]:
    """(nombre visible, ruta) de la bandeja de entrada y, con `todas`, de sus subcarpetas y
    de las carpetas propias de la cuenta (sin enviados, papelera, spam, archivados...)."""
    out: list[tuple[str, Path]] = []
    b = bandeja_de(carpeta)
    if b:
        out.append(("Bandeja de entrada", b))
    if not todas:
        return out

    def recorrer(base: Path, prefijo: str, nivel: int):
        if nivel > 6 or len(out) >= limite:
            return
        try:
            hijos = sorted(base.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            return
        for h in hijos:
            nombre = h.name[:-4] if h.name.endswith(".sbd") else h.name
            if nombre.lower() in EXCLUIR or h.suffix in (".msf", ".dat", ".json", ".html", ".sqlite"):
                continue
            if h.name.endswith(".sbd") and h.is_dir():
                padre = "Bandeja de entrada" if nombre.upper() == "INBOX" else nombre
                recorrer(h, f"{prefijo}{padre}/", nivel + 1)
            elif _es_carpeta_correo(h) and not (nivel == 0 and nombre.upper() == "INBOX"):
                out.append((f"{prefijo}{nombre}", h))
    recorrer(carpeta, "", 0)
    return out


ENVIADOS = {"sent", "sent mail", "sent items", "enviados", "elementos enviados", "sent messages"}


def carpetas_enviados(carpeta: Path) -> list[Path]:
    """Carpetas de enviados de una cuenta (incluye [Gmail]/Enviados y similares)."""
    out: list[Path] = []

    def recorrer(base: Path, nivel: int):
        if nivel > 3:
            return
        try:
            hijos = list(base.iterdir())
        except OSError:
            return
        for h in hijos:
            nombre = (h.name[:-4] if h.name.endswith(".sbd") else h.name).lower()
            if h.name.endswith(".sbd") and h.is_dir():
                recorrer(h, nivel + 1)
            elif nombre in ENVIADOS and _es_carpeta_correo(h):
                out.append(h)
    recorrer(carpeta, 0)
    return out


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


def leer_bandeja_desde(ruta: Path, n: int, limite, tope: Optional[int] = None) -> list[bytes]:
    """Al menos los `n` ultimos mensajes y todos los posteriores a `limite`.
    En mbox grandes va leyendo un trozo final cada vez mayor (12 MB, 24 MB...)."""
    if limite is None or ruta.is_dir():
        return leer_bandeja(ruta, MAX_CORREOS if limite is not None else n)
    tam, trozo = ruta.stat().st_size, COLA_BYTES
    while True:
        crudos = leer_cola_mbox(ruta, trozo)
        primero = next((d for d in map(_fecha_rapida, crudos) if d), None)
        if trozo >= tam or trozo >= (tope or MAX_COLA_BYTES) or len(crudos) >= MAX_CORREOS or \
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
    return _partir_mbox(datos)


def _partir_mbox(datos: bytes) -> list[bytes]:
    """Separa un mbox en mensajes con busquedas cortas (re.split sobre cientos de MB
    bloqueaba el interprete y congelaba la interfaz)."""
    out, pos, n = [], 0, len(datos)
    if datos.startswith(b"From "):
        fin = datos.find(b"\n", 0)
        pos = n if fin < 0 else fin + 1
    while pos < n:
        sig = datos.find(b"\nFrom ", pos)
        trozo = datos[pos:sig if sig >= 0 else n]
        if trozo.strip():
            out.append(trozo)
        if sig < 0:
            break
        fin = datos.find(b"\n", sig + 1)
        pos = n if fin < 0 else fin + 1
    return out


# --------------------------------------------------------------------------- mbox incremental
_VENTANAS: dict[str, dict] = {}     # ruta -> {"tam", "mtime", "param", "msgs": [(offset, Correo)]}


def _con_offsets(datos: bytes, base: int) -> list[tuple[int, bytes]]:
    """Como _partir_mbox pero devolviendo el offset de cada mensaje en el archivo."""
    out, pos, n = [], 0, len(datos)
    if datos.startswith(b"From "):
        fin = datos.find(b"\n", 0)
        pos = n if fin < 0 else fin + 1
    inicio = 0
    while pos < n:
        sig = datos.find(b"\nFrom ", pos)
        trozo = datos[pos:sig if sig >= 0 else n]
        if trozo.strip():
            out.append((base + inicio, trozo))
        if sig < 0:
            break
        inicio = sig + 1
        fin = datos.find(b"\n", sig + 1)
        pos = n if fin < 0 else fin + 1
    return out


def _leer_desde(ruta: Path, desde: int) -> tuple[int, bytes]:
    with open(ruta, "rb") as fh:
        fh.seek(desde)
        datos = fh.read()
    if desde and not datos.startswith(b"From "):          # alinear al inicio de un mensaje
        corte = datos.find(b"\nFrom ")
        if corte < 0:
            return desde + len(datos), b""
        desde, datos = desde + corte + 1, datos[corte + 1:]
    return desde, datos


_RE_ESTADO = re.compile(rb"^X-Mozilla-Status:\s*([0-9a-fA-F]{1,4})", re.M)


def _refrescar_marcas(ruta: Path, msgs: list) -> list:
    """Thunderbird cambia leido/borrado dentro del archivo: se relee solo esa cabecera."""
    vivos = []
    try:
        with open(ruta, "rb") as fh:
            for off, c in msgs:
                fh.seek(off)
                cab = fh.read(1500)
                m = _RE_ESTADO.search(cab)
                if m:
                    flags = int(m.group(1), 16)
                    if flags & MSG_EXPUNGED:
                        continue
                    c.leido = bool(flags & MSG_READ)
                vivos.append((off, c))
    except OSError:
        return msgs
    return vivos


def leer_mbox_incremental(ruta: Path, n_min: int, limite, tope: Optional[int] = None) -> list[Correo]:
    """Correos de un mbox leyendo solo lo nuevo: si el archivo crecio, solo lo agregado;
    si cambio sin crecer, solo las marcas de leido; si se achico (compactado), completo."""
    st = ruta.stat()
    param = (n_min, limite.date() if limite else None, tope)
    v = _VENTANAS.get(str(ruta))
    if v and v["param"] == param and st.st_size >= v["tam"]:
        if st.st_size == v["tam"] and st.st_mtime_ns == v["mtime"]:
            return [c for _, c in v["msgs"]]
        if st.st_size > v["tam"]:                             # llegaron correos nuevos
            base, datos = _leer_desde(ruta, v["tam"])
            for off, crudo in _con_offsets(datos, base):
                c = mensaje_a_correo(crudo, str(ruta))
                if c:
                    v["msgs"].append((off, c))
        v["msgs"] = _refrescar_marcas(ruta, v["msgs"])
        v["tam"], v["mtime"] = st.st_size, st.st_mtime_ns
        return [c for _, c in v["msgs"]]
    # lectura completa de la ventana necesaria (crece hasta cubrir el periodo)
    tam, trozo = st.st_size, COLA_BYTES
    while True:
        base, datos = _leer_desde(ruta, max(0, tam - trozo))
        pares = _con_offsets(datos, base)
        if limite is None:
            pares = pares[-max(1, n_min):] if n_min else pares
            break
        primero = next((d for d in (_fecha_rapida(x) for _, x in pares) if d), None)
        if trozo >= tam or trozo >= (tope or MAX_COLA_BYTES) or len(pares) >= MAX_CORREOS or \
                (primero is not None and primero < limite):
            pares = pares[-MAX_CORREOS:]
            break
        trozo *= 2
    msgs = []
    for off, crudo in pares:
        c = mensaje_a_correo(crudo, str(ruta))
        if c:
            msgs.append((off, c))
    _VENTANAS[str(ruta)] = {"tam": st.st_size, "mtime": st.st_mtime_ns, "param": param, "msgs": msgs}
    return [c for _, c in msgs]


def _decodificar(valor) -> str:
    return str(valor or "").strip()


_CACHE_MSG: dict[bytes, Optional[Correo]] = {}      # huella del mensaje -> Correo ya analizado
_CACHE_CARPETA: dict[str, tuple] = {}               # ruta -> (tamano, fecha mod., parametros, correos)


def _huella(crudo: bytes) -> bytes:
    return hashlib.sha1(crudo[:6000] + str(len(crudo)).encode()).digest()


def mensaje_a_correo(crudo: bytes, origen_archivo: str = "") -> Optional[Correo]:
    """Analiza un mensaje. Rapido: solo cabeceras + el inicio del texto; el mensaje completo
    solo si trae una convocatoria. Resultado en cache (no se re-analiza en cada revision)."""
    h = _huella(crudo)
    if h in _CACHE_MSG:
        c = _CACHE_MSG[h]
        return None if c is None else Correo(**{k: getattr(c, k) for k in c.__dataclass_fields__})
    c = _analizar(crudo)
    if len(_CACHE_MSG) > 60000:
        _CACHE_MSG.clear()
    _CACHE_MSG[h] = c
    return None if c is None else Correo(**{k: getattr(c, k) for k in c.__dataclass_fields__})


def _texto_cabecera(valor) -> str:
    """Decodifica =?utf-8?...?= y similares (tildes, ñ)."""
    if valor is None:
        return ""
    texto = str(valor)
    if any("\udc80" <= ch <= "\udcff" for ch in texto):
        # cabecera con UTF-8 "crudo" (sin =?utf-8?...?=): compat32 la deja con sustitutos
        crudo = texto.encode("ascii", "surrogateescape")
        try:
            texto = crudo.decode("utf-8")
        except UnicodeDecodeError:
            texto = crudo.decode("cp1252", "replace")
    try:
        from email.header import decode_header, make_header
        return str(make_header(decode_header(texto))).strip()
    except Exception:
        return texto.strip()


def _cabecera_cruda(cabeceras: bytes, nombre: bytes) -> Optional[str]:
    """Valor de una cabecera leido de los bytes originales (respeta UTF-8 sin codificar
    y lineas plegadas); luego se decodifican las partes =?...?=."""
    m = re.search(rb"^" + nombre + rb":[ \t]*(.*(?:\r?\n[ \t].*)*)", cabeceras, re.M | re.I)
    if not m:
        return None
    crudo = re.sub(rb"\r?\n[ \t]+", b" ", m.group(1)).strip()
    try:
        texto = crudo.decode("utf-8")
    except UnicodeDecodeError:
        texto = crudo.decode("cp1252", "replace")
    return _texto_cabecera(texto)


def _carga_texto(parte) -> str:
    datos = parte.get_payload(decode=True)
    if datos is None:
        v = parte.get_payload()
        return v if isinstance(v, str) else ""
    juego = parte.get_content_charset() or "utf-8"
    try:
        return datos.decode(juego, "replace")
    except LookupError:
        return datos.decode("utf-8", "replace")


def _fin_cabeceras(crudo: bytes) -> int:
    """Fin de las cabeceras con saltos LF o CRLF (Thunderbird en Windows usa CRLF)."""
    candidatos = [i for i in (crudo.find(b"\n\n"), crudo.find(b"\r\n\r\n")) if i >= 0]
    return min(candidatos) if candidatos else len(crudo)


def _analizar(crudo: bytes) -> Optional[Correo]:
    corte = _fin_cabeceras(crudo)
    con_ics = b"text/calendar" in crudo or b".ics" in crudo
    # cabeceras + ~12 KB del cuerpo bastan para asunto, fechas y el extracto
    trozo = crudo if con_ics else crudo[:corte + 12000]
    try:
        # compat32: 10 veces mas rapido que policy.default; las cabeceras se decodifican aparte
        msg = email.message_from_bytes(trozo, policy=email.policy.compat32)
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
        if parte.is_multipart():
            continue
        ctype = parte.get_content_type()
        nombre = (parte.get_filename() or "").lower()
        try:
            if ctype == "text/calendar" or nombre.endswith(".ics"):
                conv = parsear_convocatoria(_carga_texto(parte)) or conv
            elif ctype == "text/plain" and not cuerpo and not nombre:
                cuerpo = _carga_texto(parte)[:4000]
        except Exception:
            continue

    cab = crudo[:corte]
    mid = _cabecera_cruda(cab, b"Message-ID") or hashlib.sha1(crudo[:16000]).hexdigest()
    prioridad = str(msg.get("X-Priority", "3")).strip()[:1]
    return Correo(
        id=mid,
        asunto=_cabecera_cruda(cab, b"Subject") or "(sin asunto)",
        remitente=_cabecera_cruda(cab, b"From") or "",
        recibido=recibido,
        leido=bool(flags & MSG_READ),
        importante=prioridad in ("1", "2") or "high" in str(msg.get("Importance", "")).lower(),
        cuerpo=cuerpo,
        es_convocatoria=conv is not None,
        convocatoria=conv,
        origen="thunderbird",
        para=_cabecera_cruda(cab, b"To") or "",
        cc=_cabecera_cruda(cab, b"Cc") or "",
        refs=" ".join(x for x in ((_cabecera_cruda(cab, b"In-Reply-To") or ""),
                                  (_cabecera_cruda(cab, b"References") or "")) if x)[:2000],
    )


def _id_de(crudo: bytes) -> str:
    m = re.search(rb"^Message-ID:\s*(.+)$", crudo[:16000], re.M | re.I)
    if m:
        return m.group(1).decode("latin-1").strip()
    return hashlib.sha1(crudo[:16000]).hexdigest()


def buscar_crudo(bandeja: Path, correo_id: str, fecha=None) -> Optional[bytes]:
    """Devuelve el mensaje completo con ese id (y esa fecha, si hay ids repetidos)."""
    clave = correo_id.encode("latin-1", "ignore")

    def elegir(crudos):
        cands = [c for c in crudos if (clave in c[:16000] or len(correo_id) == 40) and _id_de(c) == correo_id]
        if not cands:
            return None
        if fecha is None or len(cands) == 1:
            return cands[-1]
        return min(cands, key=lambda c: abs(((_fecha_rapida(c) or fecha) - fecha).total_seconds()))

    if bandeja.is_dir():
        return elegir(leer_bandeja(bandeja, MAX_CORREOS))
    tam, trozo = bandeja.stat().st_size, COLA_BYTES
    while True:
        hallado = elegir(leer_cola_mbox(bandeja, trozo))
        if hallado is not None and (fecha is None or abs(((_fecha_rapida(hallado) or fecha) - fecha)
                                                         .total_seconds()) < 120):
            return hallado
        if trozo >= tam:
            return hallado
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

    def __init__(self, perfil: str = "", cuenta: str = "", nombre: str = "", todas_carpetas: bool = True,
                 en_proceso: bool = False):
        self.perfil = Path(perfil) if perfil else None
        self.cuenta = Path(cuenta) if cuenta else None     # carpeta de la cuenta elegida
        self.nombre_cuenta = nombre
        self.todas_carpetas = todas_carpetas
        self.en_proceso = en_proceso           # leer en el proceso trabajador (no traba la interfaz)
        self._ubic: dict[str, tuple] = {}      # id -> (carpeta, Message-ID original, fecha)
        self.estadisticas: list[dict] = []     # por carpeta: cuantos y desde que fecha

    def _perfil(self) -> Optional[Path]:
        if self.perfil and self.perfil.is_dir():
            return self.perfil
        ps = perfiles_thunderbird()
        return ps[0] if ps else None

    def ultimos(self, n: int = 50, dias: int = 0, solo_bandeja: bool = False,
                presupuesto_s: float = 20.0) -> list[Correo]:
        if self.en_proceso:
            from .trabajador import leer_en_proceso
            correos, self.estadisticas, ubic = leer_en_proceso(
                str(self.perfil or ""), str(self.cuenta or ""), self.nombre_cuenta, self.todas_carpetas,
                n, dias, solo_bandeja)
            self._ubic.update(ubic)
            return correos
        return self._ultimos_local(n, dias, solo_bandeja, presupuesto_s)

    def _ultimos_local(self, n: int = 50, dias: int = 0, solo_bandeja: bool = False,
                       presupuesto_s: float = 20.0) -> list[Correo]:
        """Lee la Bandeja de entrada y (si corresponde) subcarpetas.
        - `solo_bandeja`: pasada rapida para mostrar algo en segundos.
        - Una carpeta sin cambios (mismo tamano y fecha) no se vuelve a leer: cache.
        - Las subcarpetas tienen un tope de tiempo por revision; las que no alcancen se
          leen en la siguiente (con la cache, cada revision avanza)."""
        limite = datetime.now() - timedelta(days=dias) if dias else None
        if self.cuenta and self.cuenta.is_dir():
            lista = carpetas_cuenta(self.cuenta, self.todas_carpetas)
        else:
            perfil = self._perfil()
            if not perfil:
                raise FileNotFoundError("No se encontró un perfil de Thunderbird")
            lista = [(nombre, ruta) for b in bandejas(perfil)
                     for nombre, ruta in carpetas_cuenta(b.parent, self.todas_carpetas)]
        if solo_bandeja:
            lista = [x for x in lista if x[0] == "Bandeja de entrada"]
        correos: list[Correo] = []
        self.estadisticas = []
        inicio = time.monotonic()
        for nombre_carpeta, bandeja in lista:
            es_inbox = nombre_carpeta == "Bandeja de entrada"
            n_min = n * 2 if (es_inbox or not limite) else 0
            try:
                st = bandeja.stat()
                firma = (st.st_size, st.st_mtime, n_min, dias)
            except OSError:
                continue
            previo = _CACHE_CARPETA.get(str(bandeja))
            if previo and previo[0] == firma:
                leidos = [Correo(**{k: getattr(c, k) for k in c.__dataclass_fields__}) for c in previo[1]]
                estado = "sin cambios"
            elif not es_inbox and time.monotonic() - inicio > presupuesto_s:
                leidos = [Correo(**{k: getattr(c, k) for k in c.__dataclass_fields__})
                          for c in (previo[1] if previo else [])]
                estado = "pendiente (se lee en la próxima revisión)"
            else:
                tope = None if es_inbox else 48 * 1024 * 1024
                if bandeja.is_file():
                    crudos_c = leer_mbox_incremental(bandeja, n_min, limite, tope)
                else:
                    crudos_c = [c for c in (mensaje_a_correo(x, str(bandeja))
                                            for x in leer_bandeja_desde(bandeja, n_min, limite, tope)) if c]
                leidos = [Correo(**{k: getattr(c, k) for k in c.__dataclass_fields__}) for c in crudos_c
                          if limite is None or es_inbox or c.recibido >= limite]
                base = self.nombre_cuenta or bandeja.parent.name
                for c in leidos:
                    c.cuenta = base if es_inbox else f"{base} · {nombre_carpeta}"
                _CACHE_CARPETA[str(bandeja)] = (firma, [Correo(**{k: getattr(c, k) for k in c.__dataclass_fields__})
                                                        for c in leidos])
                estado = "leída"
            self.estadisticas.append({"cuenta": self.nombre_cuenta, "carpeta": nombre_carpeta,
                                      "ruta": str(bandeja), "correos": len(leidos), "estado": estado,
                                      "desde": min((c.recibido for c in leidos), default=None),
                                      "hasta": max((c.recibido for c in leidos), default=None)})
            for c in leidos:
                self._ubic.setdefault(c.id, (bandeja, c.id, c.recibido))
            correos += leidos
        # Duplicado = mismo Message-ID Y misma fecha. Algunos sistemas automaticos repiten el
        # Message-ID en correos distintos: esos se conservan con un id propio.
        vistos, usados, unicos = set(), {}, []
        for c in sorted(correos, key=lambda c: c.recibido, reverse=True):
            clave = (c.id, c.recibido.replace(second=0))
            if clave in vistos:
                continue
            vistos.add(clave)
            if c.id in usados:
                original = c.id
                c.id = f"{original}#{c.recibido:%Y%m%d%H%M%S}"
                self._ubic[c.id] = (self._ubic[original][0] if original in self._ubic else None,
                                    original, c.recibido)
            usados[c.id] = True
            unicos.append(c)
        if limite is None:
            return unicos[:n]
        return [c for i, c in enumerate(unicos) if i < n or c.recibido >= limite]

    def enviados(self, dias: int = 14) -> list[Correo]:
        """Correos enviados de los ultimos `dias` (para el seguimiento de respuestas)."""
        if self.en_proceso:
            from .trabajador import enviados_en_proceso
            correos, ubic = enviados_en_proceso(str(self.perfil or ""), str(self.cuenta or ""),
                                                self.nombre_cuenta, dias)
            self._ubic.update(ubic)
            return correos
        return self._enviados_local(dias)

    def _enviados_local(self, dias: int = 14) -> list[Correo]:
        limite = datetime.now() - timedelta(days=max(1, dias))
        if self.cuenta and self.cuenta.is_dir():
            cuentas = [self.cuenta]
        else:
            perfil = self._perfil()
            cuentas = [b.parent for b in bandejas(perfil)] if perfil else []
        out: list[Correo] = []
        for cuenta in cuentas:
            for carpeta in carpetas_enviados(cuenta):
                if carpeta.is_file():
                    leidos = leer_mbox_incremental(carpeta, 0, limite, 48 * 1024 * 1024)
                else:
                    leidos = [c for c in (mensaje_a_correo(x, str(carpeta))
                                          for x in leer_bandeja_desde(carpeta, 0, limite, 48 * 1024 * 1024)) if c]
                for c in leidos:
                    if c.recibido < limite:
                        continue
                    c = Correo(**{k: getattr(c, k) for k in c.__dataclass_fields__})
                    c.cuenta = self.nombre_cuenta or cuenta.name
                    self._ubic.setdefault(c.id, (carpeta, c.id, c.recibido))
                    out.append(c)
        return sorted(out, key=lambda c: c.recibido, reverse=True)

    def _message_id(self, correo_id: str) -> str:
        u = self._ubic.get(correo_id)
        return (u[1] if u and len(u) > 1 else "") or ""

    def _carpeta(self, correo_id: str) -> str:
        """Nombre de la carpeta de Thunderbird donde esta el correo (el archivo mbox): el complemento
        busca solo ahi."""
        u = self._ubic.get(correo_id)
        try:
            return Path(u[0]).name if u and u[0] else ""
        except TypeError:
            return ""

    def marcar_leido(self, correo_id: str) -> None:
        """Thunderbird no deja tocar sus buzones desde afuera: lo marca el complemento de Enaap
        (ver puente_tb). Si el complemento no esta instalado, queda en la cola sin efecto."""
        from .. import puente_tb
        mid = self._message_id(correo_id)
        p = puente_tb.puente()
        if p is not None and mid:
            p.marcar_leido(mid.decode("utf-8", "ignore") if isinstance(mid, bytes) else str(mid),
                           self._carpeta(correo_id))

    def abrir(self, correo_id: str) -> None:
        """Abre el mensaje en Thunderbird: con el complemento de Enaap, en su pestaña de verdad;
        sin el, como .eml (o con el programa predeterminado para .eml)."""
        from .. import puente_tb
        p = puente_tb.puente()
        mid = self._message_id(correo_id)
        if p is not None and p.conectado and mid:
            p.pedir_abrir(mid.decode("utf-8", "ignore") if isinstance(mid, bytes) else str(mid),
                          self._carpeta(correo_id))
            return
        self._abrir_eml(correo_id)

    def _abrir_eml(self, correo_id: str) -> None:
        ubic = self._ubic.get(correo_id)
        if not ubic or ubic[0] is None:
            raise FileNotFoundError("No encuentro ese correo; pulsa «Revisar ahora» e inténtalo de nuevo")
        bandeja, mid, fecha = ubic
        crudo = buscar_crudo(bandeja, mid, fecha)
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
