"""Lectores de correo: Outlook (COM) y Thunderbird (archivos mbox locales)."""

from __future__ import annotations

from ..config import Config


def crear_lector(cfg: Config):
    """Devuelve un lector con .ultimos(n) -> list[Correo], o None."""
    if not cfg.puede("correo"):
        return None
    if cfg.cliente_correo == "outlook":
        from .outlook import LectorOutlook
        return LectorOutlook(cfg.cuenta_correo)
    if cfg.cliente_correo == "thunderbird":
        from .thunderbird import LectorThunderbird
        return LectorThunderbird(cfg.thunderbird_perfil, cfg.cuenta_correo)
    return None
