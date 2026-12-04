"""
Disfraces (temas) del avatar Enaap. Cada disfraz se dibuja encima del mismo Enaap, asi que
mantiene sus animaciones (ojos, saltos, animo). Partes:

  * color(col)  -> tono del cuerpo (zombi verdoso)
  * detras(g)   -> lo que va detras del cuerpo (aura, capucha, cabello de fondo)
  * delante(g)  -> sombreros, accesorios, particulas
  * ojos        -> "dinero" cambia los ojos por signos $

El modo automatico elige segun la fecha: Halloween, Navidad, Año Nuevo, Fiestas Patrias,
Carnavales, tu cumpleaños, dias de pago y pijamada de noche.
Los disfraces "de anime" son diseños propios inspirados en el genero (sin logos ni
personajes oficiales).
"""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from typing import Callable

from PIL import Image, ImageDraw, ImageFilter, ImageFont


@dataclass
class G:
    """Geometria del fotograma (en pixeles del lienzo sobremuestreado)."""
    img: Image.Image
    cx: float
    cy: float
    rx: float
    ry: float
    R: float
    t: int
    WK: int

    @property
    def d(self) -> ImageDraw.ImageDraw:
        return ImageDraw.Draw(self.img)

    @property
    def tope(self) -> float:            # parte de arriba de la cabeza
        return self.cy - self.ry

    def w(self, f: float) -> int:
        return max(1, int(self.R * f))


def _capa(g: G):
    c = Image.new("RGBA", (g.WK, g.WK), (0, 0, 0, 0))
    return c, ImageDraw.Draw(c)


def _poner(g: G, capa: Image.Image, blur: float = 0):
    g.img.alpha_composite(capa.filter(ImageFilter.GaussianBlur(blur)) if blur else capa)


def _pegar(img: Image.Image, im: Image.Image, x: int, y: int) -> None:
    """alpha_composite que admite posiciones parcialmente fuera del lienzo."""
    x0, y0 = max(0, -x), max(0, -y)
    x1, y1 = min(im.width, img.width - x), min(im.height, img.height - y)
    if x1 > x0 and y1 > y0:
        img.alpha_composite(im, (x + x0, y + y0), (x0, y0, x1, y1))


def _circ(d, x, y, r, **kw):
    d.ellipse([x - r, y - r, x + r, y + r], **kw)


def _bez(p0, p1, p2, n=14):
    return [((1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * p1[0] + u * u * p2[0],
             (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * p1[1] + u * u * p2[1]) for u in [i / n for i in range(n + 1)]]


@lru_cache(maxsize=8)
def _fuente(tam: int):
    try:
        from ..app import ruta_asset
        return ImageFont.truetype(ruta_asset("Archivo-ExtraBold.ttf"), tam)
    except Exception:
        return ImageFont.load_default()


def _mezclar(a, b, f):
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


def _caida(g: G, i: int, vel: float = 0.012, n_desfase: float = 0.37):
    """Posicion (x, y, fase) de la particula i que cae en bucle."""
    x = ((i * 0.618 + 0.07) % 1.0) * g.WK
    fase = (g.t * vel + i * n_desfase) % 1.0
    y = -0.08 * g.WK + fase * g.WK * 1.05
    return x + math.sin(g.t * 0.08 + i) * g.R * 0.08, y, fase


def _confeti(g: G, colores, n=10, vel=0.01):
    c, d = _capa(g)
    for i in range(n):
        x, y, fase = _caida(g, i, vel)
        ang = g.t * 0.2 + i
        a, b = g.R * 0.05, g.R * 0.025 * abs(math.cos(ang))
        col = colores[i % len(colores)]
        alfa = int(255 * min(1, (1 - fase) * 3))
        d.polygon([(x - a, y - b), (x + a, y - b), (x + a, y + b + 1), (x - a, y + b + 1)], fill=col + (alfa,))
    _poner(g, c)


# =============================================================================== Halloween
def zombi_color(col):
    return _mezclar(col, (150, 186, 132), 0.72)


def zombi(g: G):
    d = g.d
    cx, cy, rx, ry, R = g.cx, g.cy, g.rx, g.ry, g.R
    # ojeras moradas
    c, dc = _capa(g)
    for s in (-1, 1):
        ox = cx + s * rx * 0.4
        dc.ellipse([ox - R * 0.2, cy + R * 0.12, ox + R * 0.2, cy + R * 0.34], fill=(90, 60, 110, 90))
    _poner(g, c, g.WK * 0.01)
    d = g.d
    # cicatriz con puntos de sutura
    p0, p1 = (cx - rx * 0.78, cy - ry * 0.62), (cx - rx * 0.12, cy - ry * 0.42)
    d.line([p0, p1], fill=(110, 60, 70), width=g.w(0.045))
    for k in range(1, 5):
        u = k / 5
        x, y = p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u
        d.line([(x - R * 0.03, y - R * 0.09), (x + R * 0.03, y + R * 0.09)], fill=(110, 60, 70), width=g.w(0.03))
    # venda en la esquina
    bx, by = cx + rx * 0.62, cy - ry * 0.62
    ven = Image.new("RGBA", (int(R * 0.9), int(R * 0.26)), (236, 226, 200, 255))
    dv = ImageDraw.Draw(ven)
    for k in range(1, 4):
        dv.line([(k * R * 0.22, 0), (k * R * 0.22, R * 0.26)], fill=(200, 186, 156), width=g.w(0.02))
    _circ(dv, R * 0.65, R * 0.13, R * 0.05, fill=(170, 60, 60, 200))
    ven = ven.rotate(-35, expand=True, resample=Image.BICUBIC)
    _pegar(g.img, ven, int(bx - ven.width / 2), int(by - ven.height / 2))


def bruja(g: G):
    d = g.d
    cx, R, top = g.cx, g.R, g.tope
    negro, banda, oro = (44, 32, 58), (132, 72, 176), (236, 186, 60)
    base = top + g.ry * 0.22
    # cono doblado
    punta = (cx + g.rx * 0.55, top - R * 0.95)
    izq, der = (cx - g.rx * 0.62, base), (cx + g.rx * 0.62, base)
    pts = _bez(izq, (cx - g.rx * 0.25, top - R * 0.45), punta) + _bez(punta, (cx + g.rx * 0.2, top - R * 0.3), der)[1:]
    d.polygon(pts, fill=negro)
    d.rectangle([cx - g.rx * 0.58, base - R * 0.2, cx + g.rx * 0.58, base - R * 0.04], fill=banda)
    d.rectangle([cx - R * 0.1, base - R * 0.22, cx + R * 0.1, base - R * 0.02], outline=oro, width=g.w(0.045))
    # ala
    d.ellipse([cx - g.rx * 1.28, base - R * 0.12, cx + g.rx * 1.28, base + R * 0.16], fill=negro)
    d.arc([cx - g.rx * 1.22, base - R * 0.08, cx + g.rx * 1.22, base + R * 0.12], 200, 340,
          fill=(80, 64, 96), width=g.w(0.03))
    # murcielagos
    for i in range(2):
        x = cx + math.sin(g.t * 0.05 + i * 3) * g.WK * 0.36
        y = g.WK * (0.12 + 0.1 * i) + math.cos(g.t * 0.09 + i) * R * 0.1
        aleteo = math.sin(g.t * 0.7 + i) * R * 0.08
        s = R * 0.16
        d.polygon([(x, y), (x - s, y - s * 0.4 - aleteo), (x - s * 1.6, y + s * 0.1 - aleteo),
                   (x - s * 0.7, y + s * 0.25), (x, y + s * 0.45), (x + s * 0.7, y + s * 0.25),
                   (x + s * 1.6, y + s * 0.1 - aleteo), (x + s, y - s * 0.4 - aleteo)], fill=negro)


# =============================================================================== Navidad
ROJO, BLANCO = (206, 42, 48), (250, 250, 248)


def santa(g: G):
    d = g.d
    cx, cy, rx, ry, R, top = g.cx, g.cy, g.rx, g.ry, g.R, g.tope
    # barba esponjosa en la parte baja
    c, dc = _capa(g)
    for k in range(9):
        u = k / 8
        x = cx - rx * 0.92 + u * rx * 1.84
        y = cy + ry * (0.62 + 0.28 * math.sin(u * math.pi))
        _circ(dc, x, y, R * (0.2 + 0.1 * math.sin(u * math.pi)), fill=BLANCO + (255,))
    _circ(dc, cx, cy + ry * 0.98, R * 0.32, fill=BLANCO + (255,))
    for s in (-1, 1):                                    # bigote
        dc.ellipse([cx + (0 if s > 0 else -R * 0.46), cy + ry * 0.38, cx + (R * 0.46 if s > 0 else 0),
                    cy + ry * 0.6], fill=BLANCO + (255,))
    _poner(g, c)
    d = g.d
    # gorro caido hacia un lado
    base = top + ry * 0.32
    punta = (cx + rx * 1.12, top + R * 0.05)
    pts = _bez((cx - rx * 0.86, base), (cx - rx * 0.2, top - R * 0.75), punta) + \
        _bez(punta, (cx + rx * 0.5, top - R * 0.1), (cx + rx * 0.86, base))[1:]
    d.polygon(pts, fill=ROJO)
    d.rounded_rectangle([cx - rx * 0.98, base - R * 0.16, cx + rx * 0.98, base + R * 0.16], radius=R * 0.16,
                        fill=BLANCO)
    _circ(d, *punta, R * 0.17, fill=BLANCO)


def duende(g: G):
    d = g.d
    cx, cy, rx, ry, R, top = g.cx, g.cy, g.rx, g.ry, g.R, g.tope
    verde, verde2 = (46, 146, 76), (30, 110, 56)
    # orejas puntiagudas
    for s in (-1, 1):
        bx, by = cx + s * rx * 0.86, cy - ry * 0.42
        d.polygon([(bx, by - R * 0.12), (bx + s * R * 0.5, by - R * 0.42), (bx + s * R * 0.04, by + R * 0.16)],
                  fill=(236, 168, 186))
    base = top + ry * 0.26
    punta = (cx - rx * 0.95, top - R * 0.55)
    pts = _bez((cx - rx * 0.8, base), (cx - rx * 0.2, top - R * 0.95), punta) + \
        _bez(punta, (cx + rx * 0.1, top - R * 0.2), (cx + rx * 0.8, base))[1:]
    d.polygon(pts, fill=verde)
    for k in range(4):                                  # rayas rojas
        x0 = cx - rx * 0.8 + k * rx * 0.42
        d.line([(x0, base - R * 0.05), (x0 + rx * 0.12, base - R * 0.4)], fill=ROJO, width=g.w(0.07))
    d.rounded_rectangle([cx - rx * 0.92, base - R * 0.13, cx + rx * 0.92, base + R * 0.12], radius=R * 0.1,
                        fill=verde2)
    for k in range(7):                                  # zigzag dorado
        x = cx - rx * 0.9 + k * rx * 0.3
        d.polygon([(x, base + R * 0.1), (x + rx * 0.15, base + R * 0.26), (x + rx * 0.3, base + R * 0.1)],
                  fill=(232, 190, 64))
    vaiven = math.sin(g.t * 0.3) * R * 0.04
    _circ(d, punta[0], punta[1] + R * 0.1 + vaiven, R * 0.12, fill=(236, 190, 60))
    _circ(d, punta[0] - R * 0.03, punta[1] + R * 0.07 + vaiven, R * 0.04, fill=(255, 236, 160))


def reno(g: G):
    d = g.d
    cx, cy, rx, ry, R, top = g.cx, g.cy, g.rx, g.ry, g.R, g.tope
    cafe, cafe2 = (128, 84, 52), (160, 110, 70)
    for s in (-1, 1):
        b = (cx + s * rx * 0.42, top + R * 0.1)
        m = (cx + s * rx * 0.62, top - R * 0.5)
        f = (cx + s * rx * 1.05, top - R * 0.85)
        d.line(_bez(b, (cx + s * rx * 0.48, top - R * 0.2), m) + _bez(m, (cx + s * rx * 0.8, top - R * 0.65), f)[1:],
               fill=cafe, width=g.w(0.11), joint="curve")
        for p, q in (((cx + s * rx * 0.5, top - R * 0.25), (cx + s * rx * 0.2, top - R * 0.62)),
                     ((cx + s * rx * 0.66, top - R * 0.56), (cx + s * rx * 0.55, top - R * 0.95)),
                     ((cx + s * rx * 0.82, top - R * 0.7), (cx + s * rx * 1.2, top - R * 0.55))):
            d.line([p, q], fill=cafe, width=g.w(0.09))
            _circ(d, *q, R * 0.045, fill=cafe)
        _circ(d, *f, R * 0.055, fill=cafe)
        # oreja
        ox, oy = cx + s * rx * 0.86, top + R * 0.25
        d.ellipse([ox - R * 0.2, oy - R * 0.09, ox + R * 0.2, oy + R * 0.09], fill=cafe2)
    # nariz roja que brilla
    brillo = 0.5 + 0.5 * math.sin(g.t * 0.25)
    c, dc = _capa(g)
    _circ(dc, cx, cy + ry * 0.36, R * (0.2 + 0.05 * brillo), fill=(255, 80, 80, int(70 + 60 * brillo)))
    _poner(g, c, g.WK * 0.02)
    d = g.d
    _circ(d, cx, cy + ry * 0.36, R * 0.13, fill=(220, 40, 46))
    _circ(d, cx - R * 0.04, cy + ry * 0.32, R * 0.04, fill=(255, 190, 190))


# =============================================================================== Fiestas Patrias
ROJO_PE = (210, 16, 52)


def peruano(g: G):
    d = g.d
    cx, cy, rx, ry, R, top = g.cx, g.cy, g.rx, g.ry, g.R, g.tope
    # chullo: gorro tejido con orejeras, trenzas y pompon
    alto = ry * 0.62
    caja = [cx - rx * 1.0, top - R * 0.12, cx + rx * 1.0, top + alto * 1.9]
    c, dc = _capa(g)
    dc.chord(caja, 180, 360, fill=ROJO_PE + (255,))
    for s in (-1, 1):                                    # orejeras
        x = cx + s * rx * 0.78
        dc.polygon([(x - R * 0.24, top + alto * 0.85), (x + R * 0.24, top + alto * 0.85),
                    (x + R * 0.08, cy + ry * 0.2), (x - R * 0.08, cy + ry * 0.2)], fill=ROJO_PE + (255,))
    _poner(g, c)
    d = g.d
    yb = top + alto * 0.45                               # franja blanca con rombos
    d.rectangle([cx - rx * 0.96, yb - R * 0.11, cx + rx * 0.96, yb + R * 0.11], fill=BLANCO)
    colores = [(250, 190, 30), (40, 150, 200), ROJO_PE, (60, 160, 90)]
    for k in range(7):
        x = cx - rx * 0.78 + k * rx * 0.26
        r = R * 0.075
        d.polygon([(x, yb - r), (x + r, yb), (x, yb + r), (x - r, yb)], fill=colores[k % 4])
    for k in range(9):                                   # zigzag del borde
        x = cx - rx * 0.96 + k * rx * 0.24
        yy = top + alto * 0.85
        d.polygon([(x, yy), (x + rx * 0.12, yy - R * 0.1), (x + rx * 0.24, yy)], fill=BLANCO)
    for s in (-1, 1):                                    # trenzas con pomponcitos
        x = cx + s * rx * 0.78
        d.line([(x, cy + ry * 0.2), (x + s * R * 0.03, cy + ry * 0.55)], fill=BLANCO, width=g.w(0.04))
        _circ(d, x + s * R * 0.03, cy + ry * 0.6, R * 0.07, fill=(250, 190, 30))
    _circ(d, cx, top - R * 0.12, R * 0.14, fill=BLANCO)  # pompon
    _circ(d, cx, top - R * 0.12, R * 0.08, fill=ROJO_PE)
    # escarapela
    ex, ey = cx + rx * 0.55, cy + ry * 0.62
    d.polygon([(ex - R * 0.08, ey), (ex - R * 0.18, ey + R * 0.34), (ex - R * 0.04, ey + R * 0.26)], fill=ROJO_PE)
    d.polygon([(ex + R * 0.08, ey), (ex + R * 0.18, ey + R * 0.34), (ex + R * 0.04, ey + R * 0.26)], fill=ROJO_PE)
    for r, col in ((0.16, ROJO_PE), (0.11, BLANCO), (0.06, ROJO_PE)):
        _circ(d, ex, ey, R * r, fill=col)
    # banderita que ondea
    px, py = cx - rx * 1.1, cy + ry * 0.1
    d.line([(px, py), (px, py - R * 0.95)], fill=(120, 90, 60), width=g.w(0.05))
    w, h = R * 0.6, R * 0.38
    on = math.sin(g.t * 0.3) * R * 0.04
    for k, col in enumerate((ROJO_PE, BLANCO, ROJO_PE)):
        x0 = px + k * w / 3
        d.polygon([(x0, py - R * 0.95 + on * k / 3), (x0 + w / 3, py - R * 0.95 + on * (k + 1) / 3),
                   (x0 + w / 3, py - R * 0.95 + h + on * (k + 1) / 3), (x0, py - R * 0.95 + h + on * k / 3)], fill=col)


# =============================================================================== Cumpleaños
def cumple(g: G):
    _confeti(g, [(240, 90, 120), (80, 160, 230), (250, 200, 60), (90, 200, 140), (170, 110, 220)])
    d = g.d
    cx, R, top = g.cx, g.R, g.tope
    base_i, base_d = (cx - g.rx * 0.5, top + g.ry * 0.2), (cx + g.rx * 0.38, top + g.ry * 0.08)
    punta = (cx + g.rx * 0.08, top - R * 0.95)
    d.polygon([base_i, punta, base_d], fill=(90, 160, 232))
    for k in range(1, 4):                               # rayas
        u = k / 4
        a = (base_i[0] + (punta[0] - base_i[0]) * u, base_i[1] + (punta[1] - base_i[1]) * u)
        b = (base_d[0] + (punta[0] - base_d[0]) * u, base_d[1] + (punta[1] - base_d[1]) * u)
        d.line([a, b], fill=(250, 210, 70), width=g.w(0.08))
    for k in range(5):                                  # pompon de flecos
        ang = -math.pi / 2 + (k - 2) * 0.5
        d.line([punta, (punta[0] + math.cos(ang) * R * 0.2, punta[1] + math.sin(ang) * R * 0.2)],
               fill=(240, 90, 120), width=g.w(0.05))
    _circ(d, *punta, R * 0.07, fill=(240, 90, 120))
    d.line([base_i, (cx - g.rx * 0.62, g.cy + g.ry * 0.1)], fill=(120, 120, 130), width=g.w(0.02))


# =============================================================================== Carnavales
PINTURAS = [(40, 140, 230), (250, 196, 40), (60, 190, 110), (170, 90, 220), (240, 100, 60)]


def carnaval(g: G):
    cx, cy, rx, ry, R = g.cx, g.cy, g.rx, g.ry, g.R
    c, dc = _capa(g)
    manchas = [(-0.55, -0.5, 0.17), (0.6, -0.2, 0.14), (-0.3, 0.55, 0.15), (0.35, 0.62, 0.12), (0.05, -0.78, 0.1)]
    for k, (fx, fy, fr) in enumerate(manchas):          # salpicaduras de pintura en el cuerpo
        x, y, r = cx + fx * rx, cy + fy * ry, R * fr
        col = PINTURAS[k % len(PINTURAS)] + (235,)
        _circ(dc, x, y, r, fill=col)
        for j in range(6):
            a = j * 1.05 + k
            _circ(dc, x + math.cos(a) * r * 1.35, y + math.sin(a) * r * 1.35, r * 0.28, fill=col)
        dc.line([(x, y + r * 0.6), (x + r * 0.1, y + r * 1.9)], fill=col, width=int(r * 0.35))
        _circ(dc, x + r * 0.1, y + r * 1.9, r * 0.22, fill=col)
    _poner(g, c)
    d = g.d
    # pistola de agua de juguete
    px, py = cx + rx * 1.02, cy + ry * 0.32
    d.rounded_rectangle([px - R * 0.1, py - R * 0.12, px + R * 0.42, py + R * 0.08], radius=R * 0.06,
                        fill=(250, 120, 40))
    d.rounded_rectangle([px - R * 0.02, py, px + R * 0.12, py + R * 0.3], radius=R * 0.04, fill=(240, 90, 30))
    _circ(d, px + R * 0.2, py - R * 0.18, R * 0.1, fill=(80, 180, 240))
    d.rectangle([px + R * 0.42, py - R * 0.07, px + R * 0.52, py + R * 0.01], fill=(60, 60, 70))
    # chorro de gotas
    c, dc = _capa(g)
    for i in range(6):
        u = ((g.t * 0.06) + i / 6) % 1.0
        x = px + R * 0.55 + u * R * 1.0
        y = py - R * 0.05 - math.sin(u * math.pi) * R * 0.35 + u * u * R * 0.5
        _circ(dc, x, y, R * (0.05 - 0.02 * u), fill=(90, 180, 245, int(230 * (1 - u * 0.6))))
    _poner(g, c)


# =============================================================================== Recien pagado
@lru_cache(maxsize=16)
def _billete(ancho: int, angulo: int) -> Image.Image:
    alto = int(ancho * 0.5)
    b = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
    d = ImageDraw.Draw(b)
    d.rounded_rectangle([0, 0, ancho - 1, alto - 1], radius=max(1, alto // 8), fill=(120, 190, 110, 255),
                        outline=(60, 130, 60, 255), width=max(1, ancho // 30))
    d.ellipse([ancho * 0.36, alto * 0.18, ancho * 0.64, alto * 0.82], fill=(200, 236, 190, 255))
    f = _fuente(max(6, int(alto * 0.5)))
    d.text((ancho / 2, alto / 2), "$", font=f, fill=(40, 110, 50, 255), anchor="mm")
    return b.rotate(angulo, expand=True, resample=Image.BICUBIC)


def pagado_lluvia(g: G):
    ancho = max(8, int(g.R * 0.42))
    for i in range(7):
        x, y, _ = _caida(g, i, 0.008, 0.29)
        b = _billete(ancho, int(((g.t * 4 + i * 47) % 360) // 30 * 30))
        px, py = int(x - b.width / 2), int(y - b.height / 2)
        _pegar(g.img, b, px, py)


def ojos_dinero(g: G, parpadeo: float = 1.0):
    d = g.d
    f = _fuente(max(8, int(g.R * 0.62 * max(0.25, parpadeo))))
    for s in (-1, 1):
        x, y = g.cx + s * g.rx * 0.4, g.cy + g.ry * 0.04
        d.text((x, y), "$", font=f, fill=(34, 140, 70), anchor="mm", stroke_width=g.w(0.035),
               stroke_fill=(20, 80, 40))
    # destellos
    if g.t % 20 < 8:
        for s in (-1, 1):
            x, y = g.cx + s * g.rx * 0.62, g.cy - g.ry * 0.25
            r = g.R * 0.08
            d.polygon([(x, y - r), (x + r * 0.3, y), (x, y + r), (x - r * 0.3, y)], fill=(255, 230, 120))
            d.polygon([(x - r, y), (x, y + r * 0.3), (x + r, y), (x, y - r * 0.3)], fill=(255, 230, 120))


# =============================================================================== Pijamada
def pijama(g: G):
    d = g.d
    cx, R, top, rx = g.cx, g.R, g.tope, g.rx
    azul, cuff = (78, 96, 176), (236, 236, 246)
    base = top + g.ry * 0.3
    punta = (cx + rx * 1.15, g.cy - g.ry * 0.05)
    pts = _bez((cx - rx * 0.88, base), (cx - rx * 0.1, top - R * 0.8), (cx + rx * 0.7, top - R * 0.2)) + \
        _bez((cx + rx * 0.7, top - R * 0.2), (cx + rx * 1.15, top - R * 0.05), punta)[1:] + \
        _bez(punta, (cx + rx * 0.9, top + R * 0.1), (cx + rx * 0.88, base))[1:]
    d.polygon(pts, fill=azul)
    for (fx, fy) in ((-0.4, -0.35), (0.15, -0.55), (0.6, -0.1)):    # estrellitas
        x, y, r = cx + fx * rx, top + fy * R, R * 0.07
        d.polygon([(x + math.cos(a) * (r if k % 2 == 0 else r * 0.45), y + math.sin(a) * (r if k % 2 == 0 else r * 0.45))
                   for k, a in enumerate([-math.pi / 2 + j * math.pi / 5 for j in range(10)])], fill=(250, 220, 90))
    d.rounded_rectangle([cx - rx * 0.98, base - R * 0.14, cx + rx * 0.98, base + R * 0.14], radius=R * 0.14, fill=cuff)
    _circ(d, *punta, R * 0.15, fill=cuff)
    # Z z que suben
    c, dc = _capa(g)
    for i in range(3):
        u = (g.t * 0.015 + i / 3) % 1.0
        f = _fuente(max(8, int(R * (0.22 + 0.12 * i))))
        dc.text((cx - rx * 0.9 - u * R * 0.3, top - u * R * 0.9), "Z", font=f, fill=(78, 96, 176, int(220 * (1 - u))))
    _poner(g, c)


# =============================================================================== Año Nuevo
AMARILLO, ORO = (252, 210, 40), (220, 160, 20)


def anio_nuevo(g: G):
    _confeti(g, [AMARILLO, ORO, (255, 245, 190), (240, 240, 240)], n=12, vel=0.009)
    d = g.d
    cx, R, top, rx = g.cx, g.R, g.tope, g.rx
    # copa / sombrero de fiesta amarillo con el año nuevo
    base = top + g.ry * 0.22
    d.ellipse([cx - rx * 0.95, base - R * 0.1, cx + rx * 0.95, base + R * 0.14], fill=ORO)
    d.rounded_rectangle([cx - rx * 0.58, top - R * 0.62, cx + rx * 0.58, base + R * 0.02], radius=R * 0.06,
                        fill=AMARILLO)
    d.rectangle([cx - rx * 0.58, base - R * 0.22, cx + rx * 0.58, base - R * 0.06], fill=(30, 30, 40))
    hoy = date.today()
    anio = hoy.year + 1 if hoy.month == 12 else hoy.year
    f = _fuente(max(8, int(R * 0.24)))
    d.text((cx, top - R * 0.3), str(anio), font=f, fill=(30, 30, 40), anchor="mm")
    for k in range(4):                                   # brillitos
        if (g.t + k * 5) % 16 < 8:
            x, y, r = cx + (k - 1.5) * rx * 0.34, top - R * (0.5 + 0.1 * (k % 2)), R * 0.05
            d.polygon([(x, y - r), (x + r * 0.3, y), (x, y + r), (x - r * 0.3, y)], fill=(255, 255, 255))
    # serpentina
    d.line([(cx - rx * 1.1 + k * R * 0.12, base + R * 0.3 + math.sin(k + g.t * 0.2) * R * 0.08) for k in range(10)],
           fill=(240, 90, 120), width=g.w(0.04), joint="curve")


# =============================================================================== estilo anime (diseños propios)
def orejas_electricas(g: G):
    d = g.d
    cx, cy, rx, ry, R, top = g.cx, g.cy, g.rx, g.ry, g.R, g.tope
    amar, negro = (252, 214, 54), (40, 36, 40)
    for s in (-1, 1):
        mov = math.sin(g.t * 0.2 + s) * R * 0.05
        b1, b2 = (cx + s * rx * 0.2, top + R * 0.12), (cx + s * rx * 0.7, top + R * 0.3)
        p = (cx + s * rx * 1.05, top - R * 0.85 + mov)
        oreja = suavizar([b1, (cx + s * rx * 0.45, top - R * 0.3), p, (cx + s * rx * 0.95, top - R * 0.1), b2], 2)
        d.polygon(oreja, fill=amar)
        q = (p[0] - (p[0] - b1[0]) * 0.32, p[1] + (b1[1] - p[1]) * 0.32)
        r_ = (p[0] - (p[0] - b2[0]) * 0.32, p[1] + (b2[1] - p[1]) * 0.32)
        d.polygon(suavizar([p, q, r_], 2), fill=negro)
    # cachetes rojos y chispitas
    for s in (-1, 1):
        _circ(d, cx + s * rx * 0.66, cy + ry * 0.28, R * 0.13, fill=(232, 70, 60))
    if g.t % 14 < 6:
        for s in (-1, 1):
            x, y = cx + s * rx * 1.05, cy + ry * 0.2
            d.line([(x, y - R * 0.15), (x + s * R * 0.1, y - R * 0.02), (x - s * R * 0.02, y + R * 0.02),
                    (x + s * R * 0.12, y + R * 0.18)], fill=(255, 230, 60), width=g.w(0.045))


def gorra_entrenador(g: G):
    d = g.d
    cx, R, top, rx = g.cx, g.R, g.tope, g.rx
    rojo, blanco = (214, 40, 46), (248, 248, 248)
    base = top + g.ry * 0.36
    caja = [cx - rx * 0.92, top - R * 0.2, cx + rx * 0.92, base + (base - top) * 0.9]
    d.chord(caja, 180, 360, fill=rojo)
    d.chord([cx - rx * 0.5, top - R * 0.12, cx + rx * 0.5, base + (base - top) * 0.6], 200, 340, fill=blanco)
    d.line([(cx, top - R * 0.15), (cx, base - R * 0.02)], fill=(190, 30, 38), width=g.w(0.03))
    # visera
    d.chord([cx - rx * 0.35, base - R * 0.22, cx + rx * 1.35, base + R * 0.2], 0, 180, fill=rojo)
    d.line([(cx - rx * 0.92, base), (cx + rx * 0.95, base)], fill=(170, 26, 34), width=g.w(0.04))
    _circ(d, cx, top - R * 0.17, R * 0.06, fill=rojo)


LINEA = (34, 30, 40)


def _angulo(a, v, b) -> float:
    ux, uy, wx, wy = a[0] - v[0], a[1] - v[1], b[0] - v[0], b[1] - v[1]
    n = math.hypot(ux, uy) * math.hypot(wx, wy)
    if n == 0:
        return 180.0
    return math.degrees(math.acos(max(-1.0, min(1.0, (ux * wx + uy * wy) / n))))


PUNTA_GRADOS = 75     # esquinas mas cerradas que esto son PUNTAS: se quedan afiladas


def suavizar(pts, veces: int = 3, cerrado: bool = True):
    """Redondea las esquinas abiertas (curvas suaves) y deja afiladas las puntas
    (picos de cabello, dientes, garras, cuernos, orejas)."""
    pts = [tuple(p) for p in pts]
    n = len(pts)
    if n < 3:
        return pts
    marcados = []
    for i, v in enumerate(pts):
        if not cerrado and i in (0, n - 1):
            marcados.append((v, True))
            continue
        marcados.append((v, _angulo(pts[i - 1], v, pts[(i + 1) % n]) < PUNTA_GRADOS))
    for _ in range(veces):
        nuevo = []
        m = len(marcados)
        for i, (v, afilado) in enumerate(marcados):
            if afilado:
                nuevo.append((v, True))
                continue
            a, b = marcados[i - 1][0], marcados[(i + 1) % m][0]
            nuevo.append(((v[0] * 0.75 + a[0] * 0.25, v[1] * 0.75 + a[1] * 0.25), False))
            nuevo.append(((v[0] * 0.75 + b[0] * 0.25, v[1] * 0.75 + b[1] * 0.25), False))
        marcados = nuevo
    return [p for p, _ in marcados]


def _contorno(d, pts, relleno, g, grosor=0.035, suave: int = 3):
    pts = suavizar(pts, suave) if suave else pts
    d.polygon(pts, fill=relleno)
    d.line(pts + pts[:1], fill=LINEA, width=g.w(grosor), joint="curve")


# =============================================================================== San Valentin
def _corazon(d, x, y, r, col):
    _circ(d, x - r * 0.5, y - r * 0.2, r * 0.55, fill=col)
    _circ(d, x + r * 0.5, y - r * 0.2, r * 0.55, fill=col)
    d.polygon([(x - r * 1.02, y - r * 0.05), (x + r * 1.02, y - r * 0.05), (x, y + r * 1.05)], fill=col)


def valentin_detras(g: G):
    c, dc = _capa(g)
    for i in range(7):                                    # corazones que suben
        u = (g.t * 0.012 + i / 7) % 1.0
        x = ((i * 0.618 + 0.11) % 1.0) * g.WK + math.sin(g.t * 0.07 + i) * g.R * 0.12
        y = g.WK * (1.02 - u * 1.08)
        col = ((236, 72, 110), (250, 140, 170), (210, 40, 70))[i % 3]
        _corazon(dc, x, y, g.R * (0.09 + 0.03 * (i % 3)), col + (int(240 * min(1, (1 - u) * 2.5)),))
    _poner(g, c)


def valentin(g: G):
    d = g.d
    cx, cy, rx, ry, R, top = g.cx, g.cy, g.rx, g.ry, g.R, g.tope
    # cachetes muy sonrojados
    c, dc = _capa(g)
    for s in (-1, 1):
        dc.ellipse([cx + s * rx * 0.6 - R * 0.17, cy + ry * 0.24 - R * 0.11, cx + s * rx * 0.6 + R * 0.17,
                    cy + ry * 0.24 + R * 0.11], fill=(240, 70, 110, 150))
    _poner(g, c, g.WK * 0.01)
    d = g.d
    # vincha con corazones en resortes que rebotan
    for s in (-1, 1):
        rebote = math.sin(g.t * 0.35 + s) * R * 0.07
        base = (cx + s * rx * 0.35, top + R * 0.08)
        punta = (cx + s * rx * 0.62, top - R * 0.55 + rebote)
        pts = [(base[0] + (punta[0] - base[0]) * u + math.sin(u * 18) * R * 0.04,
                base[1] + (punta[1] - base[1]) * u) for u in [k / 24 for k in range(25)]]
        d.line(pts, fill=(200, 60, 90), width=g.w(0.035))
        _corazon(d, punta[0], punta[1], R * 0.17, (226, 46, 86))
        _circ(d, punta[0] - R * 0.08, punta[1] - R * 0.1, R * 0.04, fill=(255, 200, 215))
    d.arc([cx - rx * 0.98, top - R * 0.05, cx + rx * 0.98, top + ry * 1.2], 200, 340, fill=(226, 46, 86),
          width=g.w(0.08))
    # cartita
    x, y = cx - rx * 1.0, cy + ry * 0.55
    d.rounded_rectangle([x - R * 0.28, y - R * 0.19, x + R * 0.28, y + R * 0.19], radius=R * 0.04,
                        fill=(255, 250, 246), outline=(230, 190, 200), width=g.w(0.02))
    d.line([(x - R * 0.28, y - R * 0.17), (x, y + R * 0.02), (x + R * 0.28, y - R * 0.17)], fill=(230, 190, 200),
           width=g.w(0.025))
    _corazon(d, x, y + R * 0.02, R * 0.07, (226, 46, 86))


# =============================================================================== Estudioso (nerd)
def estudioso(g: G):
    d = g.d
    cx, cy, rx, ry, R, top = g.cx, g.cy, g.rx, g.ry, g.R, g.tope
    marco = (30, 28, 34)
    ex, ey = rx * 0.4, cy + ry * 0.04
    # lapiz detras de la "oreja"
    x, y = cx + rx * 0.72, top + R * 0.15
    d.line([(x - R * 0.35, y + R * 0.25), (x + R * 0.32, y - R * 0.3)], fill=(250, 200, 50), width=g.w(0.11))
    d.polygon([(x + R * 0.28, y - R * 0.34), (x + R * 0.44, y - R * 0.46), (x + R * 0.38, y - R * 0.24)],
              fill=(240, 210, 170))
    _circ(d, x - R * 0.36, y + R * 0.27, R * 0.055, fill=(236, 120, 140))
    # anteojos de marco grueso, cuadrados, con cinta al medio
    c, dc = _capa(g)
    for s in (-1, 1):
        x = cx + s * ex
        dc.rounded_rectangle([x - R * 0.25, ey - R * 0.22, x + R * 0.25, ey + R * 0.22], radius=R * 0.07,
                             fill=(220, 236, 255, 70))
    _poner(g, c)
    d = g.d
    for s in (-1, 1):
        x = cx + s * ex
        d.rounded_rectangle([x - R * 0.25, ey - R * 0.22, x + R * 0.25, ey + R * 0.22], radius=R * 0.07,
                            outline=marco, width=g.w(0.075))
        d.line([(x - R * 0.13, ey - R * 0.12), (x - R * 0.04, ey - R * 0.17)], fill=(255, 255, 255), width=g.w(0.03))
        d.line([(x + s * R * 0.25, ey - R * 0.08), (cx + s * rx * 0.95, ey - R * 0.14)], fill=marco, width=g.w(0.05))
    d.line([(cx - ex + R * 0.25, ey - R * 0.05), (cx + ex - R * 0.25, ey - R * 0.05)], fill=marco, width=g.w(0.07))
    d.rectangle([cx - R * 0.08, ey - R * 0.12, cx + R * 0.08, ey + R * 0.02], fill=(245, 245, 240),
                outline=(200, 200, 195), width=g.w(0.015))
    # corbatin a cuadros
    by = cy + ry * 0.78
    for s in (-1, 1):
        _contorno(d, [(cx, by), (cx + s * R * 0.34, by - R * 0.19), (cx + s * R * 0.34, by + R * 0.19)],
                  (200, 40, 60), g, 0.025, 2)
        d.line([(cx + s * R * 0.12, by - R * 0.08), (cx + s * R * 0.12, by + R * 0.08)], fill=(150, 20, 40),
               width=g.w(0.03))
        d.line([(cx + s * R * 0.24, by - R * 0.12), (cx + s * R * 0.24, by + R * 0.12)], fill=(150, 20, 40),
               width=g.w(0.03))
    _circ(d, cx, by, R * 0.08, fill=(170, 26, 46))
    # foquito de idea de vez en cuando
    if (g.t // 30) % 4 == 0:
        x, y = cx - rx * 0.55, top - R * 0.3
        c, dc = _capa(g)
        _circ(dc, x, y, R * 0.24, fill=(255, 230, 120, 110))
        _poner(g, c, g.WK * 0.015)
        d = g.d
        _circ(d, x, y, R * 0.12, fill=(255, 220, 80))
        d.rectangle([x - R * 0.06, y + R * 0.1, x + R * 0.06, y + R * 0.18], fill=(150, 150, 160))


# =============================================================================== Premio (retos)
def campeon(g: G):
    d = g.d
    cx, cy, rx, ry, R, top = g.cx, g.cy, g.rx, g.ry, g.R, g.tope
    oro, oro2, rojo, azul = (248, 196, 48), (206, 150, 24), (214, 48, 64), (58, 110, 210)
    # brillo detras de la corona
    c, dc = _capa(g)
    _circ(dc, cx, top - R * 0.2, R * 0.75, fill=(255, 230, 120, 70 + int(40 * math.sin(g.t * 0.2))))
    _poner(g, c, g.WK * 0.03)
    d = g.d
    base = top + R * 0.18
    puntas = [(cx - rx * 0.72, base), (cx - rx * 0.78, top - R * 0.45), (cx - rx * 0.4, top - R * 0.1),
              (cx, top - R * 0.62), (cx + rx * 0.4, top - R * 0.1), (cx + rx * 0.78, top - R * 0.45),
              (cx + rx * 0.72, base)]
    _contorno(d, puntas, oro, g, 0.035, 0)
    d.rounded_rectangle([cx - rx * 0.76, base - R * 0.12, cx + rx * 0.76, base + R * 0.08], radius=R * 0.05,
                        fill=oro2, outline=LINEA, width=g.w(0.03))
    for k, (x, y) in enumerate(((cx - rx * 0.78, top - R * 0.45), (cx, top - R * 0.62), (cx + rx * 0.78, top - R * 0.45))):
        _circ(d, x, y, R * 0.07, fill=(255, 240, 200), outline=LINEA, width=g.w(0.02))
    for k, x in enumerate((cx - rx * 0.4, cx, cx + rx * 0.4)):
        _circ(d, x, base - R * 0.02, R * 0.06, fill=(rojo, azul, rojo)[k])
    # medalla con cinta
    mx, my = cx + rx * 0.55, cy + ry * 0.62
    d.polygon([(mx - R * 0.12, my - R * 0.32), (mx - R * 0.02, my - R * 0.05), (mx - R * 0.2, my - R * 0.05)], fill=rojo)
    d.polygon([(mx + R * 0.12, my - R * 0.32), (mx + R * 0.02, my - R * 0.05), (mx + R * 0.2, my - R * 0.05)], fill=azul)
    _circ(d, mx, my + R * 0.05, R * 0.15, fill=oro, outline=oro2, width=g.w(0.03))
    f = _fuente(max(8, int(R * 0.17)))
    d.text((mx, my + R * 0.05), "1", font=f, fill=oro2, anchor="mm")
    if g.t % 18 < 7:                                   # destellos
        for x, y in ((cx - rx * 0.95, top - R * 0.2), (cx + rx * 0.98, top + R * 0.05)):
            r = R * 0.07
            d.polygon([(x, y - r), (x + r * 0.3, y), (x, y + r), (x - r * 0.3, y)], fill=(255, 245, 190))
            d.polygon([(x - r, y), (x, y + r * 0.3), (x + r, y), (x, y - r * 0.3)], fill=(255, 245, 190))


# =============================================================================== catalogo
@dataclass
class Tema:
    clave: str
    nombre: str
    grupo: str
    delante: Callable[[G], None] | None = None
    detras: Callable[[G], None] | None = None
    color: Callable | None = None
    ojos: str = ""
    sin_diadema: bool = False
    pose: str = ""                    # "" de pie | "acostado" (boca abajo, mirando al piso)
    modulo: str = "fechas"
    fechas: tuple = ()                # modulos externos: (("02-10", "02-14"), ...)


# Modulos incluidos (cada usuario elige cuales usar; los externos se agregan sin recompilar)
MODULOS_BASE = {
    "fechas": "Fechas especiales (Halloween, Navidad, Fiestas Patrias…)",
    "divertidos": "Divertidos (recién pagado, pijamada, estudioso)",
    "anime": "Estilo anime (orejas eléctricas, gorra de entrenador)",
    "premios": "Premios (se ganan con los retos semanales)",
}

TEMAS: dict[str, Tema] = {t.clave: t for t in [
    Tema("zombi", "Zombi", "Halloween", zombi, color=zombi_color),
    Tema("bruja", "Bruja", "Halloween", bruja),
    Tema("santa", "Papá Noel", "Navidad", santa),
    Tema("duende", "Duende", "Navidad", duende),
    Tema("reno", "Reno", "Navidad", reno),
    Tema("peruano", "Peruano (chullo y escarapela)", "Fiestas Patrias", peruano, sin_diadema=True),
    Tema("valentin", "San Valentín", "San Valentín", valentin, detras=valentin_detras),
    Tema("cumple", "Cumpleañero", "Cumpleaños", cumple),
    Tema("carnaval", "Carnavalero", "Carnavales", carnaval),
    Tema("anio_nuevo", "Año Nuevo", "Año Nuevo", anio_nuevo),
    Tema("pagado", "Recién pagado", "Día de pago", detras=pagado_lluvia, ojos="dinero", modulo="divertidos"),
    Tema("pijama", "Pijamada", "Noche", pijama, modulo="divertidos"),
    Tema("estudioso", "Estudioso (nerd)", "Divertidos", estudioso, modulo="divertidos"),
    Tema("campeon", "Campeón del reto", "Premios", campeon, modulo="premios"),
    Tema("orejas_electricas", "Orejas eléctricas", "Anime", orejas_electricas, modulo="anime"),
    Tema("gorra_entrenador", "Gorra de entrenador", "Anime", gorra_entrenador, modulo="anime"),
]}

EXTRA: dict[str, Tema] = {}           # cargados desde las carpetas de modulos (ver modulos_disfraz.py)
MODULOS_EXTRA: dict[str, dict] = {}   # id -> {nombre, autor, ruta, origen, disfraces, error}


def obtener(clave: str) -> Tema | None:
    return TEMAS.get(clave) or EXTRA.get(clave)


def todos() -> list[Tema]:
    return list(TEMAS.values()) + list(EXTRA.values())


def modulos_disponibles() -> dict[str, str]:
    out = dict(MODULOS_BASE)
    for mid, m in MODULOS_EXTRA.items():
        out[mid] = m["nombre"] + (f" · {m['autor']}" if m.get("autor") else "")
    return out


def activos(cfg) -> set[str]:
    inactivos = set(getattr(cfg, "modulos_inactivos", []) or [])
    return {m for m in modulos_disponibles() if m not in inactivos}


def ganado(t: Tema, cfg) -> bool:
    """Los premios solo aparecen si se ganaron."""
    return t.modulo != "premios" or t.clave in (getattr(cfg, "disfraces_ganados", []) or [])


def disponibles(cfg) -> list[Tema]:
    act = activos(cfg)
    return [t for t in todos() if t.modulo in act and ganado(t, cfg)]


def _ultimo_dia(d: date) -> int:
    return calendar.monthrange(d.year, d.month)[1]


def es_dia_pago(d: date, dias_pago) -> bool:
    """dias_pago: p. ej. [15, 30]; 30 o 31 significan 'fin de mes'. Cuenta el dia y el siguiente."""
    for x in dias_pago or []:
        try:
            x = int(x)
        except (TypeError, ValueError):
            continue
        dia = min(x, _ultimo_dia(d)) if x < 28 else _ultimo_dia(d)
        if d.day == dia:
            return True
        ayer = date.fromordinal(d.toordinal() - 1)
        dia_ayer = min(x, _ultimo_dia(ayer)) if x < 28 else _ultimo_dia(ayer)
        if ayer.day == dia_ayer:
            return True
    return False


def _en_rango(d: date, desde: str, hasta: str) -> bool:
    try:
        a = tuple(int(x) for x in desde.split("-"))
        b = tuple(int(x) for x in hasta.split("-"))
    except (ValueError, AttributeError):
        return False
    hoy = (d.month, d.day)
    return a <= hoy <= b if a <= b else (hoy >= a or hoy <= b)     # rangos que cruzan el año


def automatico(ahora: datetime | None = None, cumple: str = "", dias_pago=None, permitidos=None) -> str:
    """Disfraz segun la fecha. cumple = 'DD/MM'. permitidos = claves usables (None: todas)."""
    ahora = ahora or datetime.now()
    d = ahora.date()
    m, dia = d.month, d.day

    def ok(*claves):
        libres = [c for c in claves if permitidos is None or c in permitidos]
        return libres[d.toordinal() % len(libres)] if libres else ""

    try:
        cd, cm = (int(x) for x in cumple.split("/")[:2])
        if (dia, m) == (cd, cm) and ok("cumple"):
            return "cumple"
    except (ValueError, AttributeError):
        pass
    for t in EXTRA.values():                              # los modulos externos con fecha van primero
        if (permitidos is None or t.clave in permitidos) and any(_en_rango(d, a, b) for a, b in t.fechas):
            return t.clave
    reglas = [
        ((m == 12 and dia >= 30) or (m == 1 and dia <= 2), ("anio_nuevo",)),
        (m == 12 and dia <= 26, ("santa", "duende", "reno")),
        ((m == 10 and dia >= 24) or (m == 11 and dia == 1), ("zombi", "bruja")),
        (m == 7 and 20 <= dia <= 31, ("peruano",)),
        (m == 2 and dia in (13, 14), ("valentin",)),
        (m == 2, ("carnaval",)),
        (es_dia_pago(d, dias_pago), ("pagado",)),
        (ahora.hour >= 22 or ahora.hour < 6, ("pijama",)),
    ]
    for cumple_regla, claves in reglas:
        if cumple_regla and ok(*claves):
            return ok(*claves)
    return ""


def elegido(cfg, ahora: datetime | None = None) -> str:
    modo = getattr(cfg, "tema_avatar", "auto") or "auto"
    if modo == "auto":
        permitidos = {t.clave for t in disponibles(cfg)}
        return automatico(ahora, getattr(cfg, "cumpleanos", ""), getattr(cfg, "dias_pago", [15, 30]), permitidos)
    t = obtener(modo)
    if modo == "ninguno" or not t or not ganado(t, cfg):
        return ""
    return modo
