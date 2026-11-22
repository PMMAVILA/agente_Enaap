"""
Modulos de disfraces sin recompilar: una carpeta con `modulo.json` e imagenes PNG.

Donde se buscan:
  * <datos>/disfraces/<modulo>/        (los de este usuario)
  * <carpeta de red>/disfraces/<modulo>/  (los compartidos con el equipo)

Formato de modulo.json:

{
  "nombre": "Graduación",
  "autor": "Área de Comunicaciones",
  "disfraces": [
    {
      "clave": "toga",                      # unica dentro del modulo
      "nombre": "Toga y birrete",
      "grupo": "Graduación",
      "delante": "toga_delante.png",        # se dibuja encima de Enaap (opcional)
      "detras": "toga_detras.png",          # se dibuja detras (opcional)
      "color_cuerpo": "#F0B9C8",            # tono del cuerpo (opcional)
      "mezcla_color": 0.6,                  # 0 = color normal, 1 = color_cuerpo puro
      "sin_diadema": false,                 # oculta los audifonos
      "ojos": "",                           # "" o "dinero"
      "pose": "",                           # "" de pie o "acostado"
      "particulas": {"imagen": "estrella.png", "cantidad": 6, "tamano": 0.25},
      "fechas": [["12-15", "12-20"]]        # MM-DD: el modo automatico lo usa esos dias
    }
  ]
}

Las imagenes se dibujan sobre la PLANTILLA (plantilla_disfraz.png, 512x512): Enaap aparece en
la misma posicion y el disfraz lo sigue cuando salta, se aplasta o se mueve.
Solo se leen JSON y PNG: un modulo no puede ejecutar codigo.
"""

from __future__ import annotations

import json
import logging
import math
import shutil
import zipfile
from functools import lru_cache
from pathlib import Path

from PIL import Image

from .ui import temas

log = logging.getLogger(__name__)

PLANTILLA = 512                      # lado de la plantilla en px
CX0, CY0, R0 = 0.5, 0.62, 0.255      # cuerpo de Enaap en la plantilla (fracciones del lado)
MAX_LADO = 2048
MAX_DISFRACES = 40


def carpeta_local() -> Path:
    from .config import dir_datos
    p = dir_datos() / "disfraces"
    p.mkdir(parents=True, exist_ok=True)
    return p


def carpeta_incluida() -> Path:
    """Modulos que vienen con la app (p. ej. «Mis creaciones»)."""
    from .app import ruta_asset
    return Path(ruta_asset("disfraces"))


def carpetas(cfg) -> list[tuple[str, Path]]:
    out = [("incluido", carpeta_incluida()), ("local", carpeta_local())]
    if getattr(cfg, "carpeta_red", ""):
        out.append(("red", Path(cfg.carpeta_red) / "disfraces"))
    return out


# --------------------------------------------------------------------------- imagenes
@lru_cache(maxsize=64)
def _abrir(ruta: str) -> Image.Image | None:
    try:
        im = Image.open(ruta)
        if max(im.size) > MAX_LADO:
            im.thumbnail((MAX_LADO, MAX_LADO))
        return im.convert("RGBA")
    except Exception as e:
        log.warning("No pude abrir %s: %s", ruta, e)
        return None


@lru_cache(maxsize=96)
def _escalada(ruta: str, ancho: int, alto: int) -> Image.Image | None:
    im = _abrir(ruta)
    return im.resize((max(1, ancho), max(1, alto)), Image.BILINEAR) if im else None


def _dibujar_capa(ruta: str):
    def dibujar(g: temas.G):
        # tamaño de la plantilla en este fotograma; se estira con el cuerpo (salto, aplastado)
        lado = g.R / R0
        sx, sy = g.rx / (g.R * 1.02), g.ry / (g.R * 0.94)
        ancho, alto = int(lado * sx / 4) * 4, int(lado * sy / 4) * 4      # cuantizado: cache util
        im = _escalada(ruta, ancho, alto)
        if im is not None:
            temas._pegar(g.img, im, int(g.cx - ancho * CX0), int(g.cy - alto * CY0))
    return dibujar


def _particulas(ruta: str, cantidad: int, tamano: float):
    def dibujar(g: temas.G):
        lado = max(6, int(g.R * 2 * tamano) // 4 * 4)          # tamano: fraccion del ancho de Enaap
        im = _escalada(ruta, lado, lado)
        if im is None:
            return
        for i in range(cantidad):
            x, y, _ = temas._caida(g, i, 0.009, 0.31)
            temas._pegar(g.img, im, int(x - lado / 2), int(y - lado / 2 + math.sin(g.t * 0.1 + i) * 2))
    return dibujar


def _juntar(*fns):
    fns = [f for f in fns if f]
    if not fns:
        return None

    def todo(g):
        for f in fns:
            f(g)
    return todo


def _color(hex_: str, mezcla: float):
    h = hex_.lstrip("#")
    if len(h) != 6:
        return None
    destino = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    mezcla = max(0.0, min(1.0, float(mezcla)))
    return lambda col: temas._mezclar(col, destino, mezcla)


# --------------------------------------------------------------------------- lectura
def _leer_modulo(origen: str, carpeta: Path) -> tuple[dict, list[temas.Tema]]:
    mid = f"{origen}:{carpeta.name}"
    info = {"id": mid, "nombre": carpeta.name, "autor": "", "ruta": str(carpeta), "origen": origen,
            "disfraces": [], "error": ""}
    try:
        datos = json.loads((carpeta / "modulo.json").read_text(encoding="utf-8"))
    except Exception as e:
        info["error"] = f"modulo.json no válido: {e}"
        return info, []
    info["nombre"] = str(datos.get("nombre") or carpeta.name)[:60]
    info["autor"] = str(datos.get("autor") or "")[:60]
    lista = []
    for d in (datos.get("disfraces") or [])[:MAX_DISFRACES]:
        try:
            clave = f"{mid}/{d['clave']}"

            def archivo(nombre):
                if not nombre:
                    return None
                p = (carpeta / str(nombre)).resolve()
                if carpeta.resolve() not in p.parents or p.suffix.lower() != ".png" or not p.is_file():
                    raise ValueError(f"imagen no válida: {nombre}")
                return str(p)

            delante, detras = archivo(d.get("delante")), archivo(d.get("detras"))
            part = d.get("particulas") or {}
            f_part = None
            if part.get("imagen"):
                f_part = _particulas(archivo(part["imagen"]), max(1, min(20, int(part.get("cantidad", 6)))),
                                     max(0.05, min(1.0, float(part.get("tamano", 0.25)))))
            fechas = tuple((str(a), str(b)) for a, b in (d.get("fechas") or []) if a and b)
            t = temas.Tema(clave, str(d.get("nombre") or d["clave"])[:50], str(d.get("grupo") or info["nombre"])[:40],
                           delante=_dibujar_capa(delante) if delante else None,
                           detras=_juntar(f_part, _dibujar_capa(detras) if detras else None),
                           color=_color(str(d.get("color_cuerpo", "")), d.get("mezcla_color", 0.6))
                           if d.get("color_cuerpo") else None,
                           ojos="dinero" if d.get("ojos") == "dinero" else "",
                           sin_diadema=bool(d.get("sin_diadema")),
                           pose="acostado" if d.get("pose") == "acostado" else "",
                           modulo=mid, fechas=fechas)
            lista.append(t)
            info["disfraces"].append(t.nombre)
        except Exception as e:
            info["error"] = f"disfraz «{d.get('clave', '?')}»: {e}"
    return info, lista


def escanear(cfg) -> tuple[dict, dict]:
    """Lee todas las carpetas (puede tardar si la red es lenta: llamar en segundo plano)."""
    modulos, extra = {}, {}
    for origen, base in carpetas(cfg):
        try:
            if origen == "red":
                from .netshare import alcanzable
                if not alcanzable(str(base.parent), timeout=1.5) or not base.is_dir():
                    continue
            hijos = sorted(p for p in base.iterdir() if p.is_dir() and (p / "modulo.json").is_file())
        except OSError:
            continue
        for carpeta in hijos[:50]:
            info, lista = _leer_modulo(origen, carpeta)
            modulos[info["id"]] = info
            extra.update({t.clave: t for t in lista})
    return modulos, extra


def aplicar(modulos: dict, extra: dict) -> None:
    temas.MODULOS_EXTRA.clear()
    temas.MODULOS_EXTRA.update(modulos)
    temas.EXTRA.clear()
    temas.EXTRA.update(extra)
    _abrir.cache_clear()
    _escalada.cache_clear()


def recargar(cfg) -> None:
    aplicar(*escanear(cfg))


# --------------------------------------------------------------------------- instalar y crear
def instalar_zip(ruta_zip: str, destino: Path | None = None) -> Path:
    """Instala un modulo .zip (con modulo.json en la raiz o en una subcarpeta)."""
    destino = destino or carpeta_local()
    with zipfile.ZipFile(ruta_zip) as z:
        nombres = [n for n in z.namelist() if not n.endswith("/")]
        manifiesto = next((n for n in nombres if n.endswith("modulo.json") and n.count("/") <= 1), None)
        if not manifiesto:
            raise ValueError("El .zip no tiene modulo.json")
        prefijo = manifiesto[: -len("modulo.json")]
        carpeta = destino / (prefijo.strip("/") or Path(ruta_zip).stem)
        carpeta.mkdir(parents=True, exist_ok=True)
        for n in nombres:
            if not n.startswith(prefijo):
                continue
            rel = Path(n[len(prefijo):])
            if ".." in rel.parts or rel.is_absolute() or rel.suffix.lower() not in (".png", ".json", ".txt", ".md"):
                continue
            salida = carpeta / rel
            salida.parent.mkdir(parents=True, exist_ok=True)
            with z.open(n) as fuente, open(salida, "wb") as f:
                shutil.copyfileobj(fuente, f)
    return carpeta


def crear_plantilla(ruta: Path) -> Path:
    """PNG de 512x512 con Enaap en la posicion de los disfraces y guias, para dibujar encima."""
    from PIL import ImageDraw
    from .ui.mascota import EnaapRender
    r = EnaapRender(PLANTILLA, ss=1)
    r.posicion_disfraz = True
    r.sin_sombra = True
    r.blink, r.next_blink = 0, 10 ** 9
    im = Image.new("RGBA", (PLANTILLA, PLANTILLA), (255, 255, 255, 0))
    cuerpo = r.frame()
    im.alpha_composite(cuerpo)
    d = ImageDraw.Draw(im)
    cx, cy = PLANTILLA * CX0, PLANTILLA * CY0
    rr = PLANTILLA * R0
    d.line([(cx, 0), (cx, PLANTILLA)], fill=(24, 138, 92, 120))
    d.line([(0, cy), (PLANTILLA, cy)], fill=(24, 138, 92, 120))
    d.ellipse([cx - rr * 1.02, cy - rr * 0.94, cx + rr * 1.02, cy + rr * 0.94], outline=(24, 138, 92, 160), width=2)
    d.text((8, 8), "Plantilla de disfraz Enaap · 512x512 · dibuja en una capa aparte y borra esta", fill=(24, 90, 60))
    ruta.parent.mkdir(parents=True, exist_ok=True)
    im.save(ruta)
    return ruta


def crear_ejemplo(destino: Path | None = None) -> Path:
    """Modulo de ejemplo funcional: lentes de sol + gorro de lana, con su plantilla."""
    from PIL import ImageDraw
    carpeta = (destino or carpeta_local()) / "ejemplo_lentes"
    carpeta.mkdir(parents=True, exist_ok=True)
    L = PLANTILLA
    cx, cy, R = L * CX0, L * CY0, L * R0
    delante = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    d = ImageDraw.Draw(delante)
    ey = cy + R * 0.94 * 0.04
    for s in (-1, 1):                         # lentes de sol
        x = cx + s * R * 1.02 * 0.4
        d.rounded_rectangle([x - R * 0.27, ey - R * 0.2, x + R * 0.27, ey + R * 0.2], radius=R * 0.12,
                            fill=(30, 30, 40, 245))
        d.line([(x - R * 0.15, ey - R * 0.1), (x - R * 0.03, ey - R * 0.15)], fill=(255, 255, 255, 180), width=4)
    d.line([(cx - R * 0.16, ey - R * 0.05), (cx + R * 0.16, ey - R * 0.05)], fill=(30, 30, 40, 245), width=8)
    top = cy - R * 0.94                       # gorro de lana
    d.chord([cx - R * 0.98, top - R * 0.25, cx + R * 0.98, top + R * 0.95], 180, 360, fill=(46, 120, 200, 255))
    d.rounded_rectangle([cx - R * 1.0, top + R * 0.25, cx + R * 1.0, top + R * 0.48], radius=12,
                        fill=(30, 90, 160, 255))
    d.ellipse([cx - R * 0.16, top - R * 0.42, cx + R * 0.16, top - R * 0.1], fill=(240, 240, 250, 255))
    delante.save(carpeta / "lentes_delante.png")
    estrella = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    de = ImageDraw.Draw(estrella)
    de.polygon([(32 + math.cos(-math.pi / 2 + k * math.pi / 5) * (30 if k % 2 == 0 else 13),
                 32 + math.sin(-math.pi / 2 + k * math.pi / 5) * (30 if k % 2 == 0 else 13)) for k in range(10)],
               fill=(250, 210, 70, 255))
    estrella.save(carpeta / "estrella.png")
    (carpeta / "modulo.json").write_text(json.dumps({
        "nombre": "Ejemplo: lentes de sol",
        "autor": "Agente Enaap",
        "disfraces": [{
            "clave": "lentes", "nombre": "Lentes de sol y gorro", "grupo": "Ejemplo",
            "delante": "lentes_delante.png", "sin_diadema": False,
            "particulas": {"imagen": "estrella.png", "cantidad": 5, "tamano": 0.22},
            "fechas": []
        }]
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    crear_plantilla(carpeta / "plantilla_disfraz.png")
    (carpeta / "LEEME.txt").write_text(
        "Cómo crear un disfraz para Enaap\n"
        "1. Abre plantilla_disfraz.png en tu editor (Paint.NET, Photoshop, GIMP, Canva...).\n"
        "2. Dibuja el disfraz en una capa nueva, encima de Enaap. Oculta la plantilla y exporta como PNG\n"
        "   transparente de 512x512 (p. ej. mi_delante.png). Lo que va detrás, en otro PNG.\n"
        "3. Copia esta carpeta con otro nombre y edita modulo.json (nombre, imágenes, fechas MM-DD).\n"
        "4. En Enaap: Configuración → Disfraces → «Volver a leer módulos».\n"
        "Para compartirlo con el equipo, pon la carpeta en <carpeta de red>\\disfraces\\.\n"
        "Usa solo dibujos propios o que tengas permiso de usar.\n", encoding="utf-8")
    return carpeta
