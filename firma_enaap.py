"""
Firma de las actualizaciones de Enaap (Ed25519).

La clave PRIVADA vive solo en GitHub (secreto ENAAP_FIRMA): con ella la compilacion firma cada actualizacion.
La clave PUBLICA va aqui, dentro del portable: Enaap solo acepta una actualizacion si su ficha esta firmada
por esa clave. La ficha incluye la huella (sha256) del ZIP, asi que firmar la ficha protege tambien el codigo.

Por que importa: las actualizaciones tambien viajan por la carpeta de red del equipo. Sin firma, cualquiera
que pudiera escribir en esa carpeta podria dejar codigo que se ejecutaria en todas las PCs. Con firma, un
archivo cambiado o puesto por otra persona simplemente se rechaza.

Este modulo esta FUERA del paquete enaap: run.py lo usa antes de cargar cualquier codigo de Enaap.
"""

from __future__ import annotations

import base64
import json
import os
import sys

CLAVE_PUBLICA = "yhWmI0qJ3RAiyhUXFRrdZsCwsfAekquEK7gZNl656ig="


def _clave() -> str:
    # solo en desarrollo / pruebas se puede usar otra clave (el portable compilado ignora esto)
    if not getattr(sys, "frozen", False) and os.environ.get("ENAAP_CLAVE_PRUEBA"):
        return os.environ["ENAAP_CLAVE_PRUEBA"]
    return CLAVE_PUBLICA


def contenido(ficha: dict) -> bytes:
    """Lo que se firma: la ficha sin la firma, en forma canonica."""
    datos = {k: v for k, v in ficha.items() if k != "firma"}
    return json.dumps(datos, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def verificar(ficha: dict) -> bool:
    """True solo si la ficha esta firmada por la clave de Enaap. Ante cualquier duda, False."""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        firma = base64.b64decode(ficha.get("firma") or "")
        clave = Ed25519PublicKey.from_public_bytes(base64.b64decode(_clave()))
        clave.verify(firma, contenido(ficha))
        return True
    except Exception:
        return False


def firmar(ficha: dict, privada_b64: str) -> dict:
    """(Compilacion) Devuelve la ficha con su firma."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    clave = Ed25519PrivateKey.from_private_bytes(base64.b64decode(privada_b64))
    return dict(ficha, firma=base64.b64encode(clave.sign(contenido(ficha))).decode())


def nuevas_claves() -> tuple[str, str]:
    """(Una sola vez) (privada, publica) en base64."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    k = Ed25519PrivateKey.generate()
    priv = k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(priv).decode(), base64.b64encode(pub).decode()
