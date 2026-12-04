"""Datos de compilacion y paquete de actualizacion (lo usan las compilaciones de GitHub Actions).

  python herramientas/compilacion.py base <carpeta_exe>     -> escribe enaap/_compilacion.py y <carpeta_exe>/compilacion.json
  python herramientas/compilacion.py actualizacion <salida> -> escribe enaap/_compilacion.py,
                                                               <salida>/enaap_actualizacion.zip y <salida>/actualizacion.json

Una actualizacion lleva SOLO el codigo de Enaap (paquete enaap/ sin imagenes): pesa unos cientos de KB.
BASE es la huella de lo que no viaja (requirements.txt + imagenes + API_BASE): si cambia, la actualizacion
no sirve para ese portable y hace falta descargar el portable completo.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
API_BASE = 1                         # subir si cambia algo que una actualizacion no puede traer
EXCLUIR_ASSETS = {"google_client.json"}   # credencial: la pone la compilacion completa, nunca viaja


def _contenido(f: Path) -> bytes:
    """Los archivos de texto se comparan sin importar el salto de linea (Windows guarda CRLF al clonar):
    la base debe dar la misma huella compilando en Windows o en Linux."""
    datos = f.read_bytes()
    if b"\0" in datos[:4096]:
        return datos                                  # binario (imagenes, fuentes)
    return datos.replace(b"\r\n", b"\n")


def huella_base() -> str:
    h = hashlib.sha256(f"api{API_BASE}".encode())
    h.update(_contenido(RAIZ / "requirements.txt"))
    assets = RAIZ / "enaap" / "assets"
    for f in sorted(assets.rglob("*"), key=lambda x: x.relative_to(assets).as_posix()):
        if f.is_file() and f.name not in EXCLUIR_ASSETS:
            h.update(f.relative_to(assets).as_posix().encode())
            h.update(_contenido(f))
    return h.hexdigest()[:16]


def _git(*args) -> str:
    try:
        return subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ""


def datos() -> dict:
    numero = int(_git("log", "-1", "--format=%ct") or time.time())
    return {"numero": numero, "commit": _git("rev-parse", "--short", "HEAD"), "base": huella_base(),
            "fecha": time.strftime("%Y-%m-%d %H:%M", time.gmtime(numero))}


def texto_modulo(d: dict) -> str:
    return ('"""Datos de la compilacion (los escribe la compilacion; en desarrollo quedan en 0)."""\n'
            f"NUMERO = {d['numero']}\nCOMMIT = {d['commit']!r}\nBASE = {d['base']!r}\n")


def escribir_modulo(d: dict) -> None:
    """Solo la compilacion del portable: deja los datos en el codigo que se empaqueta."""
    (RAIZ / "enaap" / "_compilacion.py").write_text(texto_modulo(d), encoding="utf-8")


def armar_actualizacion(salida: Path, notas: str = "", privada: str = "", canal: str = "estable") -> dict:
    """No modifica ningun archivo del proyecto: los datos de compilacion van directo dentro del ZIP."""
    d = datos()
    salida.mkdir(parents=True, exist_ok=True)
    zpath = salida / "enaap_actualizacion.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((RAIZ / "enaap").rglob("*.py")):
            rel = f.relative_to(RAIZ).as_posix()
            if "/__pycache__/" in rel or rel.startswith("enaap/assets/") or rel == "enaap/_compilacion.py":
                continue
            z.write(f, rel)
        z.writestr("enaap/_compilacion.py", texto_modulo(d))
    manifiesto = dict(d, archivo=zpath.name, sha256=hashlib.sha256(zpath.read_bytes()).hexdigest(),
                      tamano=zpath.stat().st_size, canal=canal,
                      notas=[x.strip() for x in (notas or _git("log", "-1", "--format=%s")).split("\n") if x.strip()][:8])
    if privada:                                        # firma (sin ella, Enaap no acepta la actualizacion)
        sys.path.insert(0, str(RAIZ))
        import firma_enaap
        manifiesto = firma_enaap.firmar(manifiesto, privada)
    (salida / "actualizacion.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifiesto


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "base":
        d = datos()
        escribir_modulo(d)
        destino = Path(argv[1])
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "compilacion.json").write_text(json.dumps(d, indent=2), encoding="utf-8")
        print(json.dumps(d))
        return 0
    if len(argv) >= 2 and argv[0] == "actualizacion":
        privada = os.environ.get("ENAAP_FIRMA", "").strip()
        if not privada:
            print("FALTA el secreto ENAAP_FIRMA: no se publica una actualización sin firma "
                  "(Enaap la rechazaría). Ver herramientas/compilacion.py.", file=sys.stderr)
            return 3
        m = armar_actualizacion(Path(argv[1]), os.environ.get("NOTAS", ""), privada, os.environ.get("CANAL", "estable"))
        print(json.dumps({k: v for k, v in m.items() if k != "notas"}))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
