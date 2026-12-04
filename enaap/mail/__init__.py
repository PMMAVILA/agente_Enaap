"""Lectores de correo: Outlook (COM) y Thunderbird (archivos mbox locales).

Se puede trabajar con varias cuentas a la vez, de uno o de ambos clientes:
`cfg.cuentas_correo` es la lista de cuentas elegidas.
"""

from __future__ import annotations

from ..config import Config


class LectorMultiple:
    """Une varios lectores (p. ej. 2 cuentas de Outlook + 1 de Thunderbird)."""
    nombre = "Varias cuentas"

    def __init__(self, lectores: list):
        self.lectores = lectores
        self._de: dict[str, object] = {}        # id de correo -> lector que lo trajo
        self.errores: list[str] = []

    def ultimos(self, n: int = 50, dias: int = 0, solo_bandeja: bool = False):
        correos, self.errores = [], []
        for lector in self.lectores:
            try:
                for c in lector.ultimos(n, dias, solo_bandeja=solo_bandeja):
                    self._de[c.id] = lector
                    correos.append(c)
            except Exception as e:                 # una cuenta caida no frena las demas
                self.errores.append(f"{lector.nombre}: {e}")
        if not correos and self.errores:
            raise RuntimeError("; ".join(self.errores))
        vistos, unicos = set(), []
        for c in sorted(correos, key=lambda c: c.recibido, reverse=True):
            if c.id not in vistos:
                vistos.add(c.id)
                unicos.append(c)
        return unicos if dias else unicos[: n * max(1, len(self.lectores))]

    def enviados(self, dias: int = 14):
        out = []
        for lector in self.lectores:
            try:
                for c in lector.enviados(dias):
                    self._de[c.id] = lector
                    out.append(c)
            except Exception as e:
                self.errores.append(f"{lector.nombre} (enviados): {e}")
        return sorted(out, key=lambda c: c.recibido, reverse=True)

    @property
    def estadisticas(self) -> list[dict]:
        return [e for lector in self.lectores for e in getattr(lector, "estadisticas", [])]

    def marcar_leido(self, correo_id: str) -> None:
        lector = self._de.get(correo_id)
        if lector:
            lector.marcar_leido(correo_id)

    def abrir(self, correo_id: str) -> None:
        lector = self._de.get(correo_id)
        if lector:
            lector.abrir(correo_id)


def cuentas_elegidas(cfg: Config) -> list[dict]:
    """Cuentas configuradas (convierte la configuracion antigua de una sola cuenta)."""
    if cfg.cuentas_correo:
        return [c for c in cfg.cuentas_correo if c.get("cliente") in ("outlook", "thunderbird")]
    if cfg.cliente_correo in ("outlook", "thunderbird"):
        return [{"cliente": cfg.cliente_correo, "id": cfg.cuenta_correo,
                 "nombre": cfg.cuenta_correo_nombre, "perfil": cfg.thunderbird_perfil}]
    return []


def crear_lector(cfg: Config):
    """Devuelve un lector con .ultimos(n) -> list[Correo], o None."""
    if not cfg.puede("correo"):
        return None
    cuentas = cuentas_elegidas(cfg)
    if not cuentas:
        return None
    lectores = []
    outlook = [c for c in cuentas if c["cliente"] == "outlook"]
    if outlook:
        from .outlook import LectorOutlook
        # un solo lector COM para todas las cuentas de Outlook ("" = todas)
        ids = [] if any(not c["id"] for c in outlook) else [c["id"] for c in outlook]
        lectores.append(LectorOutlook(ids, {c["id"]: c.get("nombre", "") for c in outlook},
                                      cfg.todas_carpetas_correo, en_proceso=True))
    for c in cuentas:
        if c["cliente"] == "thunderbird":
            from .thunderbird import LectorThunderbird
            lectores.append(LectorThunderbird(c.get("perfil", ""), c["id"], c.get("nombre", ""),
                                              cfg.todas_carpetas_correo, en_proceso=True))
    return lectores[0] if len(lectores) == 1 else LectorMultiple(lectores)
