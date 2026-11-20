"""
Motor de prioridad / criticidad.

Puntaje = criticidad del asunto (palabras clave configurables, peso 1..5)
        + dilacion (horas sin leer/atender, acelerada si el asunto es critico)
        + marca de importancia del cliente de correo.
"""

from __future__ import annotations

import unicodedata

from .models import Correo, PESO_PRIORIDAD, Recordatorio

UMBRALES = (("critica", 45), ("alta", 28), ("media", 12))


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return t.lower()


def peso_asunto(asunto: str, asuntos: dict) -> tuple[int, str]:
    a = normalizar(asunto)
    mejor, clave = 0, ""
    for palabra, peso in asuntos.items():
        if normalizar(palabra) and normalizar(palabra) in a and int(peso) > mejor:
            mejor, clave = int(peso), palabra
    return mejor, clave


def nivel(puntaje: float) -> str:
    for nombre, minimo in UMBRALES:
        if puntaje >= minimo:
            return nombre
    return "baja"


def evaluar_correo(c: Correo, asuntos: dict) -> Correo:
    peso, clave = peso_asunto(c.asunto, asuntos)
    horas = c.horas_espera
    factor = 1 + peso / 2
    dilacion = min(30.0, horas * factor * (1.0 if not c.leido else 0.4))
    puntaje = peso * 8 + dilacion + (12 if c.importante else 0)
    motivos = []
    if clave:
        motivos.append(f"asunto «{clave}»")
    if horas >= 1:
        motivos.append(f"{'sin leer' if not c.leido else 'sin atender'} hace {_horas(horas)}")
    if c.importante:
        motivos.append("marcado importante")
    c.puntaje = round(puntaje, 1)
    c.prioridad = nivel(puntaje)
    c.motivo = ", ".join(motivos)
    return c


def es_pendiente(c: Correo, asuntos: dict, atendidos: set) -> bool:
    if c.id in atendidos:
        return False
    peso, _ = peso_asunto(c.asunto, asuntos)
    return peso > 0 or (not c.leido and (c.importante or c.prioridad in ("critica", "alta")))


def ordenar_correos(correos: list[Correo]) -> list[Correo]:
    return sorted(correos, key=lambda c: (-c.puntaje, c.recibido))


def ordenar_recordatorios(recs: list[Recordatorio]) -> list[Recordatorio]:
    from datetime import datetime
    lejos = datetime.max

    def clave(r: Recordatorio):
        return (not r.pendiente, not r.vencido, -PESO_PRIORIDAD.get(r.prioridad, 1), r.dt or lejos)
    return sorted(recs, key=clave)


def _horas(h: float) -> str:
    if h < 24:
        return f"{int(h)} h"
    return f"{int(h // 24)} d {int(h % 24)} h"
