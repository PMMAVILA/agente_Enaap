"""Animo de Enaap segun la carga de pendientes y su criticidad."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Correo, Recordatorio

PESOS = {"critica": 4.0, "alta": 2.0, "media": 1.0, "baja": 0.3}


@dataclass
class Animo:
    estado: str        # feliz | tranquilo | preocupado | alerta | triste
    agit: float        # 0..1 (vira el color rosa -> ambar -> rojo)
    carga: float
    frase: str


def calcular(recs: list[Recordatorio], correos_pend: list[Correo]) -> Animo:
    pend = [r for r in recs if r.pendiente]
    vencidos = [r for r in pend if r.vencido]
    carga = sum(PESOS.get(r.prioridad, 1) * (2 if r.vencido else 1) for r in pend)
    carga += sum(PESOS.get(c.prioridad, 0.3) * 0.8 for c in correos_pend)
    criticos = sum(1 for r in pend if r.prioridad == "critica") + \
        sum(1 for c in correos_pend if c.prioridad == "critica")
    total = len(pend) + len(correos_pend)

    if total == 0:
        return Animo("feliz", 0.0, 0, "¡Todo al día! Nada pendiente 🎉")
    if len(vencidos) >= 3:
        return Animo("triste", 0.55, carga, f"Tienes {len(vencidos)} recordatorios vencidos… 😢")
    if carga >= 14 or any(r.prioridad == "critica" for r in vencidos):
        return Animo("alerta", min(1.0, 0.75 + carga / 80), carga,
                     f"¡Atención! {criticos} crítico(s) y {total} pendientes")
    if carga >= 5:
        return Animo("preocupado", 0.25 + min(0.3, carga / 40), carga,
                     f"Vamos con calma: {total} pendientes")
    return Animo("tranquilo", min(0.2, carga / 30), carga, f"{total} pendiente(s), todo bajo control")
