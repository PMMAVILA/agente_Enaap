"""Modulo de actualizaciones: armado del paquete, arranque con la actualizacion (y vuelta atras sola),
busqueda en la carpeta de red y en GitHub (repositorio privado), huella y base."""
import hashlib
import json
import os
import subprocess
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
import firma_enaap  # noqa: E402

# clave de PRUEBA (la real solo existe como secreto de GitHub). La usan tambien los procesos hijos.
PRIV, PUB = firma_enaap.nuevas_claves()
os.environ["ENAAP_CLAVE_PRUEBA"] = PUB


def _firmar(m: dict) -> dict:
    return firma_enaap.firmar({k: v for k, v in m.items() if k != "firma"}, PRIV)


def _armar(tmp_path, numero=None, extra=None):
    """Paquete de actualizacion del codigo actual (con un modulo marcador)."""
    sys.path.insert(0, str(RAIZ / "herramientas"))
    import compilacion
    antes = (RAIZ / "enaap" / "_compilacion.py").read_bytes()
    m = compilacion.armar_actualizacion(tmp_path / "act", "Primera novedad\nSegunda novedad", PRIV)
    assert firma_enaap.verificar(m)
    assert (RAIZ / "enaap" / "_compilacion.py").read_bytes() == antes   # no toca el proyecto (pruebas en paralelo)
    zpath = tmp_path / "act" / "enaap_actualizacion.zip"
    if numero is not None or extra:
        with zipfile.ZipFile(zpath, "a") as z:
            for nombre, texto in (extra or {}).items():
                z.writestr(nombre, texto)
        m["sha256"] = hashlib.sha256(zpath.read_bytes()).hexdigest()
        if numero is not None:
            m["numero"] = numero
        m = _firmar(m)
        (tmp_path / "act" / "actualizacion.json").write_text(json.dumps(m))
    return m, zpath


def test_paquete_solo_codigo(tmp_path):
    m, zpath = _armar(tmp_path)
    nombres = zipfile.ZipFile(zpath).namelist()
    assert "enaap/app.py" in nombres and "enaap/ui/panel.py" in nombres
    assert not any("assets/" in n or "__pycache__" in n or n.endswith(".pyc") for n in nombres)
    assert m["sha256"] == hashlib.sha256(zpath.read_bytes()).hexdigest()
    assert m["notas"] == ["Primera novedad", "Segunda novedad"] and m["numero"] > 0 and m["base"]
    dentro = zipfile.ZipFile(zpath).read("enaap/_compilacion.py").decode()
    assert f"NUMERO = {m['numero']}" in dentro and m["base"] in dentro
    assert zpath.stat().st_size < 3_000_000                       # unos cientos de KB, no el portable


# ------------------------------------------------------------------ arranque (run.py)
_ARRANQUE = r'''
import os, sys, json, importlib.util
sys.path.insert(0, RAIZ)
import run
run._usar_actualizacion()
import enaap
print(json.dumps({"archivo": enaap.__file__, "marca": importlib.util.find_spec("enaap._marca") is not None,
                  "env": os.environ.get("ENAAP_ACTUALIZACION")}))
if os.environ.get("IMPORTAR_TODO"):
    import enaap.app, enaap.ui.panel, enaap.core           # el codigo completo carga desde la actualizacion
    print("ok_todo")
'''


def _arrancar(datos: Path, **env):
    e = dict(os.environ, ENAAP_ACTUALIZACIONES="1", ENAAP_DATOS=str(datos), QT_QPA_PLATFORM="offscreen", **env)
    r = subprocess.run([sys.executable, "-c", _ARRANQUE.replace("RAIZ", repr(str(RAIZ)))], capture_output=True,
                       text=True, timeout=120, env=e, cwd=str(datos))
    assert r.returncode == 0, r.stderr[-1500:]
    lineas = r.stdout.strip().splitlines()
    return json.loads(lineas[0]), lineas


def _instalar(datos: Path, m, zpath, **extra):
    c = datos / "actualizacion"
    c.mkdir(parents=True, exist_ok=True)
    (c / zpath.name).write_bytes(zpath.read_bytes())
    estado = {"activo": {"ficha": m, "archivo": zpath.name}, "arranques_sin_ok": 0}
    estado.update(extra)
    (c / "estado.json").write_text(json.dumps(estado))
    return c / "estado.json"


def test_arranca_con_la_actualizacion(tmp_path):
    m, zpath = _armar(tmp_path, numero=999, extra={"enaap/_marca.py": "X = 1\n"})
    ruta = _instalar(tmp_path, m, zpath)
    r, lineas = _arrancar(tmp_path, IMPORTAR_TODO="1")
    assert r["marca"] and "enaap_actualizacion.zip" in r["archivo"] and r["env"] == "999"
    assert "ok_todo" in lineas
    assert json.loads(ruta.read_text())["arranques_sin_ok"] == 1      # hasta que Enaap confirme que arranco


def test_archivo_danado_se_usa_el_portable(tmp_path):
    m, zpath = _armar(tmp_path, numero=999, extra={"enaap/_marca.py": "X = 1\n"})
    ruta = _instalar(tmp_path, _firmar(dict(m, sha256="0" * 64)), zpath)
    r, _ = _arrancar(tmp_path)
    assert not r["marca"] and "enaap_actualizacion.zip" not in r["archivo"]
    e = json.loads(ruta.read_text())
    assert e["activo"] is None and "incompleto" in e["descartado"]["motivo"]


def test_dos_arranques_fallidos_vuelve_solo_al_portable(tmp_path):
    m, zpath = _armar(tmp_path, numero=999, extra={"enaap/_marca.py": "X = 1\n"})
    ruta = _instalar(tmp_path, m, zpath, arranques_sin_ok=2)
    r, _ = _arrancar(tmp_path)
    assert not r["marca"]
    assert "dos veces" in json.loads(ruta.read_text())["descartado"]["motivo"]


def test_proceso_lector_no_cuenta_como_arranque(tmp_path):
    m, zpath = _armar(tmp_path, numero=999, extra={"enaap/_marca.py": "X = 1\n"})
    ruta = _instalar(tmp_path, m, zpath, arranques_sin_ok=1)
    e = dict(os.environ, ENAAP_ACTUALIZACIONES="1", ENAAP_DATOS=str(tmp_path))
    codigo = _ARRANQUE.replace("RAIZ", repr(str(RAIZ))).replace("import run\n", "import run\nsys.argv.append('--multiprocessing-fork')\n")
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60, env=e, cwd=str(tmp_path))
    assert json.loads(r.stdout.splitlines()[0])["marca"]              # el lector usa el mismo codigo
    assert json.loads(ruta.read_text())["arranques_sin_ok"] == 1     # y no suma intentos


# ------------------------------------------------------------------ buscar / descargar
class _Cfg:
    def __init__(self, red=""):
        self.carpeta_red = red
        self.token_actualizaciones = ""
        self.compartir_actualizaciones = True


@pytest.fixture
def act(tmp_path, monkeypatch):
    import enaap.config as C
    from enaap import actualizar as A
    datos = tmp_path / "datos"
    datos.mkdir()
    monkeypatch.setattr(C, "dir_datos", lambda: datos)
    monkeypatch.setattr(A, "base_portable", lambda: {"numero": 100, "base": "BASE1"})
    monkeypatch.delenv("ENAAP_ACTUALIZACION", raising=False)
    return A


def _a_la_red(tmp_path, m, zpath):
    red = tmp_path / "red" / "_enaap_actualizaciones" / "estable"
    red.mkdir(parents=True)
    (red / zpath.name).write_bytes(zpath.read_bytes())
    (red / "actualizacion.json").write_text(json.dumps(m))
    return tmp_path / "red"


def test_desde_la_carpeta_de_red(tmp_path, act):
    m, zpath = _armar(tmp_path, numero=500)
    m = _firmar(dict(m, base="BASE1"))
    cfg = _Cfg(str(_a_la_red(tmp_path, m, zpath)))
    n, que = act.buscar(cfg)
    assert que == "nueva" and n.origen == "red" and n.numero == 500
    act.descargar(cfg, n)
    e = act.estado()
    assert e["activo"]["ficha"]["numero"] == 500 and (act.carpeta() / e["activo"]["archivo"]).exists()
    assert act.buscar(cfg) == (None, "Enaap está al día.")             # ya instalada: no se vuelve a bajar
    assert "Segunda novedad" in n.notas


def test_base_distinta_pide_el_portable(tmp_path, act):
    m, zpath = _armar(tmp_path, numero=500)
    m = _firmar(dict(m, base="OTRA"))
    cfg = _Cfg(str(_a_la_red(tmp_path, m, zpath)))
    n, que = act.buscar(cfg)
    assert que == "requiere_portable"
    with pytest.raises(ValueError):
        act.descargar(cfg, n)
    assert not act.estado().get("activo")


def test_huella_incorrecta_no_instala(tmp_path, act):
    m, zpath = _armar(tmp_path, numero=500)
    m = _firmar(dict(m, base="BASE1", sha256="f" * 64))
    cfg = _Cfg(str(_a_la_red(tmp_path, m, zpath)))
    n, _ = act.buscar(cfg)
    with pytest.raises(ValueError):
        act.descargar(cfg, n)
    assert not act.estado().get("activo")


def test_mas_vieja_que_el_portable_no_se_ofrece(tmp_path, act):
    m, zpath = _armar(tmp_path, numero=50)
    m = _firmar(dict(m, base="BASE1"))
    cfg = _Cfg(str(_a_la_red(tmp_path, m, zpath)))
    assert act.buscar(cfg)[0] is None


def _github_simulado(m, zbytes, token="PAT123", canales=("estable",)):
    estado = {"auth_en_descarga": False}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _r(self, codigo, cuerpo=b"", tipo="application/json", extra=None):
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):
            base = f"http://127.0.0.1:{self.server.server_port}"
            if self.path.startswith("/s3/"):                     # servidor de descargas: SIN el permiso
                estado["auth_en_descarga"] |= bool(self.headers.get("Authorization"))
                cuerpo = zbytes if self.path.endswith("zip") else json.dumps(m).encode()
                return self._r(200, cuerpo, "application/octet-stream")
            if self.headers.get("Authorization") != f"Bearer {token}":
                return self._r(401, b'{"message":"Bad credentials"}')
            canal = self.path.rsplit("-", 1)[-1]
            if self.path.startswith("/repos/BDMDY/agente_Enaap/releases/tags/actualizacion-") and canal in canales:
                return self._r(200, json.dumps({"assets": [
                    {"name": "actualizacion.json", "url": f"{base}/assets/1"},
                    {"name": "enaap_actualizacion.zip", "url": f"{base}/assets/2"}]}).encode())
            if self.path in ("/assets/1", "/assets/2"):
                destino = "/s3/ficha.json" if self.path.endswith("1") else "/s3/paquete.zip"
                return self._r(302, extra={"Location": base + destino})
            return self._r(404)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, estado


def test_desde_github_privado_y_comparte_con_el_equipo(tmp_path, act):
    m, zpath = _armar(tmp_path, numero=700)
    m = _firmar(dict(m, base="BASE1"))
    srv, est = _github_simulado(m, zpath.read_bytes())
    try:
        red = tmp_path / "red"
        red.mkdir()
        cfg = _Cfg(str(red))
        act.guardar_permiso(cfg, "PAT123")
        assert cfg.token_actualizaciones and "PAT123" not in cfg.token_actualizaciones
        assert act.leer_permiso(cfg) == "PAT123"
        n, que = act.buscar(cfg, api=f"http://127.0.0.1:{srv.server_port}")
        assert que == "nueva" and n.origen == "github"
        act.descargar(cfg, n)
        assert act.estado()["activo"]["ficha"]["numero"] == 700
        assert not est["auth_en_descarga"]                        # el permiso no viaja al servidor de descargas
        compartida = json.loads((red / "_enaap_actualizaciones" / "estable" / "actualizacion.json").read_text())
        assert compartida["numero"] == 700                       # el equipo la recibe por la carpeta de red
    finally:
        srv.shutdown()


def test_permiso_invalido_avisa(tmp_path, act):
    m, zpath = _armar(tmp_path, numero=700)
    srv, _ = _github_simulado(m, zpath.read_bytes())
    try:
        cfg = _Cfg()
        act.guardar_permiso(cfg, "OTRO")
        n, msg = act.buscar(cfg, api=f"http://127.0.0.1:{srv.server_port}")
        assert n is None and "401" in msg and "permiso" in msg
    finally:
        srv.shutdown()


def test_confirmar_arranque_y_volver_al_portable(tmp_path, act, monkeypatch):
    m, zpath = _armar(tmp_path, numero=500)
    m = _firmar(dict(m, base="BASE1"))
    cfg = _Cfg(str(_a_la_red(tmp_path, m, zpath)))
    act.descargar(cfg, act.buscar(cfg)[0])
    e = act.estado()
    e["arranques_sin_ok"] = 1
    act._guardar_estado(e)
    monkeypatch.setenv("ENAAP_ACTUALIZACION", "500")
    act.marcar_arranque_ok()
    assert act.estado()["arranques_sin_ok"] == 0
    assert act.version_actual()["origen"] == "actualizacion"
    act.volver_al_portable()
    assert act.estado()["activo"] is None and act.estado()["anterior"]["ficha"]["numero"] == 500


def test_huella_de_base_igual_en_windows_y_linux(tmp_path, monkeypatch):
    """Windows clona los archivos de texto con CRLF: la huella no debe cambiar por eso (si no, cada
    actualizacion armada en Linux pediria el portable completo)."""
    import shutil
    sys.path.insert(0, str(RAIZ / "herramientas"))
    import compilacion
    original = compilacion.huella_base()
    copia = tmp_path / "repo"
    shutil.copytree(RAIZ / "enaap" / "assets", copia / "enaap" / "assets")
    req = (RAIZ / "requirements.txt").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    (copia / "requirements.txt").write_bytes(req)
    for f in (copia / "enaap" / "assets").rglob("*"):
        if f.is_file() and b"\0" not in f.read_bytes()[:4096]:
            f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    monkeypatch.setattr(compilacion, "RAIZ", copia)
    assert compilacion.huella_base() == original


@pytest.mark.parametrize("caso", ["claro", "medianoche", "con_actualizacion"])
def test_enaap_arranca_completo(tmp_path, caso):
    """Abre Enaap ENTERO (App, panel y todas sus secciones) como lo hace el .exe. Un error al iniciar (como el
    del temporizador de actualizaciones) hace fallar esta prueba antes de compilar."""
    datos = tmp_path / "datos"
    datos.mkdir()
    cfg = {"nombre": "Prueba", "configurado": True, "perfil": "supervisor", "buscar_actualizaciones": False,
           "tema": "medianoche" if caso == "medianoche" else "claro", "ventana_integrada": True}
    (datos / "config.json").write_text(json.dumps(cfg))
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", ENAAP_DATOS=str(datos))
    if caso == "con_actualizacion":
        m, zpath = _armar(tmp_path, numero=999)
        _instalar(datos, m, zpath)
        env["ENAAP_ACTUALIZACIONES"] = "1"
    salida = tmp_path / "r.json"
    r = subprocess.run([sys.executable, str(RAIZ / "run.py"), "--prueba-arranque", str(salida)], env=env,
                       capture_output=True, text=True, timeout=120, cwd=str(tmp_path))
    resultado = json.loads(salida.read_text()) if salida.exists() else {"ok": False, "error": r.stderr[-2000:]}
    assert r.returncode == 0 and resultado["ok"], resultado.get("error")
    if caso == "con_actualizacion":
        e = json.loads((datos / "actualizacion" / "estado.json").read_text())
        assert e["activo"]["ficha"]["numero"] == 999 and e["arranques_sin_ok"] == 0   # arranco con ella y lo confirmo


def test_el_repositorio_guarda_los_datos_de_desarrollo():
    """enaap/_compilacion.py se escribe SOLO en la compilacion; en el repositorio queda en 0."""
    from enaap import _compilacion as C
    import importlib
    importlib.reload(C)
    assert (C.NUMERO, C.COMMIT, C.BASE) == (0, "", "")


# ------------------------------------------------------------------ firma y canales
def test_sin_firma_o_alterada_no_se_ofrece(tmp_path, act):
    """Alguien deja en la carpeta de red una actualizacion sin firmar, o cambia una firmada: se ignora."""
    m, zpath = _armar(tmp_path, numero=500)
    sin_firma = {k: v for k, v in _firmar(dict(m, base="BASE1")).items() if k != "firma"}
    cfg = _Cfg(str(_a_la_red(tmp_path, sin_firma, zpath)))
    n, msg = act.buscar(cfg)
    assert n is None and "sin firma" in msg
    alterada = dict(_firmar(dict(m, base="BASE1")), numero=501)          # firmada, y luego modificada
    (tmp_path / "red" / "_enaap_actualizaciones" / "estable" / "actualizacion.json").write_text(json.dumps(alterada))
    assert act.buscar(cfg)[0] is None
    with pytest.raises(ValueError):                                     # tampoco se instala a la fuerza
        act.descargar(cfg, act.Novedad(alterada, "red", ruta_red=tmp_path / "red" / "_enaap_actualizaciones" / "estable"))
    assert not act.estado().get("activo")


def test_codigo_cambiado_con_ficha_valida_no_se_instala(tmp_path, act):
    """La ficha es valida, pero el ZIP de la carpeta fue reemplazado: la huella no coincide."""
    m, zpath = _armar(tmp_path, numero=500)
    m = _firmar(dict(m, base="BASE1"))
    red = _a_la_red(tmp_path, m, zpath)
    with zipfile.ZipFile(red / "_enaap_actualizaciones" / "estable" / zpath.name, "a") as z:
        z.writestr("enaap/malicioso.py", "print('no')\n")
    cfg = _Cfg(str(red))
    n, que = act.buscar(cfg)
    with pytest.raises(ValueError):
        act.descargar(cfg, n)
    assert not act.estado().get("activo")


def test_run_py_no_carga_una_instalada_sin_firma(tmp_path):
    """Aunque alguien deje en datos/ una actualizacion «activa» sin firma, el arranque no la usa."""
    m, zpath = _armar(tmp_path, numero=999, extra={"enaap/_marca.py": "X = 1\n"})
    sin_firma = {k: v for k, v in m.items() if k != "firma"}
    ruta = _instalar(tmp_path, sin_firma, zpath)
    r, _ = _arrancar(tmp_path)
    assert not r["marca"]
    assert "firma" in json.loads(ruta.read_text())["descartado"]["motivo"]


def test_canales(tmp_path, act):
    m_est, z_est = _armar(tmp_path / "e", numero=500)
    m_pru, z_pru = _armar(tmp_path / "p", numero=600)
    red = tmp_path / "red" / "_enaap_actualizaciones"
    for canal, m, z in (("estable", _firmar(dict(m_est, base="BASE1", canal="estable")), z_est),
                        ("pruebas", _firmar(dict(m_pru, base="BASE1", canal="pruebas")), z_pru)):
        (red / canal).mkdir(parents=True)
        (red / canal / z.name).write_bytes(z.read_bytes())
        (red / canal / "actualizacion.json").write_text(json.dumps(m))
    equipo = _Cfg(str(tmp_path / "red"))
    assert act.buscar(equipo)[0].numero == 500                        # el equipo (estable) no ve pruebas
    yo = _Cfg(str(tmp_path / "red"))
    yo.canal_actualizaciones = "pruebas"
    n, _ = act.buscar(yo)
    assert n.numero == 600 and n.canal == "pruebas"                   # pruebas recibe lo nuevo antes


def test_compartir_ambos_canales_en_la_red(tmp_path, act):
    m, zpath = _armar(tmp_path, numero=800)
    m = _firmar(dict(m, base="BASE1"))
    srv, _ = _github_simulado(m, zpath.read_bytes(), canales=("estable", "pruebas"))
    try:
        cfg = _Cfg(str(tmp_path / "red"))
        (tmp_path / "red").mkdir()
        act.guardar_permiso(cfg, "PAT123")
        hechos = act.compartir_canales(cfg, api=f"http://127.0.0.1:{srv.server_port}")
        assert sorted(hechos) == ["estable", "pruebas"]
        for canal in ("estable", "pruebas"):
            f = json.loads((tmp_path / "red" / "_enaap_actualizaciones" / canal / "actualizacion.json").read_text())
            assert f["numero"] == 800 and firma_enaap.verificar(f)
        assert act.compartir_canales(cfg, api=f"http://127.0.0.1:{srv.server_port}") == []   # ya estaban
    finally:
        srv.shutdown()


def test_compilacion_no_publica_sin_firma(tmp_path, monkeypatch):
    sys.path.insert(0, str(RAIZ / "herramientas"))
    import compilacion
    monkeypatch.delenv("ENAAP_FIRMA", raising=False)
    assert compilacion.main(["actualizacion", str(tmp_path / "x")]) == 3
    assert not (tmp_path / "x" / "actualizacion.json").exists()
    monkeypatch.setenv("ENAAP_FIRMA", PRIV)
    monkeypatch.setenv("CANAL", "pruebas")
    assert compilacion.main(["actualizacion", str(tmp_path / "x")]) == 0
    f = json.loads((tmp_path / "x" / "actualizacion.json").read_text())
    assert firma_enaap.verificar(f) and f["canal"] == "pruebas"
