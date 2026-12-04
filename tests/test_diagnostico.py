"""«Estado de Enaap»: cada parte informa como salio su ultima vuelta; avisa una vez si falla seguido; el
diagnostico exportado no lleva datos personales."""
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from enaap import diagnostico as D  # noqa: E402


def setup_function(_):
    D.limpiar()


def test_avisa_una_sola_vez_al_tercer_fallo():
    assert D.registrar("Correo", True, "ok") is False
    avisos = [D.registrar("Correo", False, f"falla {i}") for i in range(5)]
    assert avisos == [False, False, True, False, False]
    e = D.estado()["Correo"]
    assert e["fallos"] == 5 and not e["ok"] and e["ultima_ok"] and e["detalle"] == "falla 4"
    D.registrar("Correo", True, "volvió")
    assert D.estado()["Correo"]["fallos"] == 0
    assert [x["detalle"] for x in D.errores_recientes()[:2]] == ["falla 4", "falla 3"]


def test_exportar_sin_datos_personales(tmp_path, monkeypatch):
    import enaap.config as C
    from enaap.config import Config
    monkeypatch.setattr(C, "dir_datos", lambda: tmp_path)
    (tmp_path / "enaap.log").write_text("linea de registro\n")
    (tmp_path / "recordatorios.json").write_text('[{"titulo": "secreto"}]')
    cfg = Config(usuario="u", nombre="Ana")
    cfg.token_actualizaciones = "dpapi:XYZ"
    cfg.mis_correos = ["ana@empresa.pe"]
    D.registrar("Carpeta de red", False, "No encuentro la carpeta")
    z = zipfile.ZipFile(D.exportar(tmp_path / "diag.zip", cfg))
    nombres = z.namelist()
    assert "recordatorios.json" not in nombres and "enaap.log" in nombres
    c = json.loads(z.read("config_sin_datos_sensibles.json"))
    assert c["token_actualizaciones"] == "(oculto)" and c["mis_correos"] == "(oculto)"
    est = json.loads(z.read("estado.json"))
    assert est["componentes"]["Carpeta de red"]["detalle"] == "No encuentro la carpeta"
    assert "secreto" not in z.read("estado.json").decode()


def test_el_nucleo_anota_y_avisa(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.dirname(__file__))
    from test_espejo import _nucleo
    import threading
    n = _nucleo(tmp_path, monkeypatch)
    dichos = []
    n.decir.connect(lambda t, s: dichos.append(t))

    class _Ya:
        def __init__(self, target=None, **k):
            self.t = target

        def start(self):
            self.t()
    monkeypatch.setattr(threading, "Thread", _Ya)
    monkeypatch.setattr(n, "perfiles_thunderbird", lambda: [])
    n.cfg.agenda_thunderbird = True
    for _ in range(3):
        n.refrescar_agenda_thunderbird()
    e = D.estado()["Agenda de Thunderbird"]
    assert not e["ok"] and "perfil" in e["detalle"] and e["fallos"] == 3
    assert len(dichos) == 1 and "Estado de Enaap" in dichos[0]
    n._espejar_externos()
    assert D.estado()["Sincronizar agendas"]["ok"]


def test_la_seccion_se_muestra():
    raiz = Path(__file__).resolve().parent.parent
    codigo = r'''
import os, tempfile; os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
tmp = Path(tempfile.mkdtemp())
import enaap.config as C
C.dir_datos = lambda: tmp
from PySide6.QtWidgets import QApplication
app = QApplication([])
from enaap import diagnostico as D
D.registrar("Correo", False, "No pude leer: buzón ocupado")
D.registrar("Google Calendar", True, "12 eventos")
from enaap.config import Config
from enaap.ui.ajustes import FormAjustes
f = FormAjustes(Config(usuario="u", nombre="Ana", perfil="supervisor"))
f.show(); f.ir_a_seccion("estado"); app.processEvents()
f._pintar_estado()
textos = [f.t_estado.item(i, 0).text() + "|" + f.t_estado.item(i, 1).text() for i in range(f.t_estado.rowCount())]
assert "Correo|⚠️ Falla (1 seguidas)" in textos and "Google Calendar|✅ Bien" in textos, textos
assert "buzón ocupado" in f.l_errores.text()
f._pintar_estado()
assert not f._sucio, "refrescar el estado no debe marcar «cambios sin guardar»"
print("ok")
'''
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=120, cwd=str(raiz))
    assert r.returncode == 0 and "ok" in r.stdout, r.stderr[-1500:]
