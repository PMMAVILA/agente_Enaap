"""
Copia de seguridad de los datos locales (tareas, ajustes, historial, bitacoras, plantillas…).

Una vez al dia se crea respaldos/enaap_AAAA-MM-DD.zip con los .json de la carpeta de datos y se
conservan las ultimas N copias. Restaurar guarda antes una copia «antes_de_restaurar».
"""

from __future__ import annotations

import json
import zipfile
from datetime import datetime
from pathlib import Path

CARPETA = "respaldos"
EXT = (".json", ".txt", ".ini")
EXCLUIR_DIRS = {CARPETA, "cache", "__pycache__", "logs", "disfraces"}
MAX_BYTES = 50 * 1024 * 1024          # no respaldar archivos gigantes (caches de correo)


def carpeta(base: Path) -> Path:
    p = Path(base) / CARPETA
    p.mkdir(parents=True, exist_ok=True)
    return p


def _archivos(base: Path):
    base = Path(base)
    for p in base.rglob("*"):
        rel = p.relative_to(base)
        if not p.is_file() or rel.parts[0] in EXCLUIR_DIRS or p.suffix.lower() not in EXT:
            continue
        if p.name.endswith(".lock"):
            continue
        try:
            if p.stat().st_size > MAX_BYTES:
                continue
        except OSError:
            continue
        yield p, rel


def crear(base: Path, nombre: str | None = None, copias: int = 14) -> Path:
    destino = carpeta(base) / f"{nombre or 'enaap_' + datetime.now().strftime('%Y-%m-%d')}.zip"
    tmp = destino.with_suffix(".tmp")
    n = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for p, rel in _archivos(base):
            try:
                z.write(p, rel.as_posix())
                n += 1
            except OSError:
                pass
        z.writestr("_respaldo.json", json.dumps({"creado": datetime.now().isoformat(timespec="seconds"),
                                                 "archivos": n}))
    tmp.replace(destino)
    limpiar(base, copias)
    return destino


def listar(base: Path) -> list[dict]:
    out = []
    for p in sorted(carpeta(base).glob("*.zip"), key=lambda x: x.stat().st_mtime, reverse=True):
        info = {"ruta": p, "nombre": p.stem, "fecha": datetime.fromtimestamp(p.stat().st_mtime),
                "kb": max(1, p.stat().st_size // 1024), "archivos": None}
        try:
            with zipfile.ZipFile(p) as z:
                meta = json.loads(z.read("_respaldo.json"))
                info["archivos"] = meta.get("archivos")
                info["fecha"] = datetime.fromisoformat(meta["creado"])
        except (KeyError, ValueError, OSError, zipfile.BadZipFile):
            pass
        out.append(info)
    return out


def limpiar(base: Path, copias: int = 14) -> None:
    diarias = sorted([x for x in listar(base) if x["nombre"].startswith("enaap_")],
                     key=lambda x: x["nombre"], reverse=True)          # la fecha va en el nombre
    for x in diarias[max(1, copias):]:
        try:
            x["ruta"].unlink()
        except OSError:
            pass


def restaurar(base: Path, zip_path: Path) -> int:
    """Reemplaza los datos por los del respaldo. Antes guarda el estado actual. Devuelve archivos restaurados."""
    base = Path(base)
    with zipfile.ZipFile(zip_path) as z:               # validar antes de tocar nada
        nombres = [n for n in z.namelist() if n != "_respaldo.json"]
        for n in nombres:
            if n.startswith("/") or ".." in Path(n).parts:
                raise ValueError(f"Ruta no permitida en el respaldo: {n}")
        crear(base, "antes_de_restaurar_" + datetime.now().strftime("%Y-%m-%d_%H%M"), copias=10_000)
        for n in nombres:
            destino = base / n
            destino.parent.mkdir(parents=True, exist_ok=True)
            tmp = destino.with_name(destino.name + ".restaurando")
            tmp.write_bytes(z.read(n))
            tmp.replace(destino)
    return len(nombres)


def hace_falta(ultimo: str, hoy: str | None = None) -> bool:
    return (ultimo or "") != (hoy or datetime.now().strftime("%Y-%m-%d"))


MARCA = "_restaurar_al_iniciar.txt"


def programar_restauracion(base: Path, zip_path: Path) -> None:
    """La restauracion se hace al volver a abrir Enaap, antes de cargar nada (asi nada la pisa al cerrar)."""
    (carpeta(base) / MARCA).write_text(str(zip_path), encoding="utf-8")


def restaurar_pendiente(base: Path) -> int | None:
    m = carpeta(base) / MARCA
    if not m.exists():
        return None
    try:
        ruta = Path(m.read_text(encoding="utf-8").strip())
        m.unlink()
        return restaurar(base, ruta) if ruta.exists() else None
    except (OSError, ValueError, zipfile.BadZipFile):
        return None
