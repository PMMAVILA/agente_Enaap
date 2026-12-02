"""Puente con Thunderbird: cola persistente, servidor local con clave y complemento que marca leídos."""
import json
import os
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


NODE = pytest.mark.skipif(shutil.which("node") is None, reason="sin Node para ejecutar el complemento")

# Thunderbird simulado para la revision de repetidos. `cuentas` y `mensajes` en JS; `extra` agrega/cambia cosas
# (p. ej. hacer fallar un move). Devuelve (estado del puente, {"movidos": [...], "creadas": [...]}).
_TB = """
const movidos = [], creadas = [];
const D = (s) => new Date(s);
const M = (id, mid, fecha, asunto, de, size, extra) => Object.assign({ id, headerMessageId: mid, date: D(fecha),
  subject: asunto, author: de, size, read: true }, extra || {});
let CUENTAS = [];
let MSG = {};
globalThis.messenger = {
  accounts: { list: async () => CUENTAS },
  folders: { create: async (padre, nombre) => { const id = (padre.id || padre) + "_rev";
                                               creadas.push(id); return { id, name: nombre, subFolders: [] }; } },
  messages: {
    list: async (f) => ({ messages: MSG[f] || [] }),
    continueList: async () => ({ messages: [] }),
    query: async () => ({ messages: [] }), update: async () => {},
    move: async (ids, destino) => { movidos.push([destino.id || destino, ...ids]); },
    delete: async () => { throw new Error("NUNCA se borra"); },
  },
  messageDisplay: { open: async () => {} },
};
"""


def _correr(tmp_path, modo, datos_js, incluir=None, extra_js="", espera=2500):
    import json as _json
    p = Puente(tmp_path)
    assert p.iniciar()
    try:
        if modo == "limpiar":
            p.repetidos = {"estado": "listo", "resultado": {}}
        p.pedir_repetidos(modo, incluir)
        js = zipfile.ZipFile(p.armar_complemento()).read("background.js").decode()
        assert "messages.delete" not in js                      # el complemento no tiene como borrar
        js = js.replace("\nvueltas();", "\nciclo();")
        f = tmp_path / "tb.mjs"
        f.write_text(_TB + datos_js + extra_js + js +
                     f"\nsetTimeout(() => console.log(JSON.stringify({{ movidos, creadas }})), {espera});\n")
        out = subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=60)
        r = _json.loads(out.stdout.strip().splitlines()[-1])
        return p.estado_repetidos(), r, out.stderr
    finally:
        p.detener()


_TRABAJO = """
MSG = {
  f_in: [M(1, "a@x", "2026-08-01T10:00:00Z", "Factura agosto", "Prov <p@x>", 5000),
         M(2, "b@x", "2026-08-02T10:00:00Z", "Solo en bandeja", "Ana <a@x>", 3000),
         M(3, "c@x", "2026-08-03T10:00:00Z", "Mismo id otra fecha", "Ana <a@x>", 3000),
         M(4, "d@x", "2026-08-04T10:00:00Z", "Original", "Ana <a@x>", 3000),
         M(6, "n@x", "2026-12-01T10:00:00Z", "Correo nuevo de hoy", "Jefe <j@x>", 2000, { read: false })],
  f_pro: [M(11, "a@x", "2026-08-01T10:00:00Z", "Factura agosto", "Prov <p@x>", 5000),
          M(13, "c@x", "2026-07-01T10:00:00Z", "Mismo id otra fecha", "Ana <a@x>", 3000),
          M(14, "d@x", "2026-08-04T10:00:00Z", "OTRO asunto", "Ana <a@x>", 3000),
          // el mismo correo dos veces: el sin leer es unos bytes mas grande; se conserva el LEIDO (17)
          M(16, "s@x", "2026-11-19T15:20:00Z", "ALERTA MALA PRACTICA", "Sandra <s@x>", 7010, { read: false }),
          M(17, "s@x", "2026-11-19T15:20:00Z", "ALERTA MALA PRACTICA", "Sandra <s@x>", 7000),
          // mismo id, asunto, remitente y minuto pero tamaño MUY distinto: no es el mismo correo
          M(18, "r@x", "2026-11-20T10:00:00Z", "Reporte diario", "Sistema <s@x>", 2000),
          M(19, "r@x", "2026-11-20T10:00:00Z", "Reporte diario", "Sistema <s@x>", 9000)],
  f_tra: [M(21, "b@x", "2026-08-02T10:00:00Z", "Solo en bandeja", "Ana <a@x>", 3000)],
  // busqueda guardada: muestra correos de la Bandeja (su m.folder es la Bandeja): NO son copias
  f_vir: [M(2, "b@x", "2026-08-02T10:00:00Z", "Solo en bandeja", "Ana <a@x>", 3000, { folder: { id: "f_in" } }),
          M(6, "n@x", "2026-12-01T10:00:00Z", "Correo nuevo de hoy", "Jefe <j@x>", 2000, { folder: { id: "f_in" } })],
  g_in:  [M(31, "g@x", "2026-08-05T10:00:00Z", "Gmail en Recibidos y etiqueta", "X <x@x>", 100),
          M(32, "h@x", "2026-08-06T10:00:00Z", "Gmail repetido en Recibidos", "X <x@x>", 100),
          M(33, "h@x", "2026-08-06T10:00:00Z", "Gmail repetido en Recibidos", "X <x@x>", 100)],
  g_lab: [M(41, "g@x", "2026-08-05T10:00:00Z", "Gmail en Recibidos y etiqueta", "X <x@x>", 100)],
};
CUENTAS = [
  { id: "a1", name: "Trabajo", folders: [
    { id: "f_in", name: "Inbox", path: "/INBOX", type: "inbox", subFolders: [
      { id: "f_pro", name: "Proyectos", path: "/INBOX/Proyectos", subFolders: [] }] },
    { id: "f_vir", name: "Sin leer", path: "/Sin leer", type: "virtual", subFolders: [] },
    { id: "f_tra", name: "Papelera", path: "/Trash", type: "trash", subFolders: [] }] },
  { id: "a2", name: "Gmail", folders: [
    { id: "g_in", name: "Inbox", path: "/INBOX", type: "inbox", subFolders: [] },
    { id: "g_root", name: "[Gmail]", path: "/[Gmail]", subFolders: [
      { id: "g_all", name: "Todos", path: "/[Gmail]/Todos", subFolders: [] }] },
    { id: "g_lab", name: "Clientes", path: "/Clientes", subFolders: [] }] }];
MSG.g_all = MSG.g_in.concat(MSG.g_lab);
"""


@NODE
@pytest.mark.parametrize("modo", ["analizar", "limpiar"])
def test_repetidos_reglas_de_seguridad(tmp_path, modo):
    est, r, err = _correr(tmp_path, modo, _TRABAJO)
    assert est["estado"] == ("listo" if modo == "analizar" else "hecho"), (est, err)
    res = est["resultado"]
    t = next(c for c in res["cuentas"] if c["nombre"] == "Trabajo")
    g = next(c for c in res["cuentas"] if c["nombre"] == "Gmail")
    # Trabajo: la Factura de la Bandeja (ya esta en Proyectos) + la ALERTA repetida en Proyectos. Nada mas:
    # ni el nuevo, ni los de la busqueda guardada, ni los de mismo id con otra fecha/asunto/tamaño.
    assert (t["en_bandeja"], t["dentro"], t["repetidos"]) == (1, 1, 2), t
    # Gmail: estar en Recibidos y en una etiqueta es normal (no cuenta); si cuenta el repetido DENTRO de Recibidos
    assert (g["en_bandeja"], g["dentro"]) == (0, 1), g
    assert est.get("csv") and os.path.exists(est["csv"])            # la lista completa queda en un archivo
    if modo == "analizar":
        assert r == {"movidos": [], "creadas": []}                  # revisar no toca nada
    else:
        movidos = sorted(i for fila in r["movidos"] for i in fila[1:])
        assert movidos == [1, 16, 33] and res["movidos"] == 3 and res["no_movidos"] == 0
        assert {fila[0] for fila in r["movidos"]} == {"f_in_rev", "g_in_rev"}   # a «Repetidos» de SU cuenta


@NODE
def test_repetidos_elegir_que_mover(tmp_path):
    est, r, _ = _correr(tmp_path, "limpiar", _TRABAJO, incluir={"dentro": True, "bandeja": False})
    movidos = sorted(i for fila in r["movidos"] for i in fila[1:])
    assert movidos == [16, 33]                                      # la Factura de la Bandeja se queda


@NODE
def test_repetidos_un_correo_que_ya_no_esta_no_corta_la_limpieza(tmp_path):
    falla = """
const _mover = messenger.messages.move;
messenger.messages.move = async (ids, destino) => {
  if (ids.includes(16)) throw new Error("ya no existe");           // una regla lo movio entretanto
  return _mover(ids, destino);
};
"""
    est, r, err = _correr(tmp_path, "limpiar", _TRABAJO, extra_js=falla)
    assert est["estado"] == "hecho", (est, err)
    movidos = sorted(i for fila in r["movidos"] for i in fila[1:])
    assert movidos == [1, 33] and est["resultado"]["no_movidos"] == 1


@NODE
def test_repetidos_si_no_se_puede_crear_en_la_bandeja_se_crea_en_la_raiz(tmp_path):
    raiz = """
CUENTAS[0].rootFolder = { id: "a1_root", name: "Trabajo", subFolders: CUENTAS[0].folders };
const _crear = messenger.folders.create;
messenger.folders.create = async (padre, nombre) => {
  const id = padre.id || padre;
  if (String(id).startsWith("f_in")) throw new Error("el servidor no deja subcarpetas en INBOX");
  return _crear(padre, nombre);
};
"""
    est, r, err = _correr(tmp_path, "limpiar", _TRABAJO, extra_js=raiz)
    assert est["estado"] == "hecho", (est, err)
    assert "a1_root_rev" in r["creadas"] and any(f[0] == "a1_root_rev" for f in r["movidos"])


@NODE
def test_repetidos_si_enaap_se_cierra_a_mitad_no_se_mueve_nada(tmp_path):
    cerrado = """
const _fetch = globalThis.fetch;
globalThis.fetch = async (url, op) => {
  if (String(url).endsWith("/repetidos")) throw new Error("conexión rechazada");   // Enaap se cerro
  return _fetch(url, op);
};
"""
    est, r, _ = _correr(tmp_path, "limpiar", _TRABAJO, extra_js=cerrado, espera=9000)
    assert r["movidos"] == []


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
def test_revision_con_miles_de_repetidos_llega_entera(tmp_path):  # noqa: E302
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


def test_repetidos_sobrevive_a_reiniciar_enaap(tmp_path):
    p = Puente(tmp_path)
    tid = p.pedir_repetidos("analizar")
    p.repetidos["estado"] = "en_curso"
    p._guardar_repetidos()
    q = Puente(tmp_path)                                   # Enaap se reinicio a mitad
    assert q.estado_repetidos()["estado"] == "en_curso" and q.repetidos["id"] == tid
    assert q._id_tarea == tid                              # el proximo pedido no reutiliza el id


def test_repetidos_thunderbird_cerrado_a_mitad_se_avisa(tmp_path, monkeypatch):
    p = Puente(tmp_path)
    p.pedir_repetidos("analizar")
    p.repetidos["estado"] = "en_curso"
    p._ult_rep -= Puente.ESPERA_MAX + 5                     # sin noticias del complemento
    e = p.estado_repetidos()
    assert e["estado"] == "error" and "dejó de responder" in e["error"]


def test_repetidos_thunderbird_reiniciado_a_mitad_se_avisa(tmp_path):
    p = Puente(tmp_path)
    assert p.iniciar()
    try:
        p.pedir_repetidos("analizar")
        p.repetidos["estado"] = "en_curso"
        p._ult_rep -= 30
        _get(p, p.token)                                    # el complemento vuelve a preguntar: se reinicio
        e = p.estado_repetidos()
        assert e["estado"] == "error" and "reinició" in e["error"]
        # un aviso tardio de esa tarea ya no la revive: el complemento recibe «cancelar»
        req = urllib.request.Request(f"http://127.0.0.1:{p.puerto}/repetidos", method="POST",
                                     data=json.dumps({"token": p.token, "id": e["id"], "estado": "listo"}).encode(),
                                     headers={"Content-Type": "application/json"})
        assert json.loads(urllib.request.urlopen(req, timeout=5).read())["cancelar"] is True
        assert p.estado_repetidos()["estado"] == "error"
    finally:
        p.detener()
