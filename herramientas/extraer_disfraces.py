"""Recorta disfraces de una lamina de Enaaps disfrazados (herramienta de desarrollo).

Uso:  python herramientas/extraer_disfraces.py lamina.png "Nombre1,Nombre2,..." carpeta_salida
Necesita numpy y scipy (no los usa la app). Los nombres van en el orden de las etiquetas,
de izquierda a derecha y de arriba abajo. Si un audifono queda tapado por el disfraz, agrega
su posicion en FORZADOS. Luego copia los PNG a enaap/assets/disfraces/<modulo>/ con su modulo.json.

Ubica cada Enaap por su etiqueta (pastilla oscura) y sus audifonos; quita fondo, cuerpo,
ojos, audifonos, microfono, sombra y decoraciones pequeñas; alinea con la plantilla 512."""
import sys, json
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as nd

ruta, nombres, salida = sys.argv[1], sys.argv[2].split(","), sys.argv[3]
im = np.asarray(Image.open(ruta).convert("RGB")).astype(float)
H, W, _ = im.shape
BG = np.median(np.concatenate([im[:5].reshape(-1, 3), im[-5:].reshape(-1, 3)]), axis=0)


def hsv(a):
    r, g, b = a[..., 0] / 255, a[..., 1] / 255, a[..., 2] / 255
    mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    d = mx - mn
    s = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0)
    h = np.zeros_like(mx)
    m = d > 1e-6
    rr = m & (mx == r); gg = m & (mx == g) & ~rr; bb = m & ~rr & ~gg
    h[rr] = (60 * ((g - b)[rr] / d[rr])) % 360
    h[gg] = 60 * ((b - r)[gg] / d[gg]) + 120
    h[bb] = 60 * ((r - g)[bb] / d[bb]) + 240
    return h, s, mx


h, s, v = hsv(im)
# 1) etiquetas: pastillas oscuras anchas
osc = (v < 0.3) & (s < 0.4)
lab, n = nd.label(osc)
pastillas = []
for k, sl in enumerate(nd.find_objects(lab), 1):
    ys, xs = sl
    hh, ww = ys.stop - ys.start, xs.stop - xs.start
    if 60 < ww < 420 and 22 < hh < 60 and (lab[sl] == k).mean() > 0.55:
        pastillas.append(((xs.start + xs.stop) / 2, ys.start, ys.stop))
pastillas.sort(key=lambda p: (round(p[1] / 80), p[0]))
print("etiquetas", len(pastillas))
assert len(pastillas) == len(nombres), (len(pastillas), len(nombres))
filas = sorted({round(p[1] / 80) for p in pastillas})
# detalles de cara por disfraz: (tipo, centro_u, centro_w, radio_u, radio_w)
DETALLES = {
    "Sanji": [("trazo", 0.42, -0.42, 0.3, 0.17)],
    "Roronoa Zoro": [("parche", 0.4, 0.0, 0.27, 0.42)],
    "Jinbe": [("tatuaje", 0.0, 0.0, 1.0, 0.9)],
}
L = 512
R0 = 0.255 * L
RX0, RY0 = R0 * 1.02, R0 * 0.94
CX0, CY0 = 0.5 * L, 0.62 * L
info = {}
for nombre, (px, ptop, pbot) in zip(nombres, pastillas):
    fila = round(ptop / 80)
    misma = sorted(p[0] for p in pastillas if round(p[1] / 80) == fila)
    i = misma.index(px)
    izq = (misma[i - 1] + px) / 2 if i > 0 else 0
    der = (misma[i + 1] + px) / 2 if i < len(misma) - 1 else W
    arriba = max([p[2] for p in pastillas if p[2] < ptop - 40], default=0)
    x0, x1, y0, y1 = int(izq), int(der), int(arriba) + 2, int(ptop) - 2
    t, th, ts, tv = im[y0:y1, x0:x1], h[y0:y1, x0:x1], s[y0:y1, x0:x1], v[y0:y1, x0:x1]
    alto, ancho = t.shape[:2]
    yy, xx = np.mgrid[0:alto, 0:ancho]
    # 2) audifonos: manchas oscuras azuladas a los lados
    aud = (th > 175) & (th < 255) & (tv < 0.5) & (ts > 0.12) & (ts < 0.75)
    la, na = nd.label(aud)
    comp = sorted(((a, k) for k, a in enumerate(nd.sum(aud, la, range(1, na + 1)), 1)), reverse=True)
    centros = [nd.center_of_mass(la == k) + (a, k) for a, k in comp[:8] if a > aud.size * 0.002]
    # cuerpo rosado (si se ve): su fila mas ancha da el ancho de referencia
    rosa0 = ((th > 320) | (th < 15)) & (ts > 0.08) & (ts < 0.5) & (tv > 0.6)
    lr, nr = nd.label(rosa0)
    ref = None
    if nr:
        tr = nd.sum(rosa0, lr, range(1, nr + 1))
        cuerpo0 = lr == (int(np.argmax(tr)) + 1)
        if cuerpo0.sum() > rosa0.size * 0.08:
            anchos = cuerpo0.sum(1)
            fila = int(np.argmax(anchos))
            xs_f = np.nonzero(cuerpo0[fila])[0]
            ref = ((xs_f.min() + xs_f.max()) / 2, (xs_f.max() - xs_f.min()) / 2, fila)
    if "--debug" in sys.argv:  # muestra las manchas candidatas a audifono
        print(nombre, "ancho", ancho, [(round(c[0]), round(c[1]), int(c[2])) for c in centros], "ref", ref)
    mejor, puntaje = None, 1e9
    for a_ in centros:
        for b_ in centros:
            sep = b_[1] - a_[1]
            if sep < ancho * 0.45 or sep > ancho * 0.95:
                continue
            ratio = max(a_[2], b_[2]) / max(1, min(a_[2], b_[2]))
            if ratio > 8 or abs(a_[0] - b_[0]) > alto * 0.1:
                continue
            mx = (a_[1] + b_[1]) / 2
            p = abs(a_[0] - b_[0]) * 2 - sep * 0.3 + abs(mx - (ref[0] if ref else ancho / 2)) * 2
            if p < puntaje:
                mejor, puntaje = (a_, b_), p
    FORZADOS = {"Gengar": (47, 266, 228), "Gardevoir": (42, 256, 230), "Snorlax": (52, 277, 228)}   # audifono tapado por el disfraz
    if nombre in FORZADOS:
        xl_, xr_, y_ = FORZADOS[nombre]
        mejor = ((y_, xl_, 0, -1), (y_, xr_, 0, -1))
    cl, cr = mejor
    cx_t, rx_t = (cl[1] + cr[1]) / 2, (cr[1] - cl[1]) / 2
    cup_y = (cl[0] + cr[0]) / 2
    ry_t = rx_t * 0.94 / 1.02
    cy_t = cup_y + 0.02 * ry_t
    # 3) mascaras
    dist = np.sqrt(((t - BG) ** 2).sum(-1))
    lb, _ = nd.label(dist < 20)
    bordes = set(np.unique(np.concatenate([lb[0], lb[-1], lb[:, 0], lb[:, -1]]))) - {0}
    fondo = np.isin(lb, list(bordes))
    elipse = ((xx - cx_t) / (rx_t * 1.0)) ** 2 + ((yy - cy_t) / (ry_t * 1.0)) ** 2
    rosa = ((th > 320) | (th < 15)) & (ts > 0.08) & (ts < 0.5) & (tv > 0.6)
    rosa_cuerpo = rosa & (elipse < 1.12)                   # rosado fuera del cuerpo = disfraz (lengua, etc.)
    aud = np.isin(la, [cl[3], cr[3]])
    aud = nd.binary_dilation(aud, iterations=2)
    disfraz = ~fondo & ~rosa_cuerpo & ~aud
    # ojos de Enaap y microfono (oscuros, en la cara)
    cara_ojos = (np.abs(xx - cx_t) < 0.72 * rx_t) & (yy > cup_y - 0.5 * rx_t) & (yy < cup_y + 0.32 * rx_t)
    micro = (xx > cx_t - 1.05 * rx_t) & (xx < cx_t + 0.35 * rx_t) & (yy > cup_y) & (yy < cup_y + 0.55 * rx_t)
    disfraz &= ~((cara_ojos | micro) & (tv < 0.42) & (elipse < 1.0))
    # sombra bajo el cuerpo
    disfraz &= ~((yy > cy_t + 0.7 * ry_t) & (ts < 0.12) & (tv > 0.6))
    if nombre.lower().startswith("jinbe"):
        # piel azul de pez: se deja como tono del cuerpo; se conservan los tatuajes amarillos
        piel = (elipse < 0.97) & ~((th > 25) & (th < 70) & (ts > 0.25))
        disfraz &= ~piel
    # quitar lineas finas (contorno del cuerpo) y restos pequeños
    abierto = nd.binary_opening(disfraz, iterations=2)
    disfraz &= nd.binary_dilation(abierto, iterations=2)
    ld, nn = nd.label(disfraz)
    tam = nd.sum(disfraz, ld, range(1, nn + 1))
    buenos = []
    for k_, sl_ in enumerate(nd.find_objects(ld), 1):
        if tam[k_ - 1] <= disfraz.size * 0.006:
            continue
        cyk, cxk = nd.center_of_mass(ld == k_)
        toca = sl_[1].start == 0 or sl_[1].stop >= ancho
        if toca and abs(cxk - cx_t) > 1.2 * rx_t:        # pedazo del dibujo vecino
            continue
        if tam[k_ - 1] < disfraz.size * 0.015 and abs(cxk - cx_t) > 1.05 * rx_t and cyk < cy_t:
            continue                                     # marquitas «!» o «zzz» de decoracion
        buenos.append(k_)
    disfraz = np.isin(ld, buenos)
    disfraz = nd.binary_closing(disfraz, iterations=1)
    # detalles sobre la cara que el filtro quita (u, w relativos al cuerpo: (x-cx)/rx, (y-audifono)/rx)
    u, w = (xx - cx_t) / rx_t, (yy - cup_y) / rx_t
    alfa_arr = disfraz.astype(float)
    for tipo, cu, cw, ru, rw in DETALLES.get(nombre, []):
        zona = ((u - cu) / ru) ** 2 + ((w - cw) / rw) ** 2 < 1
        if tipo == "trazo":            # trazos oscuros/no rosados (ceja, cicatriz)
            alfa_arr[zona & ~rosa_cuerpo & (tv < 0.75)] = 1
        elif tipo == "parche":         # parche opaco con borde suave (tapa el ojo de Enaap)
            d_ = np.sqrt(((u - cu) / ru) ** 2 + ((w - cw) / rw) ** 2)
            alfa_arr = np.maximum(alfa_arr, np.clip((1 - d_) / 0.25, 0, 1))
        elif tipo == "tatuaje":        # tatuajes amarillos sobre la piel
            alfa_arr[zona & (th > 25) & (th < 70) & (ts > 0.18) & (tv > 0.55)] = 1
    alfa = Image.fromarray((np.clip(alfa_arr, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7))
    rec = Image.fromarray(t.astype(np.uint8)).convert("RGBA")
    rec.putalpha(alfa)
    k = RX0 / rx_t
    rec = rec.resize((max(1, int(ancho * k)), max(1, int(alto * k))), Image.LANCZOS)
    lienzo = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    ox, oy = int(round(CX0 - cx_t * k)), int(round(CY0 - cy_t * k))
    a0, b0 = max(0, -ox), max(0, -oy)
    a1, b1 = min(rec.width, L - ox), min(rec.height, L - oy)
    lienzo.alpha_composite(rec, (ox + a0, oy + b0), (a0, b0, a1, b1))
    clave = nombre.lower().replace(" ", "_").replace(".", "")
    lienzo.save(f"{salida}/{clave}.png", optimize=True)
    info[nombre] = clave
    print(nombre, "rx", round(rx_t), "escala", round(k, 3))
json.dump(info, open(f"{salida}/_claves.json", "w"), ensure_ascii=False)
