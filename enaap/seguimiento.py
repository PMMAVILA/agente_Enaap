"""
Seguimiento de correos enviados: si mandaste un correo y nadie respondio en X dias habiles,
Enaap te recuerda insistir.

Un enviado cuenta como RESPONDIDO si en la bandeja llego, despues de enviarlo:
  * un correo que lo cita (In-Reply-To / References con su Message-ID), o
  * un correo de la misma conversacion de Outlook (ConversationID), o
  * un correo con el mismo asunto (sin «RE:», «RV:», «FW:»...) de otra persona.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from .models import Correo
from .priority import normalizar

_PREFIJOS = re.compile(r"^\s*((re|rv|fw|fwd|rpta|res|aw|wg|tr|resp)\s*(\[\d+\])?\s*:\s*)+", re.I)
_PREFIJO_RESPUESTA = re.compile(r"^\s*(re|rpta|res|resp|aw)\s*:", re.I)


def asunto_base(asunto: str) -> str:
    return " ".join(normalizar(_PREFIJOS.sub("", asunto or "")).split())


def dias_habiles(desde: datetime, hasta: datetime) -> int:
    """Dias habiles (lunes a viernes, sin feriados) completos entre dos momentos."""
    from .feriados import es_habil
    if hasta <= desde:
        return 0
    d, n = desde.date(), 0
    while d < hasta.date():
        d += timedelta(days=1)
        if es_habil(d):
            n += 1
    return n


def _correo_de(texto: str) -> str:
    m = re.search(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", texto or "")
    return m.group(0).lower() if m else (texto or "").strip().lower()


def nombre_destino(para: str) -> str:
    """«Juan Pérez <juan@x.pe>, ana@x.pe» -> «Juan Pérez y 1 más»."""
    partes = [p.strip() for p in re.split(r"[;,](?![^<]*>)", para or "") if p.strip()]
    if not partes:
        return "sin destinatario"
    primero = re.sub(r"\s*<[^>]*>", "", partes[0]).strip(' "') or _correo_de(partes[0])
    return primero + (f" y {len(partes) - 1} más" if len(partes) > 1 else "")


def _ids(texto: str) -> set[str]:
    return {x.strip("<> ").lower() for x in re.findall(r"<[^>]+>", texto or "")}


@dataclass
class Seguimiento:
    id: str
    asunto: str
    para: str
    enviado: datetime
    dias: int                 # dias habiles sin respuesta
    cuenta: str = ""

    @property
    def destino(self) -> str:
        return nombre_destino(self.para)


def respondido(env: Correo, recibidos: list[Correo]) -> bool:
    mid = env.id.split("#")[0].strip("<> ").lower()
    base = asunto_base(env.asunto)
    yo = _correo_de(env.remitente)
    for c in recibidos:
        if c.recibido <= env.recibido:
            continue
        if mid and mid in _ids(c.refs):
            return True
        if env.hilo and c.hilo and env.hilo == c.hilo:
            return True
        if base and asunto_base(c.asunto) == base and (not yo or _correo_de(c.remitente) != yo):
            return True
    return False


def elegible(env: Correo, modo: str, asuntos: dict) -> bool:
    if _PREFIJO_RESPUESTA.match(env.asunto or ""):
        return False                      # tus respuestas: la pelota ya esta en la otra cancha
    if not (env.para or "").strip():
        return False
    if modo == "todos":
        return True
    texto = normalizar(env.asunto or "")
    return any(normalizar(k) in texto for k in (asuntos or {}))


class EstadoSeguimiento:
    """Lo que el usuario ya descarto o pospuso (persistente)."""

    def __init__(self, ruta: Path):
        self.ruta = ruta
        try:
            d = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        self.descartados: dict[str, str] = d.get("descartados", {})
        self.pospuestos: dict[str, str] = d.get("pospuestos", {})
        self.avisados: dict[str, str] = d.get("avisados", {})

    def guardar(self) -> None:
        limite = (date.today() - timedelta(days=60)).isoformat()
        for dic in (self.descartados, self.avisados):            # no crecer para siempre
            for k in [k for k, v in dic.items() if v[:10] < limite]:
                dic.pop(k)
        try:
            self.ruta.write_text(json.dumps({"descartados": self.descartados, "pospuestos": self.pospuestos,
                                             "avisados": self.avisados}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def descartar(self, sid: str, si: bool = True) -> None:
        if si:
            self.descartados[sid] = date.today().isoformat()
        else:
            self.descartados.pop(sid, None)
        self.guardar()

    def posponer(self, sid: str, dias: int = 2) -> None:
        self.pospuestos[sid] = (datetime.now() + timedelta(days=dias)).isoformat(timespec="minutes")
        self.guardar()

    def oculto(self, sid: str, ahora: datetime) -> bool:
        if sid in self.descartados:
            return True
        hasta = self.pospuestos.get(sid)
        return bool(hasta and datetime.fromisoformat(hasta) > ahora)


def calcular(enviados: list[Correo], recibidos: list[Correo], cfg, estado: EstadoSeguimiento,
             ahora: datetime | None = None) -> list[Seguimiento]:
    ahora = ahora or datetime.now()
    espera = max(1, int(getattr(cfg, "seguimiento_dias", 3)))
    modo = getattr(cfg, "seguimiento_modo", "vigilados")
    out, vistos = [], set()
    for env in sorted(enviados, key=lambda c: c.recibido, reverse=True):
        base = asunto_base(env.asunto)
        if base in vistos:                # el mismo tema enviado varias veces: solo el ultimo
            continue
        vistos.add(base)
        if not elegible(env, modo, cfg.asuntos) or estado.oculto(env.id, ahora):
            continue
        dias = dias_habiles(env.recibido, ahora)
        if dias < espera or respondido(env, recibidos):
            continue
        out.append(Seguimiento(env.id, env.asunto, env.para, env.recibido, dias, env.cuenta))
    return sorted(out, key=lambda s: s.enviado)


def texto_insistir(s: Seguimiento, nombre: str) -> tuple[str, str]:
    """Asunto y cuerpo sugeridos para insistir."""
    asunto = s.asunto if _PREFIJO_RESPUESTA.match(s.asunto) else f"RE: {s.asunto}"
    cuerpo = (f"Hola,\n\nTe escribo para dar seguimiento a mi correo del {s.enviado:%d/%m} sobre "
              f"«{s.asunto}». ¿Me podrías confirmar cómo va?\n\nGracias,\n{nombre}")
    return asunto, cuerpo
