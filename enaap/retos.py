"""
Retos semanales: el supervisor o ejecutivo elige uno para la semana; cada Enaap calcula su avance
y lo publica en la carpeta de red. Quien lo cumple aparece destacado en el Tablero y desbloquea
el disfraz «Campeón».

  <red>/AgenteEnaap/retos/<AAAA-Snn>.json  -> {"semana", "tipo", "titulo", "creado_por"}
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

RETOS = {
    "cero_vencidos": ("Cero vencidos el viernes", "Terminar la semana sin pendientes vencidos"),
    "meta_semana": ("Meta diaria toda la semana", "Cumplir la meta los 5 días hábiles"),
    "bandeja_cero": ("Bandeja en cero", "Dejar la bandeja sin correos por atender al menos un día"),
    "foco_5h": ("5 horas concentrado", "Sumar 5 horas en bloques de concentración"),
    "sin_respuesta_0": ("Nada esperando respuesta", "Cerrar la semana sin enviados sin respuesta"),
}
PREMIO = "campeon"


def semana_de(d: date) -> str:
    anio, semana, _ = d.isocalendar()
    return f"{anio}-S{semana:02d}"


def nuevo(tipo: str, de: str, hoy: date | None = None) -> dict:
    hoy = hoy or date.today()
    return {"semana": semana_de(hoy), "tipo": tipo, "titulo": RETOS[tipo][0], "creado_por": de,
            "creado": datetime.now().isoformat(timespec="minutes")}


def cierre(hoy_dt: datetime) -> bool:
    """El reto se decide el viernes desde las 16:00 (o el fin de semana)."""
    return hoy_dt.weekday() >= 5 or (hoy_dt.weekday() == 4 and hoy_dt.hour >= 16)


def progreso(tipo: str, nucleo, ahora: datetime | None = None) -> dict:
    """{valor, meta, cumplido (True/False/None si aun no se decide), texto}."""
    ahora = ahora or datetime.now()
    h = nucleo.historial
    lunes = ahora.date() - timedelta(days=ahora.weekday())
    dias = [lunes + timedelta(days=i) for i in range(5)]
    decide = cierre(ahora)
    if tipo == "cero_vencidos":
        vencidos = sum(1 for r in nucleo.recordatorios() if r.vencido)
        return {"valor": vencidos, "meta": 0, "cumplido": (vencidos == 0) if decide else None,
                "texto": "sin vencidos" if vencidos == 0 else f"{vencidos} vencido(s)"}
    if tipo == "meta_semana":
        hechos = sum(1 for d in dias if d <= ahora.date() and h.cumplido(d))
        hoy_ok = h.logros() >= h.meta
        if ahora.date() in dias and not h.cumplido(ahora.date()) and hoy_ok:
            hechos += 1
        return {"valor": hechos, "meta": 5, "cumplido": True if hechos >= 5 else (False if decide else None),
                "texto": f"{hechos}/5 días"}
    if tipo == "bandeja_cero":
        logrado = any(int(h.dias.get(d.isoformat(), {}).get("bandeja_cero", 0)) for d in dias)
        return {"valor": int(logrado), "meta": 1, "cumplido": True if logrado else (False if decide else None),
                "texto": "¡logrado!" if logrado else "aún no"}
    if tipo == "foco_5h":
        minutos = sum(int(h.dias.get(d.isoformat(), {}).get("foco_min", 0)) for d in dias)
        return {"valor": minutos, "meta": 300, "cumplido": True if minutos >= 300 else (False if decide else None),
                "texto": f"{minutos // 60} h {minutos % 60} min"}
    if tipo == "sin_respuesta_0":
        n = len(getattr(nucleo, "seguimientos", []))
        return {"valor": n, "meta": 0, "cumplido": (n == 0) if decide else None,
                "texto": "nada esperando" if n == 0 else f"{n} esperando respuesta"}
    return {"valor": 0, "meta": 0, "cumplido": None, "texto": ""}
