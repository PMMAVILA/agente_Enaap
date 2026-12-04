"""La interfaz nunca debe esperar a la carpeta de red (causa del congelamiento del panel)."""
import os
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap.config import Config  # noqa: E402
from enaap.core import Nucleo  # noqa: E402
from enaap.netshare import alcanzable, host_de, olvidar_cache  # noqa: E402
from enaap.storage import AlmacenLocal  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])


def test_host_de():
    assert host_de(r"\\10.10.100.12\Agenda") == "10.10.100.12"
    assert host_de("//srv/x") == "srv"
    assert host_de(r"C:\datos") == ""


def test_servidor_caido_falla_rapido_y_se_cachea():
    olvidar_cache()
    t = time.time()
    assert alcanzable(r"\\10.255.255.1\Agenda", timeout=0.5) is False   # IP no enrutable
    assert time.time() - t < 2.0
    t = time.time()
    assert alcanzable(r"\\10.255.255.1\Agenda", timeout=0.5) is False   # cacheado
    assert time.time() - t < 0.05


def test_interfaz_no_espera_a_la_red(tmp_path):
    cfg = Config(usuario="ana", nombre="Ana", perfil="supervisor", carpeta_red=str(tmp_path / "red"))
    n = Nucleo(cfg)
    n.agenda.local = AlmacenLocal(tmp_path / "local.json")
    soltar = threading.Event()
    n.pool_red.submit(soltar.wait, 10)          # simula una red colgada
    try:
        t = time.time()
        rec = n.crear("Llamar", ["local", "red"], prioridad="alta")
        n.completar(rec)
        n.recordatorios()
        n.revisar_recordatorios()
        n.refrescar_equipo()
        assert time.time() - t < 0.5, "la interfaz quedó esperando a la red"
        assert [r.titulo for r in n.recordatorios()] == ["Llamar"]
    finally:
        soltar.set()
        n.detener()
