"""
Dias habiles con los feriados nacionales del Peru.

  * Fijos: 1 ene, 1 may, 7 jun, 29 jun, 23 jul, 28 y 29 jul, 6 ago, 30 ago, 8 oct, 1 nov,
    8 dic, 9 dic y 25 dic; moviles: Jueves y Viernes Santo.
  * Extra: dias no laborables de la institucion (Configuracion) y los que el supervisor deja en
    la carpeta de red (feriados.json: ["2026-12-24", {"fecha": "2026-12-31", "motivo": "…"}]).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

FIJOS = {(1, 1): "Año Nuevo", (5, 1): "Día del Trabajo", (6, 7): "Batalla de Arica y Día de la Bandera",
         (6, 29): "San Pedro y San Pablo", (7, 23): "Día de la Fuerza Aérea", (7, 28): "Fiestas Patrias",
         (7, 29): "Fiestas Patrias", (8, 6): "Batalla de Junín", (8, 30): "Santa Rosa de Lima",
         (10, 8): "Combate de Angamos", (11, 1): "Todos los Santos", (12, 8): "Inmaculada Concepción",
         (12, 9): "Batalla de Ayacucho", (12, 25): "Navidad"}

EXTRA: dict[str, str] = {}          # "AAAA-MM-DD" -> motivo (configuracion + carpeta de red)


def pascua(anio: int) -> date:
    """Domingo de Pascua (algoritmo anonimo gregoriano)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    mes = (h + l_ - 7 * m + 114) // 31
    dia = (h + l_ - 7 * m + 114) % 31 + 1
    return date(anio, mes, dia)


def _dia(d) -> date:
    return d.date() if isinstance(d, datetime) else d


def feriado(d) -> str:
    """Nombre del feriado o dia no laborable; "" si es un dia normal."""
    d = _dia(d)
    if (d.month, d.day) in FIJOS:
        return FIJOS[(d.month, d.day)]
    p = pascua(d.year)
    if d == p - timedelta(days=3):
        return "Jueves Santo"
    if d == p - timedelta(days=2):
        return "Viernes Santo"
    return EXTRA.get(d.isoformat(), "")


def es_habil(d) -> bool:
    d = _dia(d)
    return d.weekday() < 5 and not feriado(d)


def siguiente_habil(d, incluir: bool = False):
    """El siguiente dia habil (o el mismo si `incluir` y ya es habil). Conserva la hora si es datetime."""
    x = d if incluir else d + timedelta(days=1)
    while not es_habil(x):
        x += timedelta(days=1)
    return x


def sumar_habiles(d, n: int):
    x = d
    for _ in range(max(0, n)):
        x = siguiente_habil(x)
    return x


def habiles_entre(a, b) -> int:
    """Dias habiles transcurridos despues de `a` hasta `b` (incluido)."""
    a, b = _dia(a), _dia(b)
    n, x = 0, a
    while x < b:
        x += timedelta(days=1)
        if es_habil(x):
            n += 1
    return n


def poner_extra(config: list | None = None, red: list | None = None) -> None:
    """Carga los dias no laborables extra. Acepta "AAAA-MM-DD", "DD/MM/AAAA" o {"fecha", "motivo"}."""
    EXTRA.clear()
    for fuente, motivo in ((config or [], "no laborable"), (red or [], "no laborable (equipo)")):
        for x in fuente:
            f, m = (x.get("fecha", ""), x.get("motivo") or motivo) if isinstance(x, dict) else (str(x), motivo)
            f = f.strip()
            try:
                d = datetime.strptime(f, "%d/%m/%Y").date() if "/" in f else date.fromisoformat(f[:10])
            except ValueError:
                continue
            EXTRA[d.isoformat()] = m


def proximos(desde: date | None = None, dias: int = 45) -> list[tuple[date, str]]:
    desde = desde or date.today()
    return [(desde + timedelta(days=i), feriado(desde + timedelta(days=i))) for i in range(dias)
            if feriado(desde + timedelta(days=i))]
