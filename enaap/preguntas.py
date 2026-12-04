"""
Preguntas y pedidos que te hacen en un correo: «¿podrías…?», «¿me confirmas…?», «necesito que…».
Ignora el texto citado de correos anteriores (lineas con «>», «De:», «-----Mensaje original-----»…).
"""

from __future__ import annotations

import re

from .priority import normalizar

_CORTE = re.compile(r"^\s*(?:-{2,}\s*(?:mensaje original|original message|forwarded message|mensaje reenviado)"
                    r"|de:\s|from:\s|enviado el:|sent:\s|el .{3,80} escribi[oó]:|on .{3,80} wrote:|_{5,})",
                    re.I)
_PEDIDO = re.compile(r"\b(necesito que|necesitamos que|requiero que|requerimos que|te pido que|les pido que|"
                     r"por favor,? (?:env[ií]a|confirma|revisa|remite|indica|adjunta|coordina|completa|valida|"
                     r"aprueba|firma|responde|actualiza|comparte|gestiona|prepara)|"
                     r"favor de |agradecer[eé] (?:que|me|nos|puedas|pueda)|quedo atent[oa] a (?:tu|su) "
                     r"(?:confirmaci[oó]n|respuesta|comentarios)|me (?:confirmas|indicas|envias|ayudas|apoyas)|"
                     r"(?:podr[ií]as|puedes|podr[ií]an|pueden|podr[ií]a usted) )", re.I)
_ENCABEZADO = re.compile(r"^(?:hola|buen[oa]s? (?:d[ií]as|tardes|noches)|estimad[oa]s?|saludos)\b[^,¿?]*[,:]?\s*", re.I)
_SALUDO = re.compile(r"^(?:¿?(?:c[oó]mo (?:est[aá]s|est[aá]n|te va|va todo)|qu[eé] tal)\b)", re.I)


def texto_propio(cuerpo: str) -> str:
    """El texto nuevo del correo, sin la cadena citada debajo."""
    out = []
    for linea in (cuerpo or "").splitlines():
        if linea.lstrip().startswith(">") or _CORTE.match(linea):
            if out:
                break
            continue
        out.append(linea)
    return "\n".join(out)


def _oraciones(texto: str) -> list[str]:
    plano = " ".join(texto.split())
    partes = re.split(r"(?<=[?.!])\s+|\s*[•·]\s+|\s+-\s+(?=[A-ZÁÉÍÓÚ¿])", plano)
    return [p.strip(" -•") for p in partes if p.strip(" -•")]


def detectar(cuerpo: str, tope: int = 8) -> list[str]:
    vistos, out = set(), []
    for o in _oraciones(texto_propio(cuerpo)[:6000]):
        if len(o) < 12 or len(o) > 320 or _SALUDO.match(_ENCABEZADO.sub("", o)):
            continue
        es = o.endswith("?") or bool(_PEDIDO.search(o))
        if not es:
            continue
        clave = normalizar(o)[:80]
        if clave in vistos:
            continue
        vistos.add(clave)
        out.append(o if len(o) <= 220 else o[:217] + "…")
        if len(out) >= tope:
            break
    return out
