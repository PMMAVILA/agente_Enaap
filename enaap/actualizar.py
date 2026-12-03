"""
Actualizaciones de Enaap sin descargar el portable completo.

Una actualizacion es solo el codigo de Enaap (un ZIP de unos cientos de KB) con su ficha (actualizacion.json):
numero (crece con cada cambio), base (huella de librerias e imagenes del portable), sha256 del ZIP, notas y
FIRMA. La ficha la firma la compilacion de GitHub con una clave que solo existe alli (ver firma_enaap.py):
Enaap rechaza toda actualizacion sin una firma valida, venga de donde venga.

  * Canales: «estable» (el equipo) y «pruebas» (quien prueba primero). Quien esta en pruebas tambien recibe
    lo estable si es mas nuevo.
  * De donde sale: la carpeta de red del equipo (sin credenciales) o GitHub (repositorio privado: un permiso de
    SOLO LECTURA, guardado cifrado con Windows). Quien tiene el permiso deja ambos canales en la carpeta de red.
  * Se aplica al reiniciar (run.py la carga antes que el codigo del portable, y vuelve a verificar la firma).
  * Si la base del portable no coincide, NO se instala: avisa que hace falta el portable completo.
  * Si no logra arrancar dos veces seguidas, run.py vuelve solo al codigo del portable.
  * Nunca toca los datos de la persona.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

REPO = "BDMDY/agente_Enaap"
CANALES = {"estable": "Estable (recomendado)", "pruebas": "Pruebas (recibes los cambios antes)"}
ETIQUETAS = {"estable": "actualizacion-estable", "pruebas": "actualizacion-pruebas"}
CARPETA_RED = "_enaap_actualizaciones"
FICHA = "actualizacion.json"
API = "https://api.github.com"


def _firmada(ficha: dict) -> bool:
    try:
        import firma_enaap
    except ImportError:
        return False
    return firma_enaap.verificar(ficha)


# --------------------------------------------------------------------------- version actual
def carpeta() -> Path:
    from .config import dir_datos
    c = dir_datos() / "actualizacion"
    c.mkdir(parents=True, exist_ok=True)
    return c


def _leer_json(p: Path, defecto):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


def estado() -> dict:
    return _leer_json(carpeta() / "estado.json", {})


def _guardar_estado(e: dict) -> None:
    from .archivos import escribir_texto
    escribir_texto(carpeta() / "estado.json", json.dumps(e, ensure_ascii=False, indent=2))


def ficha_de(registro: dict | None) -> dict:
    """La ficha firmada de un registro instalado (los registros guardan la ficha intacta en «ficha»)."""
    if not registro:
        return {}
    return registro.get("ficha") or registro


def base_portable() -> dict:
    """Compilacion del portable (junto al .exe). En desarrollo, la del codigo."""
    if getattr(sys, "frozen", False):
        d = _leer_json(Path(sys.executable).resolve().parent / "compilacion.json", {})
        if d:
            return d
    from . import _compilacion as C
    return {"numero": C.NUMERO, "commit": C.COMMIT, "base": C.BASE}


def version_actual() -> dict:
    """La que corre ahora: la actualizacion activa (si run.py la cargo) o el portable."""
    base = base_portable()
    num = os.environ.get("ENAAP_ACTUALIZACION")
    f = ficha_de(estado().get("activo"))
    if num and f and str(f.get("numero")) == num:
        return dict(f, origen="actualizacion")
    return dict(base, origen="portable")


def marcar_arranque_ok() -> None:
    """Enaap arranco bien con la actualizacion: se resetea el contador de fallos de run.py."""
    if not os.environ.get("ENAAP_ACTUALIZACION"):
        return
    e = estado()
    if e.get("arranques_sin_ok"):
        e["arranques_sin_ok"] = 0
        _guardar_estado(e)


def volver_al_portable() -> None:
    e = estado()
    if e.get("activo"):
        e["anterior"] = e["activo"]
    e["activo"] = None
    e["arranques_sin_ok"] = 0
    _guardar_estado(e)


def fecha(numero: int) -> str:
    try:
        return time.strftime("%d/%m/%Y %H:%M", time.localtime(int(numero)))
    except (ValueError, OSError, OverflowError):
        return "—"


# --------------------------------------------------------------------------- permiso de GitHub (cifrado)
def _dpapi(datos: bytes, cifrar: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    entrada = BLOB(len(datos), ctypes.cast(ctypes.create_string_buffer(datos, len(datos)), ctypes.POINTER(ctypes.c_char)))
    salida = BLOB()
    f = ctypes.windll.crypt32.CryptProtectData if cifrar else ctypes.windll.crypt32.CryptUnprotectData
    if not f(ctypes.byref(entrada), None, None, None, None, 0, ctypes.byref(salida)):
        raise OSError("No pude proteger el permiso con Windows")
    try:
        return ctypes.string_at(salida.pbData, salida.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(salida.pbData)


def guardar_permiso(cfg, token: str) -> None:
    token = (token or "").strip()
    if not token:
        cfg.token_actualizaciones = ""
        return
    crudo = token.encode()
    if sys.platform == "win32":
        cfg.token_actualizaciones = "dpapi:" + base64.b64encode(_dpapi(crudo, True)).decode()
    else:                                                     # fuera de Windows (desarrollo)
        cfg.token_actualizaciones = "b64:" + base64.b64encode(crudo).decode()


def leer_permiso(cfg) -> str:
    v = getattr(cfg, "token_actualizaciones", "") or ""
    try:
        if v.startswith("dpapi:"):
            return _dpapi(base64.b64decode(v[6:]), False).decode()
        if v.startswith("b64:"):
            return base64.b64decode(v[4:]).decode()
    except Exception:
        return ""
    return ""


# --------------------------------------------------------------------------- buscar
@dataclass
class Novedad:
    ficha: dict
    origen: str                       # "red" | "github"
    canal: str = "estable"
    ruta_red: Path | None = None
    asset_zip: str = ""               # url de API del ZIP (GitHub)
    notas: list = field(default_factory=list)

    @property
    def numero(self) -> int:
        return int(self.ficha.get("numero") or 0)


class SinPermiso(Exception):
    pass


def _http(url: str, token: str = "", acepta: str = "application/vnd.github+json", seguir: bool = True,
          timeout: int = 30) -> bytes:
    """GET con el permiso. Las descargas de GitHub redirigen a otro servidor: ahi NO se manda el permiso."""
    class _SinRedirigir(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    op = urllib.request.build_opener(_SinRedirigir())
    req = urllib.request.Request(url, headers={"Accept": acepta, "User-Agent": "AgenteEnaap",
                                               "X-GitHub-Api-Version": "2022-11-28"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with op.open(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and seguir:
            destino = e.headers.get("Location")
            req2 = urllib.request.Request(destino, headers={"User-Agent": "AgenteEnaap"})
            with urllib.request.urlopen(req2, timeout=timeout) as r:
                return r.read()
        if e.code in (401, 403, 404):
            raise SinPermiso(f"GitHub respondió {e.code}: revisa el permiso de actualizaciones") from e
        raise


def _carpeta_red(cfg, canal: str) -> Path | None:
    if not getattr(cfg, "carpeta_red", ""):
        return None
    return Path(cfg.carpeta_red) / CARPETA_RED / canal


def _canales(cfg) -> list[str]:
    """Quien esta en pruebas tambien mira estable (si estable es mas nuevo, lo recibe)."""
    return ["estable", "pruebas"] if getattr(cfg, "canal_actualizaciones", "estable") == "pruebas" else ["estable"]


def _desde_github(token: str, canal: str, api: str) -> Novedad | None:
    rel = json.loads(_http(f"{api}/repos/{REPO}/releases/tags/{ETIQUETAS[canal]}", token))
    assets = {a["name"]: a for a in rel.get("assets", [])}
    if FICHA not in assets:
        return None
    f = json.loads(_http(assets[FICHA]["url"], token, "application/octet-stream"))
    z = assets.get(f.get("archivo", ""))
    return Novedad(f, "github", canal, asset_zip=z["url"], notas=f.get("notas", [])) if z else None


def buscar(cfg, api: str = API) -> tuple[Novedad | None, str]:
    """(novedad mas nueva que la actual o None, mensaje). No descarga el ZIP. Solo considera fichas FIRMADAS."""
    actual = max(int(version_actual().get("numero") or 0), int(ficha_de(estado().get("activo")).get("numero") or 0))
    candidatas: list[Novedad] = []
    mensajes = []
    sin_firma = 0
    token = leer_permiso(cfg)
    for canal in _canales(cfg):
        red = _carpeta_red(cfg, canal)
        if red is not None:
            f = _leer_json(red / FICHA, None)
            if f:
                candidatas.append(Novedad(f, "red", canal, ruta_red=red, notas=f.get("notas", [])))
        if token:
            try:
                n = _desde_github(token, canal, api)
                if n:
                    candidatas.append(n)
            except SinPermiso as e:
                mensajes.append(str(e))
            except Exception as e:
                mensajes.append(f"No pude consultar GitHub: {e}")
    if not token and not getattr(cfg, "carpeta_red", ""):
        mensajes.append("Sin carpeta de red ni permiso de GitHub: no hay de dónde buscar actualizaciones.")
    validas = []
    for c in candidatas:
        if _firmada(c.ficha):
            validas.append(c)
        else:
            sin_firma += 1
    if sin_firma:
        mensajes.append(f"Se ignoraron {sin_firma} actualización(es) sin firma válida de Enaap.")
    nuevas = [c for c in validas if c.numero > actual]
    if not nuevas:
        return None, "; ".join(mensajes) or "Enaap está al día."
    mejor = max(nuevas, key=lambda c: (c.numero, c.origen == "red"))   # a igual numero, la de la red (sin internet)
    if mejor.ficha.get("base") != base_portable().get("base") and base_portable().get("base"):
        return mejor, "requiere_portable"
    return mejor, "nueva"


# --------------------------------------------------------------------------- descargar e instalar
def _bajar(cfg, n: Novedad) -> bytes:
    archivo = n.ficha.get("archivo") or "enaap_actualizacion.zip"
    if n.origen == "red":
        return (n.ruta_red / archivo).read_bytes()
    return _http(n.asset_zip, leer_permiso(cfg), "application/octet-stream", timeout=120)


def descargar(cfg, n: Novedad) -> Path:
    """Baja el ZIP, comprueba firma y huella, y lo deja ACTIVO para el proximo arranque."""
    if not _firmada(n.ficha):
        raise ValueError("La actualización no tiene una firma válida de Enaap: no se instala")
    if n.ficha.get("base") != base_portable().get("base") and base_portable().get("base"):
        raise ValueError("Esta actualización necesita el portable completo")
    datos = _bajar(cfg, n)
    if hashlib.sha256(datos).hexdigest() != n.ficha.get("sha256"):
        raise ValueError("La actualización llegó incompleta (la huella no coincide); se volverá a intentar")
    destino = carpeta() / f"enaap_{n.numero}.zip"
    from .archivos import escribir_bytes
    escribir_bytes(destino, datos)
    e = estado()
    if e.get("activo"):
        e["anterior"] = e["activo"]
    e["activo"] = {"ficha": n.ficha, "archivo": destino.name, "origen": n.origen, "canal": n.canal,
                   "instalada": time.strftime("%Y-%m-%d %H:%M")}
    e["arranques_sin_ok"] = 0
    e.pop("descartado", None)
    _guardar_estado(e)
    _limpiar(e)
    if n.origen == "github" and getattr(cfg, "compartir_actualizaciones", True):
        compartir(cfg, datos, n.ficha, n.canal)
    return destino


def compartir(cfg, datos: bytes, ficha: dict, canal: str = "estable") -> bool:
    """Deja una actualizacion FIRMADA en la carpeta de red (por canal) para el equipo."""
    red = _carpeta_red(cfg, canal)
    if red is None or not _firmada(ficha) or hashlib.sha256(datos).hexdigest() != ficha.get("sha256"):
        return False
    try:
        red.mkdir(parents=True, exist_ok=True)
        previa = _leer_json(red / FICHA, {})
        if int(previa.get("numero") or 0) >= int(ficha.get("numero") or 0) and _firmada(previa):
            return False                                     # ya hay una igual o mas nueva (y valida)
        from .archivos import escribir_bytes, escribir_texto
        escribir_bytes(red / (ficha.get("archivo") or "enaap_actualizacion.zip"), datos)
        escribir_texto(red / FICHA, json.dumps(ficha, ensure_ascii=False, indent=2))   # la ficha al final
        return True
    except OSError:
        return False


def compartir_canales(cfg, api: str = API) -> list[str]:
    """Quien tiene el permiso de GitHub deja AMBOS canales al dia en la carpeta de red (el equipo esta en
    estable aunque esta persona este en pruebas). Devuelve los canales que actualizo."""
    token = leer_permiso(cfg)
    if not token or not getattr(cfg, "carpeta_red", "") or not getattr(cfg, "compartir_actualizaciones", True):
        return []
    hechos = []
    for canal in ETIQUETAS:
        try:
            n = _desde_github(token, canal, api)
            if not n or not _firmada(n.ficha):
                continue
            previa = _leer_json(_carpeta_red(cfg, canal) / FICHA, {})
            if int(previa.get("numero") or 0) >= n.numero and _firmada(previa):
                continue
            datos = _bajar(cfg, n)
            if compartir(cfg, datos, n.ficha, canal):
                hechos.append(canal)
        except Exception:
            continue
    return hechos


def _limpiar(e: dict) -> None:
    """Deja solo el ZIP activo y el anterior (para volver atras)."""
    quedan = {(e.get("activo") or {}).get("archivo"), (e.get("anterior") or {}).get("archivo")}
    for f in carpeta().glob("enaap_*.zip"):
        if f.name not in quedan:
            try:
                f.unlink()
            except OSError:
                pass


def descripcion() -> str:
    v = version_actual()
    if not int(v.get("numero") or 0):
        return "Versión de desarrollo (sin datos de compilación)"
    txt = f"Versión del {fecha(v.get('numero', 0))}"
    if v.get("commit"):
        txt += f" ({v['commit']})"
    txt += " · actualización instalada" if v.get("origen") == "actualizacion" else " · la del portable"
    d = estado().get("descartado")
    if d:
        txt += f"\nSe dejó de usar la actualización del {fecha(ficha_de(d).get('numero', 0))}: {d.get('motivo', '')}."
    return txt
