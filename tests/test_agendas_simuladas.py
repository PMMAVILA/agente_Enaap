"""Simulacion de punta a punta de la sincronizacion de agendas (Google, Thunderbird y Outlook a la vez):
copias de Enaap en los otros calendarios que tardan en irse, Thunderbird suscrito a Google y atrasado,
series diarias, reuniones movidas de hora y de dia (y de vuelta), renombradas, borradas en su calendario
o en Enaap, atendidas. En cada paso: cada reunion vigente aparece UNA vez, a su hora, lo atendido sigue
atendido, lo que borraste no vuelve y no quedan fantasmas."""
import random
from datetime import timedelta

import pytest

import test_espejo as T
from enaap import espejo as E


def _simular(semilla, pasos, carpeta, mp):

    rnd = random.Random(semilla)
    n = T._nucleo(carpeta, mp)
    n.cfg.copiar_a_calendarios = rnd.random() < 0.7
    n.cfg.dias_sincronizar = 14
    LAG = rnd.random() < 0.5

    class _G:
        modo = "api"
        def conectado(self): return True
    n.google = _G()
    mp.setattr(n, "destinos_disponibles", lambda: ["local", "google", "outlook", "thunderbird"])
    PREVIOS = {}      # copias del ciclo anterior: al borrar un espejo, su copia tarda una vuelta en irse
    AH = T.AHORA
    BASE = AH.replace(hour=0, minute=0)

    # mundo: reuniones logicas
    CONT = [0]
    reuniones = {}   # uid -> dict(titulo, hora(min), dias(list offsets), fuentes, tb_via_google, alt_title)
    def nueva():
        uid = "%08x" % rnd.getrandbits(32) + "@google.com"
        CONT[0] += 1
        diaria = rnd.random() < 0.4
        dias = list(range(0, 5)) if diaria else [rnd.randint(0, 6)]
        fuentes = rnd.choice([{"google"}, {"thunderbird"}, {"outlook"}, {"google", "thunderbird"}, {"google", "thunderbird"}])
        reuniones[uid] = dict(titulo=rnd.choice(["Daily", "Comité", "Revisión TI", "Cliente X", "Planificación"]) + f" {CONT[0]}",
                              hora=rnd.randint(8 * 60, 19 * 60), dias=dias, fuentes=fuentes,
                              alt=rnd.random() < 0.3, dur=rnd.choice([15, 30, 60]))
    for _ in range(rnd.randint(3, 7)):
        nueva()
    atendidas = set()     # (uid, dia) que el usuario dio por atendidas en Enaap

    def ini_de(m, d):
        return BASE + timedelta(days=d, minutes=m["hora"])

    TB_ANTES = [[]]
    borradas_usuario = set()   # (uid, dia) que el usuario borro en Enaap
    def mundo():
        g, t, o = [], [], []
        t_lag = []
        for uid, m in reuniones.items():
            for d in m["dias"]:
                ini = ini_de(m, d); fin = ini + timedelta(minutes=m["dur"])
                base = {"uid": uid, "titulo": m["titulo"], "inicio": ini, "fin": fin, "lugar": "", "calendario": "Trabajo"}
                if "google" in m["fuentes"]:
                    g.append(dict(base, id=f"g:{uid}:{d}", fuente="google", enaap_id=""))
                if "thunderbird" in m["fuentes"]:
                    (t_lag if "google" in m["fuentes"] and LAG else t).append(dict(base, id=f"tb:c:{uid}:{ini:%Y%m%d%H%M}", fuente="thunderbird",
                                  titulo=m["titulo"] + (" (Sala 2)" if m["alt"] else "")))
                if "outlook" in m["fuentes"]:
                    o.append(dict(base, id=f"o:{uid}:{d}", fuente="outlook", entry_id=f"E{uid}{d}", uid=""))
        # copias que Enaap dejo en los otros calendarios (las de espejos recien borrados tardan una vuelta)
        actuales = {r.id: r for r in n.agenda.mis_recordatorios()}
        lista = list(actuales.values()) + [r for i, r in PREVIOS.items() if i not in actuales]
        PREVIOS.clear(); PREVIOS.update(actuales)
        for r in lista:
            if not r.inicio_dt or r.estado == "reasignado":
                continue
            tit = ("✔ " if not r.pendiente else "") + r.titulo
            base = {"titulo": tit, "inicio": r.inicio_dt, "fin": r.fin_dt or r.inicio_dt + timedelta(hours=1), "lugar": ""}
            if r.enlaces.get("google"):
                guid = r.enlaces["google"] + "@google.com"
                g.append(dict(base, id=r.enlaces["google"], uid=guid, fuente="google", enaap_id=r.id))
                # Thunderbird suscrito a Google ve la copia (sin enaap_id, uid de Google)
                t.append(dict(base, id=f"tb:gcal:{guid}", uid=guid, fuente="thunderbird", calendario="Google"))
            if "thunderbird" in r.destinos and r.pendiente:
                t.append(dict(base, id=f"tb:enaap:{r.id}", uid=f"{r.id}@agente-enaap", fuente="thunderbird", calendario="Agente Enaap"))
            if r.enlaces.get("outlook"):
                o.append(dict(base, id="o:" + r.enlaces["outlook"], uid="", entry_id=r.enlaces["outlook"], fuente="outlook"))
        t += TB_ANTES[0]
        TB_ANTES[0] = t_lag
        return g, t, o

    def publicar_sim():
        """_publicar real va a segundo plano: aqui se simula que crea/actualiza las copias."""
        for r in n.agenda.mis_recordatorios():
            cambio = False
            for d in ("google", "outlook"):
                if d in r.destinos and not r.enlaces.get(d):
                    r.enlaces[d] = f"{d}-{r.id[:8]}"; cambio = True
            if cambio:
                n.agenda.guardar_local(r)

    def vuelta():
        n.eventos_google, n.eventos_thunderbird, n.eventos_outlook = mundo()
        n._fuentes_ok = {"google", "thunderbird", "outlook"}
        n._espejar_externos()
        publicar_sim()

    def revisar(paso, accion):
        espejos = [r for r in n.agenda.mis_recordatorios() if r.externo]
        errores = []
        limite = AH + timedelta(days=n.cfg.dias_sincronizar)
        for uid, m in reuniones.items():
            for d in m["dias"]:
                ini = ini_de(m, d); fin = ini + timedelta(minutes=m["dur"])
                if fin < AH - timedelta(minutes=30) or ini > limite:
                    continue
                if abs(fin - (AH - timedelta(minutes=30))) < timedelta(minutes=5) or \
                        abs(fin - (AH - timedelta(hours=1))) < timedelta(minutes=5):
                    continue                # justo en el borde: depende del segundo exacto del reloj
                nombres = {E.titulo_normal(m["titulo"]), E.titulo_normal(m["titulo"] + " (Sala 2)")}
                suyos = [r for r in espejos if r.inicio_dt and r.inicio_dt.date() == ini.date()
                         and ((r.externo.get("uid") or "").lower() == uid or E.titulo_normal(r.titulo) in nombres)]
                if (uid, d) in borradas_usuario:
                    if [r for r in suyos if r.pendiente]:
                        errores.append(f"{m['titulo']} dia {d}: la borraste en Enaap y volvio")
                    continue
                if len(suyos) != 1:
                    errores.append(f"{m['titulo']} dia {d}: {len(suyos)} espejos {[ (r.externo['fuente'], r.titulo, str(r.inicio_dt), r.pendiente) for r in suyos]}")
                    continue
                r = suyos[0]
                if r.inicio_dt != ini:
                    errores.append(f"{m['titulo']} dia {d}: hora {r.inicio_dt} != {ini}")
                if (uid, d) in atendidas and r.pendiente:
                    errores.append(f"{m['titulo']} dia {d}: estaba atendida y volvio a pendiente")
        vivos = {(E.titulo_normal(m["titulo"]), (BASE + timedelta(days=d)).date()) for m in reuniones.values() for d in m["dias"]} | \
                {(E.titulo_normal(m["titulo"] + " (Sala 2)"), (BASE + timedelta(days=d)).date()) for m in reuniones.values() for d in m["dias"]}
        for r in espejos:
            if r.pendiente and (E.titulo_normal(r.titulo), r.inicio_dt.date()) not in vivos:
                errores.append(f"fantasma: {r.titulo} {r.inicio_dt} ({r.externo['fuente']}) clave={r.externo.get('clave')} creado={r.creado} destinos={r.destinos} enl={list(r.enlaces)}")
        if errores:
            raise AssertionError(f"semilla {semilla}, paso {paso} tras «{accion}» "
                                 f"(copiar={n.cfg.copiar_a_calendarios}, atraso={LAG}):\n" + "\n".join(errores[:8]))

    vuelta(); vuelta(); revisar(0, "inicio")
    for paso in range(1, pasos + 1):
        acc = rnd.choice(["borrar_en_enaap", "mover_hora", "mover_dia", "renombrar", "borrar", "nueva", "atender", "nada", "quitar_dia"])
        uids = list(reuniones)
        if acc == "mover_hora" and uids:
            reuniones[rnd.choice(uids)]["hora"] = rnd.randint(8 * 60, 19 * 60)
        elif acc == "mover_dia" and uids:
            m = reuniones[rnd.choice(uids)]
            if len(m["dias"]) == 1:
                m["dias"] = [rnd.randint(0, 6)]
        elif acc == "renombrar" and uids:
            m = reuniones[rnd.choice(uids)]; m["titulo"] = m["titulo"] + "*"
        elif acc == "borrar" and uids:
            reuniones.pop(rnd.choice(uids))
        elif acc == "quitar_dia" and uids:
            m = reuniones[rnd.choice(uids)]
            if len(m["dias"]) > 1:
                m["dias"].remove(rnd.choice(m["dias"]))
        elif acc == "borrar_en_enaap":
            pend = [r for r in n.agenda.mis_recordatorios() if r.externo and r.pendiente]
            if pend:
                r = rnd.choice(pend)
                uid = r.externo.get("uid", "").lower()
                for u, m in reuniones.items():
                    for d in m["dias"]:
                        if ini_de(m, d).date() == r.inicio_dt.date() and (u == uid or E.titulo_normal(m["titulo"]) == E.titulo_normal(r.titulo)):
                            borradas_usuario.add((u, d))
                n.eliminar(r)
        elif acc == "nueva":
            nueva()
        elif acc == "atender":
            pend = [r for r in n.agenda.mis_recordatorios() if r.externo and r.pendiente]
            if pend:
                r = rnd.choice(pend)
                n.agenda.completar(r, True, publicar=False)
                uid = r.externo.get("uid", "").lower()
                for u, m in reuniones.items():
                    for d in m["dias"]:
                        if ini_de(m, d).date() == r.inicio_dt.date() and (u == uid or E.titulo_normal(m["titulo"]) in (E.titulo_normal(r.titulo),)):
                            atendidas.add((u, d))
        vuelta(); vuelta()
        revisar(paso, acc)


@pytest.mark.parametrize("semilla", range(1, 41))
def test_agendas_siempre_congruentes(semilla, tmp_path, monkeypatch):
    _simular(semilla, 35, tmp_path, monkeypatch)
