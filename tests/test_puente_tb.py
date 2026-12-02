"""Puente con Thunderbird: cola persistente, servidor local con clave y complemento que marca leídos."""
import json
import shutil
import subprocess
import urllib.request
import zipfile

import pytest

from enaap.puente_tb import MAX_INTENTOS, VERSION, Puente


def _get(p, token):
    with urllib.request.urlopen(f"http://127.0.0.1:{p.puerto}/pendientes?token={token}&v=1.0", timeout=3) as r:
        return json.loads(r.read())


def _post(p, datos):
    req = urllib.request.Request(f"http://127.0.0.1:{p.puerto}/hecho", data=json.dumps(datos).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.loads(r.read())


def test_cola_servidor_y_clave(tmp_path):
    p = Puente(tmp_path)
    assert p.iniciar()
    try:
        p.marcar_leido("<abc@mail.gmail.com>")
        p.marcar_leido("<xyz@outlook.com>")
        assert not p.conectado
        d = _get(p, p.token)
        assert set(d["leer"]) == {"<abc@mail.gmail.com>", "<xyz@outlook.com>"} and p.conectado
        with pytest.raises(urllib.error.HTTPError):
            _get(p, "otra-clave")
        _post(p, {"token": p.token, "leer": ["<abc@mail.gmail.com>"], "no_encontrados": ["<xyz@outlook.com>"]})
        assert list(p.leer) == ["<xyz@outlook.com>"] and p.leer["<xyz@outlook.com>"] == 1
        for _ in range(MAX_INTENTOS):
            _post(p, {"token": p.token, "no_encontrados": ["<xyz@outlook.com>"]})
        assert not p.leer                              # no se reintenta para siempre
    finally:
        p.detener()
    # la cola y la clave sobreviven a un reinicio (Thunderbird cerrado: se marcan al abrirlo)
    p.marcar_leido("<pendiente@x>")
    p2 = Puente(tmp_path)
    assert "<pendiente@x>" in p2.leer and p2.token == p.token


def test_complemento_valido(tmp_path):
    p = Puente(tmp_path)
    p.puerto = 47616
    xpi = p.armar_complemento()
    with zipfile.ZipFile(xpi) as z:
        man = json.loads(z.read("manifest.json"))
        js = z.read("background.js").decode()
    assert man["applications"]["gecko"]["id"] == "enaap@agente-enaap"
    assert "messagesUpdate" in man["permissions"] and "http://127.0.0.1/*" in man["permissions"]
    assert p.token in js and "47616" in js
    perfil = tmp_path / "perfil"
    perfil.mkdir()
    assert p.instalar_en_perfiles([perfil]) == [perfil]
    assert (perfil / "extensions" / "enaap@agente-enaap.xpi").exists()


@pytest.mark.skipif(shutil.which("node") is None, reason="sin Node para ejecutar el complemento")
def test_el_complemento_marca_leidos_con_un_thunderbird_simulado(tmp_path):
    p = Puente(tmp_path)
    assert p.iniciar()
    try:
        p.marcar_leido("<uno@gmail.com>", "Proyectos")
        p.marcar_leido("<falta@x>")
        js = zipfile.ZipFile(p.armar_complemento()).read("background.js").decode()
        assert "vueltas();" in js and "setInterval" not in js       # nunca dos vueltas encimadas
        js = js.replace("\nvueltas();", "\nciclo();")
        simulado = """
const actualizados = [];
globalThis.messenger = {
  accounts: { list: async () => [{ id: "a1", folders: [
    { id: "f1", name: "Inbox", path: "/INBOX", type: "inbox", subFolders: [
      { id: "f2", name: "Proyectos", path: "/INBOX/Proyectos", subFolders: [] }] },
    { id: "f3", name: "Sent", path: "/Sent", type: "sent", subFolders: [] }] }] },
  messages: {
    query: async (q) => {
      if (q.folderId === undefined) throw new Error("busqueda en todo Thunderbird: se congela");
      if (q.folderId === "f3") throw new Error("no debia buscar en Enviados");
      return { messages: q.headerMessageId === "uno@gmail.com" && q.folderId === "f2" ? [{ id: 7, read: false }] : [] };
    },
    continueList: async () => ({ messages: [] }),
    update: async (id, props) => { actualizados.push([id, props.read]); },
  },
  messageDisplay: { open: async () => {} },
};
""" + js + """
setTimeout(() => { console.log(JSON.stringify(actualizados)); }, 1500);
"""
        f = tmp_path / "prueba.mjs"
        f.write_text(simulado)
        out = subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=20)
        assert out.stdout.strip() == "[[7,true]]", out.stderr
        assert "<uno@gmail.com>" not in p.leer and p.leer.get("<falta@x>") == 1
    finally:
        p.detener()


def test_dos_puentes_no_comparten_puerto(tmp_path):
    a, b = Puente(tmp_path / "a"), Puente(tmp_path / "b")
    assert a.iniciar() and b.iniciar()
    try:
        assert a.puerto != b.puerto                     # cada uno responde con su propia clave
        assert _get(b, b.token) == {"leer": [], "abrir": [], "carpetas": {}}
    finally:
        a.detener()
        b.detener()


def test_instalar_complemento_desde_el_nucleo(tmp_path, monkeypatch):
    """El botón «Instalar en Thunderbird» de Configuración (antes fallaba: «name 'Path' is not defined»)."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication
    _app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841
    import enaap.config as cfgmod
    import enaap.puente_tb as PT
    from enaap.config import Config
    from enaap.core import Nucleo
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    import enaap.core as core
    monkeypatch.setattr(core, "dir_datos", lambda: tmp_path)
    monkeypatch.setattr(PT, "_PUENTE", None)
    n = Nucleo(Config(usuario="sup", nombre="Paola", perfil="supervisor", carpeta_red=""))
    perfil = tmp_path / "perfil_tb"
    perfil.mkdir()
    monkeypatch.setattr(n, "perfiles_thunderbird", lambda: [perfil])
    try:
        xpi, perfiles = n.instalar_complemento_tb()
        assert xpi.exists() and perfiles == [perfil]
        assert (perfil / "extensions" / "enaap@agente-enaap.xpi").exists()
    finally:
        if PT._PUENTE is not None:
            PT._PUENTE.detener()


def test_escritura_segura_reintenta_y_no_choca_entre_hilos(tmp_path, monkeypatch):
    """WinError 5: dos hilos usaban el mismo temporal y un reemplazo bloqueado no se reintentaba."""
    import os
    import threading
    from enaap import archivos
    from enaap.models import Recordatorio
    from enaap.storage import AlmacenLocal
    destino = tmp_path / "x.json"
    reales, fallos = os.replace, {"n": 2}

    def replace_bloqueado(a, b):
        if fallos["n"]:
            fallos["n"] -= 1
            raise PermissionError(5, "Acceso denegado")
        return reales(a, b)
    monkeypatch.setattr(archivos.os, "replace", replace_bloqueado)
    archivos.escribir_texto(destino, "hola")
    assert destino.read_text() == "hola" and not list(tmp_path.glob(".*.tmp"))
    monkeypatch.setattr(archivos.os, "replace", reales)
    al = AlmacenLocal(tmp_path / "recordatorios.json")
    hilos = [threading.Thread(target=lambda i=i: al.upsert(Recordatorio(titulo=f"t{i}", id=f"id{i}")))
             for i in range(20)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert len(al.todos()) == 20                       # ninguna escritura se pierde ni falla


def test_pocos_por_vuelta_y_actualiza_el_instalado(tmp_path):
    import json as _json
    import urllib.request
    p = Puente(tmp_path)
    assert p.iniciar()
    try:
        for i in range(30):
            p.marcar_leido(f"<m{i}@x>", "INBOX")
        d = _get(p, p.token)
        assert len(d["leer"]) == 5 and d["carpetas"]["<m0@x>"] == "INBOX"
        # no encontrados: pasan al final de la cola y no tapan a los demas
        req = urllib.request.Request(f"http://127.0.0.1:{p.puerto}/hecho", method="POST",
                                     data=_json.dumps({"token": p.token, "no_encontrados": d["leer"]}).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5).read()
        assert _get(p, p.token)["leer"][0] == "<m5@x>"
    finally:
        p.detener()
    perfil = tmp_path / "perfil"
    viejo = perfil / "extensions" / "enaap@agente-enaap.xpi"
    viejo.parent.mkdir(parents=True)
    with zipfile.ZipFile(viejo, "w") as z:
        z.writestr("manifest.json", _json.dumps({"version": "1.0"}))
    otro = tmp_path / "otro"
    otro.mkdir()
    assert p.actualizar_instalados([perfil, otro]) == [perfil]
    assert _json.loads(zipfile.ZipFile(viejo).read("manifest.json"))["version"] == VERSION
    assert not (otro / "extensions").exists()                  # donde no estaba, no se instala
    assert p.actualizar_instalados([perfil]) == []


@pytest.mark.skipif(shutil.which("node") is None, reason="sin Node para ejecutar el complemento")
@pytest.mark.parametrize("modo", ["analizar", "limpiar"])
def test_repetidos_de_la_bandeja(tmp_path, modo):
    """Solo es repetido el MISMO correo (Message-ID, fecha, asunto, remitente y copia completa) que esta en otra
    carpeta. Analizar no toca nada; limpiar MUEVE a «Repetidos (Enaap)» de la misma cuenta. NUNCA borra."""
    import json as _json
    p = Puente(tmp_path)
    assert p.iniciar()
    try:
        if modo == "limpiar":
            p.repetidos = {"estado": "listo", "resultado": {}}
        p.pedir_repetidos(modo)
        js = zipfile.ZipFile(p.armar_complemento()).read("background.js").decode()
        assert "messages.delete" not in js                      # el complemento no tiene como borrar
        js = js.replace("\nvueltas();", "\nciclo();")
        simulado = """
const movidos = [];
const creadas = [];
const D = (s) => new Date(s);
const M = (id, mid, fecha, asunto, de, size) => ({ id, headerMessageId: mid, date: D(fecha), subject: asunto,
                                                  author: de, size, read: true });
const MSG = {
  f_in: [M(1, "a@x", "2026-08-01T10:00:00Z", "Factura agosto", "Prov <p@x>", 5000),
         M(2, "b@x", "2026-08-02T10:00:00Z", "Solo en bandeja", "Ana <a@x>", 3000),
         M(3, "c@x", "2026-08-03T10:00:00Z", "Mismo id otra fecha", "Ana <a@x>", 3000),
         M(4, "d@x", "2026-08-04T10:00:00Z", "Original", "Ana <a@x>", 3000),
         M(5, "e@x", "2026-08-05T10:00:00Z", "Copia cortada", "Ana <a@x>", 9000),
         M(6, "n@x", "2026-12-01T10:00:00Z", "Correo nuevo de hoy", "Jefe <j@x>", 2000)],
  f_pro: [M(11, "a@x", "2026-08-01T10:00:00Z", "Factura agosto", "Prov <p@x>", 5000),
          Object.assign(M(16, "s@x", "2026-11-19T15:20:00Z", "ALERTA MALA PRACTICA", "Sandra <s@x>", 7000), { read: false }),
          M(17, "s@x", "2026-11-19T15:20:00Z", "ALERTA MALA PRACTICA", "Sandra <s@x>", 7000),
          M(18, "t@x", "2026-11-20T10:00:00Z", "Mismo id, otro asunto", "Sandra <s@x>", 7000),
          M(19, "t@x", "2026-11-20T10:00:00Z", "Asunto distinto", "Sandra <s@x>", 7000),
          M(13, "c@x", "2026-07-01T10:00:00Z", "Mismo id otra fecha", "Ana <a@x>", 3000),
          M(14, "d@x", "2026-08-04T10:00:00Z", "OTRO asunto", "Ana <a@x>", 3000),
          M(15, "e@x", "2026-08-05T10:00:00Z", "Copia cortada", "Ana <a@x>", 1200)],
  f_tra: [M(21, "b@x", "2026-08-02T10:00:00Z", "Solo en bandeja", "Ana <a@x>", 3000)],
  g_in:  [M(31, "g@x", "2026-08-05T10:00:00Z", "Gmail", "X <x@x>", 100)],
  g_lab: [M(41, "g@x", "2026-08-05T10:00:00Z", "Gmail", "X <x@x>", 100)],
};
const bandejaT = { id: "f_in", name: "Inbox", path: "/INBOX", type: "inbox", subFolders: [
  { id: "f_pro", name: "Proyectos", path: "/INBOX/Proyectos", subFolders: [] }] };
const bandejaG = { id: "g_in", name: "Inbox", path: "/INBOX", type: "inbox", subFolders: [] };
globalThis.messenger = {
  accounts: { list: async () => [
    { id: "a1", name: "Trabajo", folders: [bandejaT,
      { id: "f_tra", name: "Papelera", path: "/Trash", type: "trash", subFolders: [] }] },
    { id: "a2", name: "Gmail", folders: [bandejaG,
      { id: "g_root", name: "[Gmail]", path: "/[Gmail]", subFolders: [
        { id: "g_lab", name: "Clientes", path: "/Clientes", subFolders: [] }] }] }] },
  folders: { create: async (padre, nombre) => { const f = { id: padre.id + "_rev", name: nombre, subFolders: [] };
                                                creadas.push(f.id); return f; } },
  messages: {
    list: async (f) => ({ messages: MSG[f] || [] }),
    continueList: async () => ({ messages: [] }),
    query: async () => ({ messages: [] }),
    update: async () => {},
    move: async (ids, destino) => { movidos.push([destino.id || destino, ...ids]); },
    delete: async () => { throw new Error("NUNCA se borra"); },
  },
  messageDisplay: { open: async () => {} },
};
""" + js + """
setTimeout(() => { console.log(JSON.stringify({ movidos, creadas })); }, 2500);
"""
        f = tmp_path / "prueba.mjs"
        f.write_text(simulado)
        out = subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=30)
        r = _json.loads(out.stdout.strip().splitlines()[-1])
        est = p.estado_repetidos()
        assert est["estado"] == ("listo" if modo == "analizar" else "hecho"), (est, out.stderr)
        res = est["resultado"]
        trabajo = next(c for c in res["cuentas"] if c["nombre"] == "Trabajo")
        # en la Bandeja: la Factura (ya esta en Proyectos); dentro de Proyectos: la ALERTA repetida (se queda
        # la LEIDA, id 17); «Mismo id, otro asunto» no es el mismo correo
        assert trabajo["repetidos"] == 2 and trabajo["en_bandeja"] == 1 and trabajo["dentro"] == 1
        assert trabajo["por_carpeta"] == {"Inbox": 1, "Proyectos": 1} and trabajo["bandeja"] == 6
        assert sorted(x["asunto"] for x in res["lista"]) == ["ALERTA MALA PRACTICA", "Factura agosto", "Gmail"]
        if modo == "analizar":
            assert r == {"movidos": [], "creadas": []}             # revisar no toca nada
        else:
            # solo la Factura (Trabajo) y el de Gmail; a la carpeta de revision de SU cuenta
            assert r["movidos"] == [["f_in_rev", 16, 1], ["g_in_rev", 31]] and res["movidos"] == 3
    finally:
        p.detener()


def test_limpiar_exige_revisar_antes(tmp_path):
    p = Puente(tmp_path)
    with pytest.raises(ValueError):
        p.pedir_repetidos("limpiar")


def test_complemento_se_arma_aunque_el_anterior_este_bloqueado(tmp_path, monkeypatch):
    """Windows a veces no deja reemplazar el .xpi anterior (Errno 22 / acceso denegado): se usa otro nombre."""
    import enaap.archivos as A
    p = Puente(tmp_path)
    real = A.os.replace
    bloqueado = str(tmp_path / "complemento_thunderbird" / "enaap_thunderbird.xpi")

    def replace(src, dst):
        if str(dst) == bloqueado:
            raise OSError(22, "Invalid argument")
        return real(src, dst)
    monkeypatch.setattr(A.os, "replace", replace)
    monkeypatch.setattr(A.time, "sleep", lambda *_: None)
    ruta = p.armar_complemento()
    assert ruta.exists() and str(ruta) != bloqueado
    assert zipfile.ZipFile(ruta).read("manifest.json")


@pytest.mark.skipif(shutil.which("node") is None, reason="sin Node para ejecutar el complemento")
def test_revision_con_miles_de_repetidos_llega_entera(tmp_path):
    """Con miles de repetidos el resultado pasa de 2 MB: antes se perdia y la ventana quedaba en «revisando»."""
    p = Puente(tmp_path)
    assert p.iniciar()
    try:
        p.pedir_repetidos("analizar")
        js = zipfile.ZipFile(p.armar_complemento()).read("background.js").decode().replace("\nvueltas();", "\nciclo();")
        simulado = """
const N = 9000;
const lista = [];
for (let i = 0; i < N; i++) {
  const base = { headerMessageId: `m${i}@empresa.pe`, date: new Date(Date.UTC(2026, 10, 1, 8, 0) + i * 60000),
                 subject: `Re: VALIDACION Y CORRECCION DE CONTRATO numero ${i} con un asunto bastante largo`,
                 author: "'SANDRA MARIA VELA RODRIGUEZ' <sandra.vela@empresa.pe>", size: 40000 };
  lista.push(Object.assign({ id: 2 * i, read: true }, base), Object.assign({ id: 2 * i + 1, read: false }, base));
}
globalThis.messenger = {
  accounts: { list: async () => [{ id: "a1", name: "piero@empresa.pe", folders: [
    { id: "in", name: "Inbox", type: "inbox", subFolders: [{ id: "sv", name: "SANDRA VELA", subFolders: [] }] }] }] },
  messages: {
    list: async (f) => (f === "sv" ? { messages: lista } : { messages: [] }),
    continueList: async () => ({ messages: [] }), query: async () => ({ messages: [] }), update: async () => {},
  },
  messageDisplay: { open: async () => {} },
};
""" + js
        f = tmp_path / "grande.mjs"
        f.write_text(simulado)
        subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=60)
        est = p.estado_repetidos()
        assert est["estado"] == "listo", est.get("progreso")
        c = est["resultado"]["cuentas"][0]
        assert c["dentro"] == 9000 and len(est["resultado"]["lista"]) == 9000
    finally:
        p.detener()
