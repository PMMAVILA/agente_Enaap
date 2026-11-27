"""
Casos de atencion con plazo: el agente lo registra (tipo, titulo, plantilla) y lo deriva a su
lider (supervisor). El lider recibe un pop-up al llegar y cuando se acerca el vencimiento; si se
vence, se alerta al ejecutivo (jefe de los supervisores).

Tipos por defecto (editables; el supervisor/ejecutivo puede dejarlos para todo el equipo en la
carpeta de red, tipos_caso.json):
  Cancelación              dentro del mismo dia (hasta la hora de salida)
  NC                       en linea, maximo 2 horas
  OCC                      maximo 48 horas
  Escalamiento de visita   1 hora
"""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta

TIPOS_DEFECTO = [
    {"nombre": "Cancelación", "plazo": "fin_dia", "resultados": ["Ingresado", "Retenido"],
     "plantilla": "Cliente: {cliente}\nN° de caso: {numero}\nMotivo de la cancelación:\nProducto / servicio:\n"
                  "Fecha de solicitud: {fecha}\nObservaciones:"},
    {"nombre": "NC", "plazo": "2", "habiles": False, "resultados": ["Atendido", "Rechazado"],
     "plantilla": "Cliente: {cliente}\nN° de caso: {numero}\nMonto:\nMotivo de la nota de crédito:\n"
                  "Comprobante relacionado:\nObservaciones:"},
    {"nombre": "OCC", "plazo": "48", "habiles": False, "resultados": ["Atendido", "Rechazado"],
     "plantilla": "Cliente: {cliente}\nN° de caso: {numero}\nDetalle de la OCC:\nÁrea responsable:\nObservaciones:"},
    {"nombre": "Escalamiento de visita", "plazo": "1", "habiles": False, "resultados": ["Atendido", "Rechazado"],
     "plantilla": "Cliente: {cliente}\nN° de caso: {numero}\nDirección:\nTeléfono de contacto:\n"
                  "Motivo del escalamiento:\nFecha / franja de la visita:\nObservaciones:"},
]


RESULTADOS_DEFECTO = ["Atendido", "Rechazado"]

# Calendario de los plazos de casos: se trabaja de LUNES A DOMINGO (y los feriados tambien), con el
# horario de la jornada; el sabado y el domingo pueden tener otro horario. Todo configurable.
CALENDARIO = {"dias": [0, 1, 2, 3, 4, 5, 6], "feriados": True, "sabado": "", "domingo": ""}


def configurar(dias: list | None = None, feriados: bool = True, sabado: str = "", domingo: str = "") -> None:
    """dias: 0=lunes … 6=domingo. feriados: True = los feriados tambien son dias de trabajo.
    sabado / domingo: «HH:MM-HH:MM» o "" (= el mismo horario de la jornada)."""
    CALENDARIO.update(dias=sorted(set(dias)) if dias else [0, 1, 2, 3, 4, 5, 6], feriados=bool(feriados),
                      sabado=sabado or "", domingo=domingo or "")


def es_dia_habil(d) -> bool:
    """Dia de trabajo para los plazos de casos (por defecto todos los dias, feriados incluidos)."""
    from .feriados import feriado
    d = d.date() if isinstance(d, datetime) else d
    return d.weekday() in CALENDARIO["dias"] and (CALENDARIO["feriados"] or not feriado(d))


def _franja(txt: str) -> tuple[time, time] | None:
    m = re.match(r"\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*$", txt or "")
    return (_hora(m.group(1), "08:30"), _hora(m.group(2), "17:30")) if m else None


def horario_del_dia(d, jornada_inicio: str, jornada_fin: str) -> tuple[time, time]:
    d = d.date() if isinstance(d, datetime) else d
    propio = _franja(CALENDARIO["sabado"]) if d.weekday() == 5 else \
        _franja(CALENDARIO["domingo"]) if d.weekday() == 6 else None
    return propio or (_hora(jornada_inicio, "08:30"), _hora(jornada_fin, "17:30"))


def sumar_dias_habiles(desde: datetime, n: int) -> datetime:
    x = desde
    for _ in range(max(0, n)):
        x += timedelta(days=1)
        while not es_dia_habil(x):
            x += timedelta(days=1)
    return x


def resultados(tipo: dict | None, nombre_tipo: str = "") -> list[str]:
    """Respuestas posibles al cerrar un caso de ese tipo (Cancelación: Ingresado / Retenido)."""
    r = [x.strip() for x in ((tipo or {}).get("resultados") or []) if str(x).strip()]
    if r:
        return r
    base = next((t for t in TIPOS_DEFECTO if t["nombre"].lower() == (nombre_tipo or (tipo or {}).get("nombre", "")).lower()), None)
    return list(base["resultados"]) if base else list(RESULTADOS_DEFECTO)


def _hora(txt: str, defecto: str) -> time:
    try:
        h, m = (int(x) for x in (txt or defecto).split(":")[:2])
        return time(h, m)
    except ValueError:
        h, m = (int(x) for x in defecto.split(":"))
        return time(h, m)


def plazo_texto(tipo: dict) -> str:
    p = str(tipo.get("plazo", "")).strip()
    if p == "fin_dia":
        return "dentro del mismo día"
    try:
        h = float(p)
    except ValueError:
        return p
    hab = habiles(tipo)
    if hab and h >= 24 and h % 24 == 0:
        return f"{int(h // 24)} día{'s' if h != 24 else ''} hábil{'es' if h != 24 else ''}"
    txt = f"{int(round(h * 60))} min" if h < 1 else f"{int(h) if h == int(h) else h} hora{'s' if h != 1 else ''}"
    return txt + ((" hábil" if h == 1 else " hábiles") if hab else "")


def habiles(tipo: dict | None) -> bool:
    """¿El plazo cuenta solo horario laboral? (tipos guardados antes: lo que diga el tipo por defecto)."""
    if tipo and "habiles" in tipo:
        return bool(tipo["habiles"])
    base = next((t for t in TIPOS_DEFECTO if t["nombre"].lower() == (tipo or {}).get("nombre", "").lower()), None)
    return bool(base and base.get("habiles"))


def sumar_horas_laborales(desde: datetime, horas: float, jornada_inicio: str = "08:30",
                          jornada_fin: str = "17:30") -> datetime:
    """`horas` de trabajo contadas solo dentro del horario, en dias habiles (lunes a sabado, sin feriados)."""
    resto = timedelta(hours=horas)
    actual = desde
    for _ in range(400):
        d = actual.date()
        ini_t, fin_t = horario_del_dia(d, jornada_inicio, jornada_fin)
        inicio, fin = datetime.combine(d, ini_t), datetime.combine(d, fin_t)
        if not es_dia_habil(d) or actual >= fin:
            actual = datetime.combine(d + timedelta(days=1), time(0, 0))
            continue
        if actual < inicio:
            actual = inicio
        disponible = fin - actual
        if resto <= disponible:
            return actual + resto
        resto -= disponible
        actual = datetime.combine(d + timedelta(days=1), time(0, 0))
    return actual


def vencimiento(tipo: dict, creado: datetime, jornada_fin: str = "17:30", jornada_inicio: str = "08:30") -> datetime:
    """Momento en que vence un caso de ese tipo creado en `creado`."""
    p = str(tipo.get("plazo", "")).strip()
    if p == "fin_dia":
        fin = datetime.combine(creado.date(), horario_del_dia(creado, jornada_inicio, jornada_fin)[1])
        return fin if fin > creado + timedelta(minutes=30) else datetime.combine(creado.date(), time(23, 59))
    try:
        horas = float(p)
    except ValueError:
        horas = 24
    horas = max(0.05, horas)
    if habiles(tipo):
        if horas >= 24 and horas % 24 == 0:              # «48 horas» = 2 dias habiles, a la misma hora
            inicio = sumar_horas_laborales(creado, 0, jornada_inicio, jornada_fin)   # si llega fuera de horario
            return sumar_dias_habiles(inicio, int(horas // 24))
        return sumar_horas_laborales(creado, horas, jornada_inicio, jornada_fin)
    return creado + timedelta(hours=horas)


def umbral_aviso(caso: dict) -> timedelta:
    """Cuanto antes del vencimiento avisar: el 25 % del plazo (entre 10 min y 12 h)."""
    try:
        total = datetime.fromisoformat(caso["vence"]) - datetime.fromisoformat(caso["creado"])
    except (KeyError, ValueError):
        total = timedelta(hours=2)
    return min(timedelta(hours=12), max(timedelta(minutes=10), total * 0.25))


def estado(caso: dict, ahora: datetime | None = None) -> tuple[str, timedelta]:
    """("verde" | "ambar" | "rojo" | "vencido" | "cerrado", tiempo restante)."""
    ahora = ahora or datetime.now()
    if caso.get("cerrado"):
        return "cerrado", timedelta(0)
    try:
        vence = datetime.fromisoformat(caso["vence"])
    except (KeyError, ValueError):
        return "verde", timedelta(0)
    resta = vence - ahora
    if resta <= timedelta(0):
        return "vencido", resta
    if resta <= umbral_aviso(caso):
        return "rojo", resta
    if resta <= umbral_aviso(caso) * 2:
        return "ambar", resta
    return "verde", resta


def texto_restante(resta: timedelta) -> str:
    s = int(resta.total_seconds())
    futuro = s > 0
    s = abs(s)
    if s < 3600:
        t = f"{max(1, s // 60)} min"
    elif s < 48 * 3600:
        h, m = s // 3600, (s % 3600) // 60
        t = f"{h} h" + (f" {m:02d} min" if m and h < 10 else "")
    else:
        t = f"{s // 86400} d {(s % 86400) // 3600} h"
    return f"vence en {t}" if futuro else f"venció hace {t}"


EMOJI = {"verde": "🟢", "ambar": "🟡", "rojo": "🔴", "vencido": "⛔", "cerrado": "✔"}


def completar_plantilla(texto: str, cliente: str = "", numero: str = "", ahora: datetime | None = None) -> str:
    ahora = ahora or datetime.now()
    campos = {"cliente": cliente, "numero": numero, "fecha": f"{ahora:%d/%m/%Y %H:%M}"}
    return re.sub(r"\{(\w+)\}", lambda m: campos.get(m.group(1), m.group(0)), texto or "")


def detectar_numero(texto: str) -> str:
    """N° de caso / ticket en un texto: «Caso 123456», «Ticket #4521», «CAS-0012», «SR 99881»."""
    m = re.search(r"\b(?:caso|ticket|incidencia|requerimiento|reclamo|sr|cas|inc|req)\s*(?:n[°º.o]?|nro\.?|#|-)?\s*"
                  r"([A-Z]{0,4}-?\d{3,12})\b", texto or "", re.I)
    return m.group(1).upper() if m else ""


def resumen(por_usuario: dict, ahora: datetime | None = None, desde: datetime | None = None) -> dict:
    """por_usuario: {usuario: [Recordatorio]}. Solo cuenta el caso real (no el seguimiento del agente).
    {"abiertos", "por_vencer", "vencidos", "sin_tomar", "cerrados", "a_tiempo", "pct_a_tiempo",
     "por_persona": {usuario: {...}}, "vencidos_lista": [rec]}"""
    ahora = ahora or datetime.now()
    out = {"abiertos": 0, "por_vencer": 0, "vencidos": 0, "sin_tomar": 0, "cerrados": 0, "a_tiempo": 0,
           "por_persona": {}, "vencidos_lista": [], "por_tipo": {}}
    vistos = set()
    for usuario, recs in por_usuario.items():
        for r in recs:
            c = getattr(r, "caso", None) or {}
            if not c or c.get("seguimiento") or r.id in vistos or r.estado == "reasignado":
                continue
            vistos.add(r.id)
            p = out["por_persona"].setdefault(usuario, {"abiertos": 0, "por_vencer": 0, "vencidos": 0, "sin_tomar": 0})
            t = out["por_tipo"].setdefault(c.get("tipo", "—"), {"abiertos": 0, "vencidos": 0, "cerrados": 0, "a_tiempo": 0,
                                                              "resultados": {}})
            if c.get("cerrado"):
                if desde and c["cerrado"] < desde.isoformat():
                    continue
                out["cerrados"] += 1
                t["cerrados"] += 1
                if c.get("resultado"):
                    t["resultados"][c["resultado"]] = t["resultados"].get(c["resultado"], 0) + 1
                if c.get("a_tiempo"):
                    out["a_tiempo"] += 1
                    t["a_tiempo"] += 1
                continue
            if not r.pendiente:
                continue
            e, _ = estado(c, ahora)
            out["abiertos"] += 1
            p["abiertos"] += 1
            t["abiertos"] += 1
            if not c.get("tomado"):
                out["sin_tomar"] += 1
                p["sin_tomar"] += 1
            if e == "vencido":
                out["vencidos"] += 1
                p["vencidos"] += 1
                t["vencidos"] += 1
                out["vencidos_lista"].append(r)
            elif e == "rojo":
                out["por_vencer"] += 1
                p["por_vencer"] += 1
    out["pct_a_tiempo"] = round(100 * out["a_tiempo"] / out["cerrados"]) if out["cerrados"] else None
    return out


# --------------------------------------------------------------------------- reincidencia y rellamada
def registrar_alerta(caso: dict, nivel: str, ahora: datetime | None = None) -> dict:
    """Anota la alerta en el historial del caso (maximo 60) y el dia en `dias_alerta`."""
    ahora = ahora or datetime.now()
    alertas = list(caso.get("alertas") or [])[-59:] + [{"fecha": ahora.isoformat(timespec="minutes"), "nivel": nivel}]
    dias = sorted(set(caso.get("dias_alerta") or []) | {ahora.date().isoformat()})
    return dict(caso, alertas=alertas, dias_alerta=dias[-30:])


def dias_seguidos(caso: dict, hoy=None) -> int:
    """Cuantos dias habiles seguidos (terminando hoy) tuvo alertas el caso."""
    from datetime import date
    hoy = hoy or date.today()
    dias = {date.fromisoformat(d) for d in caso.get("dias_alerta") or []}
    if hoy not in dias:
        return 0
    n, d = 0, hoy
    while d in dias or (not es_dia_habil(d) and n):
        if d in dias:
            n += 1
        d -= timedelta(days=1)
        if (hoy - d).days > 40:
            break
    return n


def _norm(t: str) -> str:
    from .priority import normalizar
    return " ".join(normalizar(t or "").split())


def rellamadas(nuevo: dict, previos: list, dias: int = 3, ahora: datetime | None = None) -> list:
    """Casos anteriores (Recordatorio) del mismo N° de caso o del mismo cliente en los ultimos `dias`."""
    ahora = ahora or datetime.now()
    limite = (ahora - timedelta(days=dias)).isoformat()
    num, cli = _norm(nuevo.get("numero")), _norm(nuevo.get("cliente"))
    out = []
    for r in previos:
        c = getattr(r, "caso", None) or {}
        if not c or c.get("creado", "") < limite:
            continue
        if (num and _norm(c.get("numero")) == num) or (cli and len(cli) >= 4 and _norm(c.get("cliente")) == cli):
            out.append(r)
    return out


# --------------------------------------------------------------------------- motivos y respuesta al cliente
MOTIVOS_DEFECTO = {
    "Rechazado": ["Fuera de política", "Faltan documentos", "Información incorrecta", "No corresponde / duplicado",
                  "Otro"],
    "Retenido": ["Descuento ofrecido", "Cambio de plan", "Solución técnica", "Mejora de condiciones", "Otro"],
    "Ingresado": ["Precio", "Mala experiencia / servicio", "Mudanza", "Se va a la competencia", "Otro"],
}
RESPUESTAS_DEFECTO = {
    "Atendido": "Estimado(a) {cliente}:\n\nLe informamos que su solicitud {tipo} (N° {numero}) fue ATENDIDA.\n"
                "{nota}\n\nQuedamos atentos a cualquier consulta.\n\nSaludos cordiales,\n{mi_nombre}",
    "Rechazado": "Estimado(a) {cliente}:\n\nLamentamos informarle que su solicitud {tipo} (N° {numero}) no pudo ser "
                 "atendida. Motivo: {motivo}.\n{nota}\n\nQuedamos atentos para orientarle.\n\nSaludos cordiales,\n{mi_nombre}",
    "Retenido": "Estimado(a) {cliente}:\n\nGracias por continuar con nosotros. Le confirmamos lo acordado: {motivo}.\n"
                "{nota}\n\nSaludos cordiales,\n{mi_nombre}",
    "Ingresado": "Estimado(a) {cliente}:\n\nLe confirmamos que su solicitud de cancelación (N° {numero}) fue INGRESADA.\n"
                 "{nota}\n\nSaludos cordiales,\n{mi_nombre}",
}


def motivos(tipo: dict | None, resultado: str) -> list[str]:
    """Motivos para elegir con ese resultado ([] = no se pide motivo, p. ej. Atendido)."""
    propios = ((tipo or {}).get("motivos") or {}).get(resultado)
    if propios is not None:
        return [m for m in propios if str(m).strip()]
    return list(MOTIVOS_DEFECTO.get(resultado, []))


def respuesta_cliente(tipo: dict | None, caso: dict, resultado: str, motivo: str = "", nota: str = "",
                      mi_nombre: str = "") -> str:
    plantilla = ((tipo or {}).get("respuestas") or {}).get(resultado) or RESPUESTAS_DEFECTO.get(resultado) or \
        RESPUESTAS_DEFECTO["Atendido"]
    campos = {"cliente": caso.get("cliente") or "cliente", "numero": caso.get("numero") or "—",
              "tipo": caso.get("tipo", ""), "resultado": resultado, "motivo": motivo or "—", "nota": nota.strip(),
              "mi_nombre": mi_nombre}
    texto = re.sub(r"\{(\w+)\}", lambda m: campos.get(m.group(1), m.group(0)), plantilla)
    return re.sub(r"\n{3,}", "\n\n", texto).strip()


# --------------------------------------------------------------------------- promesa al cliente
def estado_promesa(caso: dict, ahora: datetime | None = None) -> str:
    """"" | "pronto" (≤ 30 min) | "ahora" | "incumplida" | "cumplida"."""
    ahora = ahora or datetime.now()
    p = caso.get("promesa")
    if not p:
        return ""
    try:
        cuando = datetime.fromisoformat(p)
    except ValueError:
        return ""
    if caso.get("promesa_cumplida") or (caso.get("cerrado") and caso["cerrado"] <= p):
        return "cumplida"
    if ahora >= cuando + timedelta(minutes=15):
        return "incumplida"
    if ahora >= cuando:
        return "ahora"
    if ahora >= cuando - timedelta(minutes=30):
        return "pronto"
    return ""


# --------------------------------------------------------------------------- lider de turno y cobertura
def en_horario(jornada: dict | None, ahora: datetime) -> bool:
    """¿El lider esta en su jornada (y fuera del almuerzo)? Sin datos: si."""
    if not jornada:
        return True
    if not es_dia_habil(ahora):
        return False
    propio = _franja(jornada.get("sabado", "")) if ahora.weekday() == 5 else \
        _franja(jornada.get("domingo", "")) if ahora.weekday() == 6 else None
    ini, fin = propio or (_hora(jornada.get("inicio", ""), "08:30"), _hora(jornada.get("fin", ""), "17:30"))
    if not (ini <= ahora.time() < fin):
        return False
    try:
        a = datetime.combine(ahora.date(), _hora(jornada.get("almuerzo", ""), "13:00"))
        if a <= ahora < a + timedelta(minutes=int(jornada.get("almuerzo_min") or 0)):
            return False
    except (TypeError, ValueError):
        pass
    return True


def de_turno(turnos: list[dict], ahora: datetime) -> dict | None:
    """El turno de guardia vigente: [{"usuario", "nombre", "dias": [0..6], "desde": "HH:MM", "hasta": "HH:MM"}]."""
    for t in turnos or []:
        dias = t.get("dias")
        if dias is not None and ahora.weekday() not in dias:
            continue
        d, h = _hora(t.get("desde", ""), "00:00"), _hora(t.get("hasta", ""), "23:59")
        dentro = d <= ahora.time() < h if d <= h else (ahora.time() >= d or ahora.time() < h)
        if dentro and t.get("usuario"):
            return t
    return None


def disponible(u: dict, ahora: datetime, en_linea_min: int = 15) -> bool:
    """Lider que puede recibir un caso: no ausente, conectado hace poco y en su horario."""
    av = u.get("avance") or {}
    if av.get("ausente_activa"):
        return False
    try:
        ultima = datetime.fromisoformat(u.get("ultima_conexion", ""))
        if ahora - ultima > timedelta(minutes=en_linea_min):
            return False
    except ValueError:
        return False
    return en_horario(av.get("jornada"), ahora)


def minutos_para_tomar(caso: dict, cobertura_min: int = 15) -> float:
    """Cuanto se espera a que el lider lo tome antes de pasarlo a otro: el menor entre la
    configuracion y el 25 % del plazo (minimo 5 min)."""
    try:
        total = (datetime.fromisoformat(caso["vence"]) - datetime.fromisoformat(caso["creado"])).total_seconds() / 60
    except (KeyError, ValueError):
        total = 120
    return max(5.0, min(float(cobertura_min), total * 0.25))


# --------------------------------------------------------------------------- metricas de lideres y retencion
def _min(a: str | None, b: str | None) -> float | None:
    try:
        return max(0.0, (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 60)
    except (TypeError, ValueError):
        return None


def metricas(recs: list) -> dict:
    """{"lideres": {nombre: {...}}, "agentes": {...}, "retencion": {...}, "motivos": {(tipo, resultado): {motivo: n}}}"""
    lideres: dict = {}
    agentes: dict = {}
    motivos_c: dict = {}
    for r in recs:
        c = getattr(r, "caso", None) or {}
        if not c or c.get("seguimiento"):
            continue
        lid = c.get("lider_nombre") or c.get("lider") or "—"
        ag = c.get("creado_por_nombre") or "—"
        L = lideres.setdefault(lid, {"casos": 0, "tomados": 0, "min_tomar": [], "vencidos": 0, "cerrados": 0,
                                     "a_tiempo": 0, "retenidos": 0, "ingresados": 0})
        A = agentes.setdefault(ag, {"casos": 0, "retenidos": 0, "ingresados": 0})
        L["casos"] += 1
        A["casos"] += 1
        if c.get("tomado") and c.get("lider") != c.get("creado_por"):
            L["tomados"] += 1
            m = _min(c.get("creado"), c.get("tomado"))
            if m is not None:
                L["min_tomar"].append(m)
        e = estado(c)[0]
        if e == "vencido":
            L["vencidos"] += 1
        if c.get("cerrado"):
            L["cerrados"] += 1
            if c.get("a_tiempo"):
                L["a_tiempo"] += 1
        res = c.get("resultado", "")
        if c.get("tipo", "").lower().startswith("cancel") and res in ("Retenido", "Ingresado"):
            k = "retenidos" if res == "Retenido" else "ingresados"
            L[k] += 1
            A[k] += 1
        if res and c.get("motivo"):
            d = motivos_c.setdefault((c.get("tipo", ""), res), {})
            d[c["motivo"]] = d.get(c["motivo"], 0) + 1
    for L in lideres.values():
        xs = sorted(L.pop("min_tomar"))
        L["mediana_tomar"] = round(xs[len(xs) // 2]) if xs else None
        L["promedio_tomar"] = round(sum(xs) / len(xs)) if xs else None
    for d in list(lideres.values()) + list(agentes.values()):
        tot = d["retenidos"] + d["ingresados"]
        d["pct_retencion"] = round(100 * d["retenidos"] / tot) if tot else None
    ret = sum(d["retenidos"] for d in agentes.values())
    ing = sum(d["ingresados"] for d in agentes.values())
    return {"lideres": lideres, "agentes": agentes, "motivos": motivos_c,
            "retencion": {"retenidos": ret, "ingresados": ing, "pct": round(100 * ret / (ret + ing)) if ret + ing else None}}


PISTAS_TIPO = {"Cancelación": ("cancelacion", "cancelar", "dar de baja", "baja del servicio", "baja de linea", "anular"),
               "NC": ("nota de credito", " nc ", "nc:", "reembolso", "devolucion", "cobro doble", "ajuste de saldo"),
               "OCC": ("occ", "orden de cambio", "reclamo"),
               "Escalamiento de visita": ("visita", "tecnico", "instalacion", "no llego", "reprogramar")}


def adivinar_tipo(texto: str, tipos: list[dict]) -> int:
    """Indice del tipo de caso que mejor encaja con el texto (0 si no hay pistas)."""
    from .priority import normalizar
    t = " " + normalizar(texto or "")[:3000] + " "
    mejor, puntos = 0, 0
    for i, tp in enumerate(tipos):
        pistas = PISTAS_TIPO.get(tp.get("nombre", ""), ()) + (normalizar(tp.get("nombre", "")),)
        p = sum(t.count(x) for x in pistas if x.strip())
        if p > puntos:
            mejor, puntos = i, p
    return mejor
