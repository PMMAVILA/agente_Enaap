"""
Enaap — render del avatar (adaptado de MDY Call Reminder v2, `v2/mascota.py`).

"Masita" rosa con diadema de call center y ojos "I I"; sin boca, la emocion va en
ojos y cejas. Aqui el render es independiente de Tk: produce una imagen PIL RGBA
por fotograma que el overlay (Qt) pinta con transparencia real.

Estados nuevos respecto al original:
  - levantado: el usuario lo sostiene con el mouse (se estira, ojos abiertos "O")
  - dormido:   sin pendientes y sin interaccion un buen rato (ojos cerrados)
  - aterrizaje: aplastamiento al caer tras soltarlo
"""

from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw, ImageFilter

BASE = (240, 185, 200)    # rosa palido  #F0B9C8
WARN = (198, 130, 30)     # ambar        #C6821E
DANGER = (192, 67, 60)    # rojo         #C0433C
OJO = (58, 42, 50)        # ojos         #3A2A32
DIADEMA = (42, 58, 68)    # diadema      #2A3A44
DIAD_HI = (92, 110, 120)


def _lerp(a, b, f):
    f = max(0.0, min(1.0, f))
    return tuple(int(round(a[i] + (b[i] - a[i]) * f)) for i in range(3))


def _light(c, f):
    return tuple(int(round(v + (255 - v) * f)) for v in c)


def _dark(c, f):
    return tuple(int(round(v * (1 - f))) for v in c)


class EnaapRender:
    def __init__(self, tam: int = 150, con_diadema: bool = True, ss: int = 2):
        self.tam = tam
        self.con_diadema = con_diadema
        self.SS = ss
        self.WK = tam * ss
        self.sin_sombra = False

        self.agit = 0.0
        self.t = 0
        self.blink = 0
        self.blink_max = 3
        self.next_blink = random.randint(40, 90)
        self.squish = 0.0           # >0 aplasta (caricia/aterrizaje)
        self.stretch = 0.0          # >0 estira vertical (levantado)
        self.tilt_x = 0.0           # inclinacion por velocidad al arrastrar
        self.dizzy = 0.0
        self.jump = 0.0
        self.react = None           # caricia | golpe | feliz | sorpresa
        self.react_fin = 0
        self.enojado = False
        self.triste = False
        self.dormido = False
        self.levantado = False
        self.tema = ""              # disfraz (ver temas.py)
        self.posicion_disfraz = False   # usa la posicion de disfraz aunque no haya tema (plantilla)
        self.look = [0.0, 0.0]
        self._golpes: list[int] = []

    # --- reacciones -----------------------------------------------------------
    def reaccion(self, tipo: str, dur: int = 14) -> None:
        self.react = tipo
        self.react_fin = self.t + dur
        self.dormido = False
        if tipo in ("caricia", "feliz"):
            self.squish = 1.0
            self.jump = 1.0
        elif tipo == "golpe":
            self.dizzy = min(1.0, self.dizzy + 0.6)
            self.squish = 0.8
            self._golpes.append(self.t)
            self._golpes = [g for g in self._golpes if self.t - g < 40]
            if len(self._golpes) >= 3:
                self.dizzy = 1.0
        elif tipo == "sorpresa":
            self.jump = 1.0

    @property
    def golpes_recientes(self) -> int:
        return len([g for g in self._golpes if self.t - g < 40])

    def aterrizar(self, fuerza: float) -> None:
        self.squish = max(self.squish, min(1.0, fuerza))

    def mirar(self, tx: float, ty: float) -> None:
        self.look[0] += (max(-1, min(1, tx)) - self.look[0]) * 0.18
        self.look[1] += (max(-1, min(1, ty)) - self.look[1]) * 0.18

    def avanzar(self) -> None:
        self.t += 1
        self.squish *= 0.78
        self.dizzy *= 0.93
        self.jump *= 0.82
        self.tilt_x *= 0.85
        objetivo = 1.0 if self.levantado else 0.0
        self.stretch += (objetivo - self.stretch) * 0.25
        if self.react and self.t >= self.react_fin:
            self.react = None
        self.blink = max(0, self.blink - 1)
        if self.t > self.next_blink:
            self.blink = self.blink_max
            self.next_blink = self.t + random.randint(40, 90)

    # --- color ----------------------------------------------------------------
    def color_cuerpo(self):
        a = self.agit
        col = _lerp(BASE, WARN, a / 0.5) if a < 0.5 else _lerp(WARN, DANGER, (a - 0.5) / 0.5)
        if self.enojado:
            col = _lerp(col, DANGER, 0.5)
        if self.react == "caricia":
            col = _lerp(col, BASE, 0.4)
        return col

    # --- fotograma ------------------------------------------------------------
    def frame(self) -> Image.Image:
        WK = self.WK
        img = Image.new("RGBA", (WK, WK), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        t = self.t
        from . import temas
        tema = temas.obtener(self.tema)
        col = self.color_cuerpo()
        if tema and tema.color:
            col = tema.color(col)
        agit = self.agit
        angry = self.enojado
        worry = 1.0 if angry else max(0.0, min(1.0, (agit - 0.35) / 0.6))
        happy = self.react in ("caricia", "feliz")
        mareo = self.dizzy > 0.28
        sorpresa = (self.levantado or self.react == "sorpresa") and not mareo
        dormido = self.dormido and not (happy or mareo or sorpresa)
        triste = self.triste and not happy and not mareo and not sorpresa

        # con disfraz el cuerpo baja y se achica un poco: deja lugar a sombreros, cuernos y cabello
        disfrazado = tema is not None or self.posicion_disfraz
        R = WK * (0.255 if disfrazado else 0.30)
        base_cy = WK * (0.62 if disfrazado else 0.56)
        shake = 0.0
        if angry:
            shake = math.sin(t * 2.0) * R * 0.03
        if agit > 0.65 and not dormido:
            shake = math.sin(t * 1.4) * (0.4 + agit) * R * 0.04
        if self.react == "golpe" or self.dizzy > 0.25:
            shake += math.sin(t * 2.6) * R * 0.06 * max(self.dizzy, 1 if self.react == "golpe" else 0)
        sway = math.sin(t * (0.12 if dormido else 0.3)) * R * 0.02
        if self.levantado:
            sway = math.sin(t * 0.45) * R * 0.05          # se balancea colgando
        up = self.jump * R * 0.25
        breathe = 1 + (0.06 if dormido else 0.045) * math.sin(t * (0.25 if dormido else 0.5))
        sq = self.squish * 0.32
        st = self.stretch * 0.16

        cx = WK / 2 + shake + sway + self.tilt_x * R * 0.15
        cy = base_cy - up
        rx = R * (1.02 + sq * 0.5 - st * 0.45)
        ry = R * (0.94 * breathe - sq * 0.45 + st)
        cy += sq * R * 0.28                                   # aplastado: baja al suelo
        if tema and tema.pose == "acostado":            # echado boca abajo, mirando el libro
            rx *= 1.28
            ry *= 0.7
            cy += R * 0.32
            self.look[1] += (0.75 - self.look[1]) * 0.3
        rad = min(rx, ry) * 0.82

        if not self.sin_sombra:
            sh = Image.new("RGBA", (WK, WK), (0, 0, 0, 0))
            lejos = 1 - min(1.0, up / (R * 0.4) + self.stretch * 0.6)
            sw = rx * (0.55 + 0.37 * lejos)
            base_y = base_cy + R * 0.94
            ImageDraw.Draw(sh).ellipse([WK / 2 - sw, base_y, WK / 2 + sw, base_y + R * 0.26],
                                       fill=(20, 20, 30, int(30 + 50 * lejos)))
            img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(WK * 0.02)))

        geo = temas.G(img, cx, cy, rx, ry, R, t, WK)
        if tema and tema.detras:
            tema.detras(geo)
        diadema = self.con_diadema and not (tema and tema.sin_diadema)
        if diadema:
            bw = max(1, int(R * 0.13))
            d.arc([cx - rx * 1.04, cy - ry * 1.04, cx + rx * 1.04, cy + ry * 1.04],
                  186, 354, fill=DIADEMA, width=bw)

        self._cuerpo_gradiente(img, cx, cy, rx, ry, rad, col)

        gl = Image.new("RGBA", (WK, WK), (0, 0, 0, 0))
        ImageDraw.Draw(gl).rounded_rectangle(
            [cx - rx * 0.8, cy - ry * 0.82, cx + rx * 0.8, cy - ry * 0.1],
            radius=rad * 0.8, fill=(255, 255, 255, 40))
        img.alpha_composite(gl.filter(ImageFilter.GaussianBlur(WK * 0.015)))
        d = ImageDraw.Draw(img)

        if diadema:
            self._diadema(d, cx, cy, rx, ry, R)

        if agit < 0.42 or happy or dormido:
            ch = Image.new("RGBA", (WK, WK), (0, 0, 0, 0))
            cd = ImageDraw.Draw(ch)
            alfa = 140 if happy else 90
            for s in (-1, 1):
                mx, my = cx + s * rx * 0.6, cy + ry * 0.24
                cd.ellipse([mx - R * 0.12, my - R * 0.08, mx + R * 0.12, my + R * 0.08],
                           fill=(214, 78, 92, alfa))
            img.alpha_composite(ch.filter(ImageFilter.GaussianBlur(WK * 0.012)))
            d = ImageDraw.Draw(img)

        if tema and tema.ojos == "dinero" and not (mareo or dormido or triste):
            blinkF = 1.0 if self.blink == 0 else 0.3
            temas.ojos_dinero(geo, blinkF)
            d = ImageDraw.Draw(img)
        else:
            self._ojos(d, cx, cy, rx, ry, R, agit, worry, angry, happy, mareo, triste, sorpresa, dormido)

        if angry:
            self._marca_enojo(d, cx, cy, rx, ry, R, t)
        if triste:
            self._lagrimas(d, cx, rx * 0.4, cy + ry * 0.04, R * 0.45, R, t)
        if self.levantado:
            self._piecitos(d, cx, cy, rx, ry, R, t, col)
        if tema and tema.delante:
            tema.delante(geo)

        return img.resize((self.tam, self.tam), Image.LANCZOS)

    # --- piezas -----------------------------------------------------------------
    def _cuerpo_gradiente(self, img, cx, cy, rx, ry, rad, col):
        x0, y0 = int(cx - rx), int(cy - ry)
        w, h = int(rx * 2), int(ry * 2)
        if w <= 0 or h <= 0:
            return
        top, bot = _light(col, 0.2), _dark(col, 0.24)
        grad = Image.new("RGB", (1, h))
        for y in range(h):
            grad.putpixel((0, y), _lerp(top, bot, y / max(1, h - 1)))
        grad = grad.resize((w, h))
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=int(rad), fill=255)
        img.paste(grad, (x0, y0), mask)

    def _diadema(self, d, cx, cy, rx, ry, R):
        for s in (-1, 1):
            ex, ey = cx + s * rx * 1.0, cy - ry * 0.02
            d.ellipse([ex - R * 0.17, ey - R * 0.3, ex + R * 0.17, ey + R * 0.3], fill=DIADEMA)
            d.ellipse([ex - R * 0.09, ey - R * 0.2, ex + R * 0.09, ey + R * 0.2],
                      outline=DIAD_HI, width=max(1, int(R * 0.03)))
            d.ellipse([ex - R * 0.07, ey - R * 0.19, ex, ey - R * 0.08], fill=DIAD_HI)
        p0 = (cx - rx * 0.9, cy + R * 0.18)
        p1 = (cx - rx * 0.92, cy + ry * 0.7)
        p2 = (cx - rx * 0.12, cy + ry * 0.52)
        pts = [((1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * p1[0] + u * u * p2[0],
                (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * p1[1] + u * u * p2[1])
               for u in [i / 14 for i in range(15)]]
        d.line(pts, fill=DIADEMA, width=max(1, int(R * 0.06)), joint="curve")
        d.ellipse([p2[0] - R * 0.11, p2[1] - R * 0.11, p2[0] + R * 0.11, p2[1] + R * 0.11],
                  fill=DIADEMA)
        d.ellipse([p2[0] - R * 0.05, p2[1] - R * 0.07, p2[0] + R * 0.02, p2[1]], fill=DIAD_HI)

    def _ojos(self, d, cx, cy, rx, ry, R, agit, worry, angry, happy, mareo, triste,
              sorpresa, dormido):
        ex, ey = rx * 0.4, cy + ry * 0.04
        ew = R * 0.15 * (1 + worry * 0.18)
        eh = R * 0.5 * (1 + worry * 0.22)
        if angry:
            eh *= 0.82
        if triste:
            ew, eh = R * 0.16, R * 0.42
        blinkF = 1.0
        if self.blink > 0 and not sorpresa:
            blinkF = max(0.08, 1 - math.sin((self.blink_max - self.blink) / self.blink_max * math.pi))
        eh *= blinkF
        lx, ly = self.look[0] * R * 0.1, self.look[1] * R * 0.1
        grosor = max(1, int(R * 0.08))

        for s in (-1, 1):
            ox, oy = cx + s * ex + lx, ey + ly

            if mareo:
                pts = []
                for a in [i * 0.3 for i in range(int(math.pi * 3.2 / 0.3))]:
                    r = R * 0.04 + a * R * 0.03
                    ang = a + self.t * 0.18 * s
                    pts.append((ox + math.cos(ang) * r, oy + math.sin(ang) * r))
                d.line(pts, fill=OJO, width=max(1, int(R * 0.07)), joint="curve")
                continue
            if happy:
                d.arc([ox - R * 0.19, oy - R * 0.05, ox + R * 0.19, oy + R * 0.33],
                      200, 340, fill=OJO, width=max(1, int(R * 0.1)))
                continue
            if dormido:
                d.arc([ox - R * 0.17, oy - R * 0.2, ox + R * 0.17, oy + R * 0.1],
                      20, 160, fill=OJO, width=grosor)
                continue
            if sorpresa:
                rr = R * 0.15
                d.ellipse([ox - rr, oy - rr * 1.25, ox + rr, oy + rr * 1.25], fill=OJO)
                d.ellipse([ox - rr * 0.5, oy - rr * 0.9, ox, oy - rr * 0.35], fill=(255, 255, 255, 230))
                d.arc([ox - rr * 1.1, oy - rr * 2.6, ox + rr * 1.1, oy - rr * 1.5],
                      200, 340, fill=OJO, width=grosor)
                continue

            tilt = -s * 0.12 if angry else (s * 0.1 if triste else s * (0.05 + worry * 0.42))
            dx = math.sin(tilt) * eh * 0.5
            top = (ox + dx, oy - eh / 2 + ew / 2)
            bot = (ox - dx, oy + eh / 2 - ew / 2)
            d.line([top, bot], fill=OJO, width=max(1, int(ew)))
            for p in (top, bot):
                d.ellipse([p[0] - ew / 2, p[1] - ew / 2, p[0] + ew / 2, p[1] + ew / 2], fill=OJO)
            if blinkF > 0.4:
                if triste:
                    d.ellipse([ox - ew * 0.46, oy - eh * 0.34, ox + ew * 0.24, oy + eh * 0.12],
                              fill=(220, 240, 255, 230))
                else:
                    d.ellipse([ox - ew * 0.34, oy - eh * 0.36, ox + ew * 0.1, oy - eh * 0.2],
                              fill=(255, 255, 255, 220))
            if blinkF > 0.3:
                if angry:
                    by = oy - eh * 0.66
                    outer = (ox + s * ew * 1.7, by - R * 0.06)
                    inner = (ox - s * ew * 0.6, by + R * 0.2)
                    d.line([outer, inner], fill=OJO, width=max(1, int(R * 0.12)))
                    for p in (outer, inner):
                        rr = R * 0.06
                        d.ellipse([p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr], fill=OJO)
                elif triste:
                    by = oy - eh * 0.72
                    d.line([(ox - s * ew * 0.5, by - R * 0.04), (ox + s * ew * 1.5, by + R * 0.16)],
                           fill=OJO, width=grosor)
                elif worry > 0.15:
                    by = oy - eh * 0.62 - R * 0.05
                    d.line([(ox - s * ew * 1.1, by - R * 0.02),
                            (ox + s * ew * 1.2, by + R * 0.09 * worry + R * 0.05)],
                           fill=OJO, width=grosor)

    def _piecitos(self, d, cx, cy, rx, ry, R, t, col):
        pie = _dark(col, 0.3)
        for s in (-1, 1):
            fase = math.sin(t * 0.6 + (0 if s < 0 else math.pi)) * R * 0.08
            px, py = cx + s * rx * 0.38, cy + ry * 0.98 + fase
            d.ellipse([px - R * 0.13, py - R * 0.07, px + R * 0.13, py + R * 0.12], fill=pie)

    def _lagrimas(self, d, cx, ex, ey, eh, R, t):
        LAG, HI = (150, 196, 228), (232, 246, 255)
        for s in (-1, 1):
            bx = cx + s * ex + s * R * 0.03
            by = ey + eh * 0.5 + R * 0.04
            self._gota(d, bx, by, R * 0.08, LAG + (235,), HI)
            cyc = (t * 0.1 + (0.0 if s < 0 else 0.5)) % 1.0
            self._gota(d, bx, by + R * 0.12 + cyc * R * 0.62, R * 0.09,
                       LAG + (max(0, int(230 * (1 - cyc))),), HI)

    @staticmethod
    def _gota(d, x, y, r, fill, hi):
        d.polygon([(x, y - r * 1.9), (x - r * 0.72, y - r * 0.2), (x + r * 0.72, y - r * 0.2)],
                  fill=fill)
        d.ellipse([x - r * 0.8, y - r * 0.4, x + r * 0.8, y + r], fill=fill)
        d.ellipse([x - r * 0.5, y - r * 0.2, x - r * 0.05, y + r * 0.25], fill=hi)

    @staticmethod
    def _marca_enojo(d, cx, cy, rx, ry, R, t):
        mx, mo = cx + rx * 0.5, cy - ry * 0.6
        pulso = 0.85 + 0.15 * math.sin(t * 0.5)
        Rr, r = R * 0.28 * pulso, R * 0.1 * pulso
        w = max(1, int(R * 0.05))
        for k in range(4):
            a = math.pi / 4 + k * math.pi / 2
            ux, uy = math.cos(a), math.sin(a)
            px, py = -uy, ux
            d.line([(mx + ux * r + px * r, mo + uy * r + py * r), (mx + ux * Rr, mo + uy * Rr),
                    (mx + ux * r - px * r, mo + uy * r - py * r)],
                   fill=DANGER, width=w, joint="curve")
