"""Mapa de calor de la operacion: cuando entran (y se vencen) los casos frente a cuantos lideres hay."""

from __future__ import annotations

from datetime import datetime, timedelta

DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _vacia():
    return [[0.0] * 24 for _ in range(7)]


def casos_por_franja(recs: list, semanas: int = 8, solo_vencidos: bool = False, tipo: str = "",
                     ahora: datetime | None = None) -> tuple[list, dict]:
    """(matriz 7x24 con el promedio semanal de casos registrados, {(dia, hora): {tipo: n}})."""
    from .casos import estado
    ahora = ahora or datetime.now()
    desde = ahora - timedelta(weeks=semanas)
    m = _vacia()
    por_tipo: dict = {}
    for r in recs:
        c = getattr(r, "caso", None) or {}
        if not c or c.get("seguimiento") or (tipo and c.get("tipo") != tipo):
            continue
        try:
            creado = datetime.fromisoformat(c["creado"])
        except (KeyError, ValueError):
            continue
        if creado < desde:
            continue
        if solo_vencidos:
            vencido = (c.get("cerrado") and not c.get("a_tiempo")) or (not c.get("cerrado") and estado(c, ahora)[0] == "vencido")
            if not vencido:
                continue
        d, h = creado.weekday(), creado.hour
        m[d][h] += 1
        t = por_tipo.setdefault((d, h), {})
        t[c.get("tipo", "—")] = t.get(c.get("tipo", "—"), 0) + 1
    return [[x / max(1, semanas) for x in fila] for fila in m], por_tipo


def cobertura(usuarios: list[dict], turnos: list[dict]) -> list:
    """Matriz 7x24: cuantos lideres trabajan en esa franja (por su jornada publicada y los turnos)."""
    from .casos import _franja, _hora
    m = _vacia()
    for u in usuarios:
        if u.get("perfil") != "supervisor":
            continue
        j = (u.get("avance") or {}).get("jornada") or {}
        dias = j.get("dias") or [0, 1, 2, 3, 4, 5, 6]
        for d in dias:
            propio = _franja(j.get("sabado", "")) if d == 5 else _franja(j.get("domingo", "")) if d == 6 else None
            ini, fin = propio or (_hora(j.get("inicio", ""), "08:30"), _hora(j.get("fin", ""), "17:30"))
            for h in range(24):
                if ini.hour <= h < (fin.hour + (1 if fin.minute else 0)):
                    m[d][h] += 1
    for t in turnos or []:
        ini, fin = _hora(t.get("desde", ""), "00:00"), _hora(t.get("hasta", ""), "23:59")
        for d in (t.get("dias") if t.get("dias") is not None else range(7)):
            for h in range(ini.hour, fin.hour + (1 if fin.minute else 0)):
                if 0 <= h < 24:
                    m[d][h] = max(m[d][h], 1) if m[d][h] == 0 else m[d][h]
    return m


def recomendaciones(casos: list, lideres: list, por_tipo: dict, tope: int = 3) -> list[dict]:
    """Franjas (horas seguidas del mismo dia) con mucha carga por lider. Cada una:
    {"dia", "desde", "hasta", "casos", "pct", "lideres", "tipo", "texto"}"""
    total = sum(sum(f) for f in casos) or 1
    celdas = []
    for d in range(7):
        for h in range(24):
            if casos[d][h] <= 0:
                continue
            carga = casos[d][h] / max(0.5, lideres[d][h])
            celdas.append((carga, d, h))
    if not celdas:
        return []
    promedio = sum(c for c, _, _ in celdas) / len(celdas)
    calientes = {(d, h) for c, d, h in celdas if c >= promedio * 1.5 and (lideres[d][h] <= 1)}
    bloques = []
    for d in range(7):
        h = 0
        while h < 24:
            if (d, h) in calientes:
                ini = h
                while h + 1 < 24 and (d, h + 1) in calientes:
                    h += 1
                bloques.append((d, ini, h + 1))
            h += 1
    out = []
    for d, ini, fin in bloques:
        n = sum(casos[d][x] for x in range(ini, fin))
        tipos: dict = {}
        for x in range(ini, fin):
            for t, k in (por_tipo.get((d, x)) or {}).items():
                tipos[t] = tipos.get(t, 0) + k
        tipo = max(tipos, key=tipos.get) if tipos else ""
        lid = int(min(lideres[d][x] for x in range(ini, fin)))
        pct = round(100 * n / total)
        out.append({"dia": d, "desde": f"{ini:02d}:00", "hasta": f"{fin:02d}:00", "casos": round(n, 1), "pct": pct,
                    "lideres": lid, "tipo": tipo,
                    "texto": f"{DIAS[d]} {ini:02d}–{fin:02d} h: llega el {pct}% de los casos"
                             + (f" (sobre todo {tipo})" if tipo else "")
                             + (" y no hay ningún líder" if lid == 0 else f" y solo hay {lid} líder")})
    return sorted(out, key=lambda x: -x["casos"])[:tope]
