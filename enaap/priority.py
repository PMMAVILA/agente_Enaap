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
    if c.clave:
        puntaje += 25
        motivos.insert(0, f"remitente clave «{c.clave}»")
    elif c.opcional_por:
        puntaje *= 0.5
        motivos.insert(0, f"opcional: {c.opcional_por}")
    elif c.rol in ("copia", "otro"):
        puntaje *= 0.6
        motivos.insert(0, "estás en copia" if c.rol == "copia" else "enviado a un grupo")
    if c.plazo and not c.compromiso and not c.opcional_por:     # el correo pide una fecha
        try:
            from datetime import date
            dias = (date.fromisoformat(c.plazo) - date.today()).days
        except ValueError:
            dias = 99
        if dias <= 3:
            puntaje += 15 if dias <= 1 else 8
            motivos.insert(0, f"pide «{c.plazo_frase}»")
    if c.exonerado:
        puntaje = min(puntaje, 5)
        motivos = [f"exonerado: {c.exonerado}"]
    c.puntaje = round(puntaje, 1)
    c.prioridad = nivel(puntaje)
    c.motivo = ", ".join(motivos)
    return c


def _relevante(c: Correo, asuntos: dict) -> bool:
    peso, _ = peso_asunto(c.asunto, asuntos)
    return peso > 0 or (not c.leido and (c.importante or c.prioridad in ("critica", "alta")))


def es_pendiente(c: Correo, asuntos: dict, atendidos: set, copia_opcional: bool = True) -> bool:
    """Pendiente = dirigido a mi (o sin datos de destinatarios), relevante, no atendido ni exonerado."""
    if c.id in atendidos:
        return False
    if c.compromiso or c.clave:                        # me comprometi, o lo envia alguien clave
        return True
    if c.exonerado or c.opcional_por:
        return False
    if copia_opcional and c.rol in ("copia", "otro"):
        return False
    return _relevante(c, asuntos)


def es_opcional(c: Correo, asuntos: dict, atendidos: set, copia_opcional: bool = True) -> bool:
    """En copia (o por una lista/grupo), o comunicados que no se quieren perder: secundarios."""
    if c.id in atendidos or c.exonerado or c.compromiso or c.clave:
        return False
    if c.opcional_por:
        return not c.leido or _relevante(c, asuntos)         # comunicados: mientras no los leas
    return copia_opcional and c.rol in ("copia", "otro") and _relevante(c, asuntos)


# ------------------------------------------------------------------ destinatarios y exoneraciones
import re as _re

_EMAIL = _re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")


def _partes(destinatarios: str) -> list[str]:
    """Outlook separa con «;» (y usa «Apellido, Nombre»); Thunderbird con «,» (nombres entre comillas)."""
    texto = destinatarios or ""
    if ";" in texto:
        return [p.strip() for p in texto.split(";") if p.strip()]
    if "@" not in texto:                       # Outlook con un solo destinatario: «Ávila Mendoza, Paola»
        return [texto.strip()] if texto.strip() else []
    return [p.strip() for p in _re.split(r',(?=(?:[^"]*"[^"]*")*[^"]*$)(?![^<]*>)', texto) if p.strip()]


def _me_nombran(destinatarios: str, mis_dirs: set, mis_nombres: list) -> bool:
    texto = (destinatarios or "").lower()
    if any(d in texto for d in mis_dirs):
        return True
    for parte in _partes(destinatarios):
        tokens = set(normalizar(_re.sub(r"<[^>]*>|[\"'(),]", " ", parte)).split())
        if any(n and n <= tokens for n in mis_nombres):        # «Ávila, Paola» o «Paola Ávila»
            return True
    return False


def _coincide(c: Correo, palabras: list, remitentes: list) -> str:
    asunto = normalizar(c.asunto)
    for p in palabras or []:
        if normalizar(p).strip() and normalizar(p).strip() in asunto:
            return f"asunto «{p.strip()}»"
    rem = (c.remitente or "").lower()
    for r in remitentes or []:
        r = r.strip().lower()
        if r and r in rem:
            return f"remitente «{r}»"
    return ""


def es_clave(remitente: str, claves: list) -> str:
    """Remitente clave por direccion, dominio (@gerencia.pe) o nombre («Juan Pérez»)."""
    rem = (remitente or "").lower()
    rem_n = normalizar(remitente)
    for k in claves or []:
        k = k.strip()
        if not k:
            continue
        if ("@" in k and k.lower() in rem) or ("@" not in k and normalizar(k) in rem_n):
            return k
    return ""


def clasificar(c: Correo, mis_dirs: set, mis_nombres: list, palabras: list, remitentes: list,
               opc_palabras: list | None = None, opc_remitentes: list | None = None,
               claves: list | None = None) -> Correo:
    """Fija c.rol (para / copia / otro / ""), c.exonerado, c.opcional_por y c.clave."""
    if mis_dirs or mis_nombres:
        if not (c.para or c.cc):
            c.rol = ""
        elif _me_nombran(c.para, mis_dirs, mis_nombres):
            c.rol = "para"
        elif _me_nombran(c.cc, mis_dirs, mis_nombres):
            c.rol = "copia"
        else:
            c.rol = "otro"                                     # lista de distribucion, grupo o CCO
    else:
        c.rol = ""
    c.clave = es_clave(c.remitente, claves)
    c.exonerado = "" if c.clave else _coincide(c, palabras, remitentes)
    c.opcional_por = "" if (c.exonerado or c.clave) else _coincide(c, opc_palabras, opc_remitentes)
    return c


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
