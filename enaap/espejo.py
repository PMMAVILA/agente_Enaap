"""
Sincronizacion de agendas: Enaap como centro.

Cada evento de Outlook, Google o Thunderbird (que no venga de Enaap) pasa a Enaap como un
recordatorio «espejo» enlazado a su original. Asi se puede marcar como atendido (deja de
recordarse), aparece en Hoy, en la linea de tiempo y en la agenda del equipo, y se copia a los
demas calendarios conectados. Si el original cambia de hora o de titulo, el espejo se actualiza;
si desaparece (lo borraron o cancelaron), el espejo se descarta.

Para no duplicar ni entrar en bucles:
  * la clave del espejo es fuente + uid + fecha (una reunion repetitiva da un espejo por dia);
  * un evento que coincide en titulo (sin «✔») y dia con algo de Enaap se considera copia, y lo que
    empieza con «✔» (copia ya atendida) nunca se espeja;
  * el espejo no se copia de vuelta al calendario de donde vino.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

FUENTES = ("google", "outlook", "thunderbird")
NOMBRE = {"google": "Google Calendar", "outlook": "Outlook", "thunderbird": "Thunderbird"}


def titulo_normal(t: str) -> str:
    """Titulo para comparar: sin «✔ » ni espacios de mas, en minusculas."""
    t = re.sub(r"^\s*[✔✓]\s*", "", t or "")
    return re.sub(r"\s+", " ", t).strip().lower()


def clave_tiempo(titulo: str, inicio: datetime) -> tuple[str, str]:
    """Mismo titulo el mismo dia = el mismo evento (asi una copia que todavia no se movio no se duplica)."""
    return titulo_normal(titulo), f"{inicio:%Y%m%d}"


def es_copia_atendida(titulo: str) -> bool:
    """Las copias de Enaap ya atendidas llevan «✔» al inicio del titulo."""
    return bool(re.match(r"^\s*[✔✓]", titulo or ""))


def clave(ev: dict) -> str:
    fuente = ev.get("fuente") or "google"
    base = ev.get("uid") or ev.get("entry_id") or ev.get("id") or ev.get("titulo", "")
    return f"{fuente}:{base}:{ev['inicio']:%Y%m%d}"


def uid_dia(ev_o_rec) -> tuple[str, str] | None:
    """El mismo evento leido de dos calendarios (Thunderbird suscrito a Google, por ejemplo) trae el
    mismo identificador iCal: identificador + dia lo reconoce aunque el titulo difiera."""
    if isinstance(ev_o_rec, dict):
        uid, ini = ev_o_rec.get("uid") or "", ev_o_rec.get("inicio")
    else:
        uid, ini = (ev_o_rec.externo or {}).get("uid") or "", ev_o_rec.inicio_dt
    uid = uid.strip().lower()
    if not uid or ini is None or uid.endswith("@agente-enaap"):
        return None
    return uid, f"{ini:%Y%m%d}"


def duplicados(mios: list, presentes: set | None = None) -> list:
    """Espejos sobrantes: el mismo evento espejado mas de una vez (por versiones anteriores, o leido de
    dos calendarios). Se queda uno: lo ya atendido o creado a mano en Enaap gana; si no, el mas antiguo.
    Solo se devuelven espejos pendientes: nunca se borra historial."""
    presentes = presentes or set()

    def orden(r):                    # gana: lo de Enaap, lo atendido, lo que sigue en su calendario, lo antiguo
        vivo = 0 if (r.externo or {}).get("clave") in presentes else 1
        return (0 if not r.externo else 1, 0 if not r.pendiente else 1, vivo, r.creado or "", r.id)
    grupos: dict = {}
    padre: dict = {}

    def raiz(x):
        while padre.get(x, x) != x:
            x = padre[x]
        return x
    for r in mios:
        if not r.inicio_dt or r.estado == "reasignado":
            continue
        padre.setdefault(r.id, r.id)
        for k in (("t",) + clave_tiempo(r.titulo, r.inicio_dt), ("u",) + (uid_dia(r) or ())):
            if len(k) < 3:
                continue
            if k in grupos:
                a, b = raiz(grupos[k]), raiz(r.id)
                if a != b:
                    padre[b] = a
            else:
                grupos[k] = r.id
    por_raiz: dict = {}
    for r in mios:
        if r.id in padre:
            por_raiz.setdefault(raiz(r.id), []).append(r)
    sobran = []
    for lista in por_raiz.values():
        if len(lista) < 2:
            continue
        lista.sort(key=orden)
        sobran += [r for r in lista[1:] if r.externo and r.pendiente]
    return sobran


def lapida(rec, por_usuario: bool) -> dict:
    """Lo que se recuerda de un espejo borrado, para que ni su original ni sus copias lo reaparezcan."""
    ext = rec.externo or {}
    ud = uid_dia(rec)
    return {"fuente": ext.get("fuente", ""), "clave": ext.get("clave", ""),
            "uid_dia": list(ud) if ud else None,
            "ct": list(clave_tiempo(rec.titulo, rec.inicio_dt)) if rec.inicio_dt else None,
            "enlaces": [v for k, v in (rec.enlaces or {}).items() if k in ("google", "outlook") and isinstance(v, str)],
            "usuario": bool(por_usuario)}


class Bloqueo:
    """Decide si un evento externo es resto de algo borrado.
    * Lo que TU borraste en Enaap no vuelve (mismo evento, mismo dia).
    * Lo que se descarto solo (lo borraron o movieron en su calendario) se ignora 2 h solo si lo trae
      OTRO calendario con el mismo identificador: es la vista atrasada (Thunderbird suscrito a Google).
      Una reunion recreada trae otro identificador y si aparece; nunca se bloquea por titulo.
    * Las copias que Enaap dejo en otros calendarios se reconocen por su id, no por su titulo."""
    VENTANA = timedelta(hours=2)

    def __init__(self, lapidas: dict, ahora: datetime):
        self.ids, self.enlaces = set(lapidas), set()
        self.claves_usuario, self.uids = set(), set()       # lo que borraste tu: no vuelve
        self.atrasadas: dict = {}                            # uid+dia -> fuentes que ya confirmaron el borrado
        for lap in lapidas.values():
            self.enlaces.update(lap.get("enlaces") or [])
            if not lap.get("clave"):
                continue
            if lap.get("usuario"):
                self.claves_usuario.add(lap["clave"])
                if lap.get("uid_dia"):
                    self.uids.add(tuple(lap["uid_dia"]))
                continue
            try:
                t = datetime.fromisoformat(lap.get("t", ""))
            except ValueError:
                continue
            if ahora - t > self.VENTANA or not lap.get("uid_dia"):
                continue
            self.atrasadas.setdefault(tuple(lap["uid_dia"]), set()).add(lap.get("fuente", ""))

    def copia_borrada(self, ev: dict) -> bool:
        """Copia que Enaap dejo en otro calendario de un recordatorio ya borrado."""
        uid = ev.get("uid") or ""
        # Google arma el iCalUID con el id del evento: asi se reconoce la copia vista desde Thunderbird
        return (ev.get("enaap_id") in self.ids or uid.split("@")[0] in self.ids or uid.split("@")[0] in self.enlaces
                or ev.get("id") in self.enlaces or ev.get("entry_id") in self.enlaces)

    def __call__(self, ev: dict) -> bool:
        if self.copia_borrada(ev):
            return True
        if clave(ev) in self.claves_usuario:
            return True
        ud = uid_dia(ev)
        if not ud:
            return False
        if ud in self.uids:
            return True
        # borrado hace poco en su calendario: solo se ignora la vista ATRASADA de otro calendario; si el
        # mismo calendario la vuelve a traer (la regresaste a ese dia), aparece al instante
        fuentes = self.atrasadas.get(ud)
        return bool(fuentes) and (ev.get("fuente") or "google") not in fuentes


def destinos_para(fuente: str, disponibles: list[str], copiar: bool) -> list[str]:
    """Adonde va el espejo: siempre este equipo (y la red); a los demas calendarios si se pide.
    Nunca de vuelta al calendario de origen."""
    out = ["local"]
    if "red" in disponibles:
        out.append("red")
    if copiar:
        out += [d for d in ("google", "outlook", "thunderbird") if d in disponibles and d != fuente]
    return out


def plan(eventos: list[dict], espejos: list, propios_claves: set, ahora: datetime, dias: int,
         fuentes_ok: set, ventana_lectura: tuple[datetime, datetime] | None = None, bloqueado=None) -> dict:
    """Que hacer: {"crear": [ev], "actualizar": [(rec, ev)], "descartar": [rec]}.

    espejos: recordatorios con `externo`. propios_claves: claves (titulo, hora) de lo demas de Enaap
    (para no espejar copias). fuentes_ok: fuentes que se leyeron bien en esta vuelta (solo se descarta
    lo que falta en una fuente leida)."""
    por_clave = {r.externo.get("clave"): r for r in espejos if r.externo.get("clave")}
    uids = {u for u in (uid_dia(r) for r in espejos) if u}
    limite = ahora + timedelta(days=max(1, dias))
    crear, actualizar, vistos = [], [], set()
    ya_en_esta_vuelta = set()
    for ev in eventos:
        if ev.get("todo_el_dia"):
            continue
        fin = ev.get("fin") or ev["inicio"] + timedelta(hours=1)
        k = clave(ev)
        vistos.add(k)
        rec = por_clave.get(k)
        if rec is not None:
            ya_en_esta_vuelta.add(clave_tiempo(ev.get("titulo", ""), ev["inicio"]))
            if (rec.titulo != ev.get("titulo") or rec.inicio_dt != ev["inicio"] or rec.fin_dt != fin
                    or (rec.lugar or "") != (ev.get("lugar") or "")):
                actualizar.append((rec, ev))
            continue
        if fin < ahora - timedelta(minutes=30) or ev["inicio"] > limite or es_copia_atendida(ev.get("titulo", "")):
            continue
        if bloqueado is not None and bloqueado(ev):            # resto de algo ya borrado
            continue
        ct = clave_tiempo(ev.get("titulo", ""), ev["inicio"])
        ud = uid_dia(ev)
        if ct in propios_claves or ct in ya_en_esta_vuelta or (ud and ud in uids):   # ya esta en Enaap
            continue
        ya_en_esta_vuelta.add(ct)
        if ud:
            uids.add(ud)
        crear.append(ev)
    desde, hasta = ventana_lectura or (ahora - timedelta(days=7), ahora + timedelta(days=60))
    descartar = []
    for r in espejos:
        k = r.externo.get("clave")
        if not r.pendiente or k in vistos or r.externo.get("fuente") not in fuentes_ok:
            continue
        ini = r.inicio_dt
        if ini and desde <= ini <= hasta:
            descartar.append(r)
    return {"crear": crear, "actualizar": actualizar, "descartar": descartar}


def aplicar_evento(rec, ev: dict, aviso_min: int) -> None:
    """Copia hora, titulo y lugar del original al espejo."""
    fin = ev.get("fin") or ev["inicio"] + timedelta(hours=1)
    rec.titulo = ev.get("titulo") or rec.titulo
    rec.inicio = ev["inicio"].replace(microsecond=0).isoformat()
    rec.fin = fin.replace(microsecond=0).isoformat()
    rec.fecha = (ev["inicio"] - timedelta(minutes=max(0, aviso_min))).replace(microsecond=0).isoformat()
    rec.lugar = ev.get("lugar") or ""
