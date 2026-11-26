"""
Racha de pendientes e historial diario de avance.

Cada dia se guarda en datos/historial.json:
  completados  recordatorios marcados como hechos
  correos      correos marcados como atendidos
  creados      recordatorios nuevos
  pendientes / vencidos / criticos   ultima foto del dia (= como cerro el dia)

Un dia esta CUMPLIDO si los logros (completados + correos) llegan a la meta diaria, o si
ese dia no habia nada pendiente. La racha son los dias cumplidos seguidos hasta hoy; los
fines de semana (si asi se configura) no la rompen. Hoy suma en cuanto se cumple.
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

from .config import dir_datos

MEDALLAS = [(3, "🥉", "3 días"), (7, "🥈", "1 semana"), (15, "🥇", "15 días"),
            (30, "🏅", "1 mes"), (60, "🏆", "2 meses"), (100, "💎", "100 días")]


class Historial:
    def __init__(self, ruta: Path | None = None, meta: int = 3, fines_libres: bool = True):
        self.ruta = ruta or (dir_datos() / "historial.json")
        self.meta = max(1, int(meta))
        self.fines_libres = fines_libres
        try:
            self.dias: dict[str, dict] = json.loads(self.ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.dias = {}
        self._sucio = False
        self._ultima_escritura = datetime.min

    # ------------------------------------------------------------------ registro
    def _dia(self, d: date | None = None) -> dict:
        k = (d or date.today()).isoformat()
        return self.dias.setdefault(k, {"completados": 0, "correos": 0, "creados": 0,
                                        "pendientes": None, "vencidos": 0, "criticos": 0})

    def evento(self, tipo: str, delta: int = 1) -> None:
        d = self._dia()
        d[tipo] = max(0, int(d.get(tipo, 0)) + delta)
        self._sucio = True
        self.guardar()

    def foto(self, pendientes: int, vencidos: int, criticos: int) -> None:
        """Estado actual de pendientes (la ultima foto del dia queda como su cierre)."""
        d = self._dia()
        nuevo = {"pendientes": pendientes, "vencidos": vencidos, "criticos": criticos}
        if any(d.get(k) != v for k, v in nuevo.items()):
            d.update(nuevo)
            self._sucio = True
        if self._sucio and datetime.now() - self._ultima_escritura > timedelta(minutes=2):
            self.guardar()

    def guardar(self, forzar: bool = False) -> None:
        if not (self._sucio or forzar):
            return
        tmp = self.ruta.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(self.dias, ensure_ascii=False, indent=0), encoding="utf-8")
            os.replace(tmp, self.ruta)
            self._sucio = False
            self._ultima_escritura = datetime.now()
        except OSError:
            pass

    # ------------------------------------------------------------------ consultas
    def logros(self, d: date | None = None) -> int:
        x = self.dias.get((d or date.today()).isoformat(), {})
        return int(x.get("completados", 0)) + int(x.get("correos", 0))

    def cumplido(self, d: date) -> bool | None:
        """True cumplido, False no cumplido, None neutro (fin de semana sin actividad / sin datos)."""
        x = self.dias.get(d.isoformat())
        from .feriados import feriado
        libre = (self.fines_libres and d.weekday() >= 5) or bool(feriado(d))
        if not x:
            return None if (libre or d == date.today()) else False
        if self.logros(d) >= self.meta or x.get("pendientes") == 0:
            return True
        if libre or d == date.today():
            return None                      # hoy aun no termina; el fin de semana no castiga
        return False

    def racha(self, hoy: date | None = None) -> int:
        hoy = hoy or date.today()
        primero = min((date.fromisoformat(k) for k in self.dias), default=hoy)
        n, d = 0, hoy
        while d >= primero:
            c = self.cumplido(d)
            if c is False:
                break
            if c:
                n += 1
            d -= timedelta(days=1)
        return n

    def mejor_racha(self) -> int:
        if not self.dias:
            return 0
        d = min(date.fromisoformat(k) for k in self.dias)
        mejor = actual = 0
        while d <= date.today():
            c = self.cumplido(d)
            if c is False:
                actual = 0
            elif c:
                actual += 1
                mejor = max(mejor, actual)
            d += timedelta(days=1)
        return mejor

    def serie(self, dias: int = 14) -> list[dict]:
        hoy = date.today()
        out = []
        for i in range(dias - 1, -1, -1):
            d = hoy - timedelta(days=i)
            x = self.dias.get(d.isoformat(), {})
            out.append({"fecha": d, "completados": int(x.get("completados", 0)),
                        "correos": int(x.get("correos", 0)), "logros": self.logros(d),
                        "pendientes": x.get("pendientes"), "vencidos": int(x.get("vencidos", 0) or 0),
                        "cumplido": self.cumplido(d)})
        return out

    def cumplimiento(self, dias: int = 7) -> float | None:
        """Porcentaje de dias cumplidos (sin contar los neutros)."""
        vals = [x["cumplido"] for x in self.serie(dias) if x["cumplido"] is not None]
        return round(100 * sum(1 for v in vals if v) / len(vals)) if vals else None

    def semanas(self, n: int = 8) -> list[dict]:
        """Ultimas n semanas (lunes ISO): completados, correos, vencidos al cierre y % de dias cumplidos."""
        hoy = date.today()
        lunes = hoy - timedelta(days=hoy.weekday())
        out = []
        for i in range(n - 1, -1, -1):
            ini = lunes - timedelta(weeks=i)
            comp = corr = 0
            venc = None
            vals = []
            for k in range(7):
                d = ini + timedelta(days=k)
                if d > hoy:
                    break
                x = self.dias.get(d.isoformat(), {})
                comp += int(x.get("completados", 0) or 0)
                corr += int(x.get("correos", 0) or 0)
                if x.get("pendientes") is not None:
                    venc = int(x.get("vencidos", 0) or 0)          # la ultima foto de la semana
                c = self.cumplido(d)
                if c is not None:
                    vals.append(c)
            out.append({"semana": ini.isoformat(), "completados": comp, "correos": corr, "vencidos": venc or 0,
                        "cumplimiento": round(100 * sum(1 for v in vals if v) / len(vals)) if vals else None})
        return out

    def medallas(self) -> list[tuple]:
        mejor = self.mejor_racha()
        return [(n, icono, texto, mejor >= n) for n, icono, texto in MEDALLAS]

    def resumen(self) -> dict:
        """Lo que se publica en la carpeta compartida para el tablero del equipo."""
        hoy = self.dias.get(date.today().isoformat(), {})
        semana = self.serie(7)
        return {"racha": self.racha(), "mejor_racha": self.mejor_racha(), "meta": self.meta,
                "hoy": self.logros(), "logros_7d": sum(x["logros"] for x in semana),
                "pendientes": hoy.get("pendientes"), "vencidos": hoy.get("vencidos", 0),
                "cumplimiento_7d": self.cumplimiento(7), "semanas": self.semanas(8),
                "actualizado": datetime.now().replace(microsecond=0).isoformat()}
