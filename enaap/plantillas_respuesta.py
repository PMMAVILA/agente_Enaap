"""
Plantillas de respuesta: textos frecuentes con campos que se completan solos.

  {nombre}     nombre de quien escribio el correo (o «»)
  {asunto}     asunto del correo
  {fecha}      fecha de hoy (dd/mm/aaaa)
  {manana}     fecha de mañana
  {mi_nombre}  tu nombre

Se guardan en <datos>/plantillas_respuesta.json; se editan en Ctrl+K → «Plantillas de respuesta».
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

DEFECTO = [
    {"nombre": "Recibido, lo reviso hoy",
     "texto": "Hola {nombre},\n\nRecibido, gracias. Lo reviso hoy y te respondo a la brevedad.\n\nSaludos,\n{mi_nombre}"},
    {"nombre": "Pedir plazo",
     "texto": "Hola {nombre},\n\nGracias por tu correo. Necesito un poco más de tiempo para atenderlo; "
              "¿te parece si te respondo el {manana}?\n\nSaludos,\n{mi_nombre}"},
    {"nombre": "Conformidad",
     "texto": "Hola {nombre},\n\nDoy conformidad a lo indicado en «{asunto}».\n\nSaludos,\n{mi_nombre}"},
    {"nombre": "Derivado",
     "texto": "Hola {nombre},\n\nHe derivado tu solicitud al área correspondiente; te mantendré informado.\n\n"
              "Saludos,\n{mi_nombre}"},
]
RAPIDAS = ("Recibido, lo reviso hoy", "Pedir plazo")      # las que aparecen como botones en el globo


def nombre_de(remitente: str) -> str:
    """«Juan Pérez <juan@x.pe>» -> «Juan»; «juan.perez@x.pe» -> «Juan»."""
    txt = re.sub(r"<[^>]*>", "", remitente or "").strip(' "\'')
    if not txt or "@" in txt:
        txt = (remitente or "").split("@")[0].strip("<> ").replace(".", " ").replace("_", " ")
    primero = txt.split()[0] if txt.split() else ""
    return primero[:1].upper() + primero[1:].lower() if primero.isupper() or primero.islower() else primero


def completar(texto: str, correo=None, mi_nombre: str = "", hoy: date | None = None) -> str:
    hoy = hoy or date.today()
    from .feriados import siguiente_habil
    manana = siguiente_habil(hoy)                                                   # el viernes: el lunes
    campos = {"nombre": nombre_de(getattr(correo, "remitente", "")) if correo else "",
              "asunto": getattr(correo, "asunto", "") if correo else "",
              "fecha": f"{hoy:%d/%m/%Y}", "manana": f"{manana:%d/%m/%Y}", "mi_nombre": mi_nombre}
    out = re.sub(r"\{(\w+)\}", lambda m: campos.get(m.group(1), m.group(0)), texto)
    return re.sub(r"Hola ,", "Hola,", out)


class Plantillas:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            self.items = [d for d in datos if d.get("nombre") and d.get("texto")]
        except (OSError, ValueError):
            self.items = [dict(d) for d in DEFECTO]

    def guardar(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")

    def buscar(self, nombre: str) -> dict | None:
        return next((p for p in self.items if p["nombre"].lower() == nombre.lower()), None)


# --------------------------------------------------------------------------- plantilla sugerida
TIPOS_CORREO = [
    ("convocatoria", ("convocatoria", "invitacion", "reunion", "capacitacion", "taller", "sesion", "citacion")),
    ("conformidad", ("conformidad", "visto bueno", "aprobacion", "aprobar", "validar", "validacion", "v°b°", "vb")),
    ("solicitud", ("solicitud", "solicito", "requerimiento", "se requiere", "pedido", "necesito", "requiero")),
    ("consulta", ("consulta", "pregunta", "duda", "podrias indicar", "me indicas", "informacion sobre")),
    ("reclamo", ("reclamo", "queja", "incumplimiento", "malestar", "observacion", "observado")),
    ("plazo", ("plazo", "a mas tardar", "fecha limite", "urgente", "vence")),
    ("agradecimiento", ("gracias", "agradezco", "agradecimiento")),
]
# palabras de la plantilla (nombre o texto) que encajan con cada tipo de correo
AFINIDAD = {"convocatoria": ("asistencia", "confirmo", "asistire", "convocatoria", "reunion"),
            "conformidad": ("conformidad", "apruebo", "visto bueno"),
            "solicitud": ("derivado", "recibido", "reviso", "atendere", "solicitud"),
            "consulta": ("recibido", "reviso", "consulta", "respondo"),
            "reclamo": ("disculpa", "lamento", "revisare", "recibido"),
            "plazo": ("plazo", "tiempo", "recibido"),
            "agradecimiento": ("gracias", "agradezco")}


def tipo_de(correo) -> str:
    from .priority import normalizar
    asunto = normalizar(getattr(correo, "asunto", ""))
    cuerpo = normalizar((getattr(correo, "cuerpo", "") or "")[:1500])
    if getattr(correo, "es_convocatoria", False):
        return "convocatoria"
    for tipo, palabras in TIPOS_CORREO:                  # el asunto manda
        if any(p in asunto for p in palabras):
            return tipo
    for tipo, palabras in TIPOS_CORREO:
        if any(p in cuerpo for p in palabras):
            return tipo
    return ""


def sugerir(correo, plantillas: list[dict]) -> dict | None:
    """La plantilla que mejor encaja con el tipo de correo (o None)."""
    from .priority import normalizar
    tipo = tipo_de(correo)
    if not tipo or not plantillas:
        return None
    mejor, puntos = None, 0
    for p in plantillas:
        nombre, texto = normalizar(p["nombre"]), normalizar(p["texto"])
        pts = sum(3 for w in AFINIDAD.get(tipo, ()) if w in nombre) + sum(1 for w in AFINIDAD.get(tipo, ()) if w in texto)
        if tipo in nombre or tipo in normalizar(p.get("tipo", "")):
            pts += 5
        if pts > puntos:
            mejor, puntos = p, pts
    return mejor
