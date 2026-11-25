import os
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import priority as P  # noqa: E402
from enaap.config import Config  # noqa: E402
from enaap.models import Correo  # noqa: E402
from enaap.storage import AlmacenLocal  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
YO = {"paola@empresa.pe"}
NOMBRE = [{"paola", "avila"}]


def _c(asunto, para="", cc="", de="Juan <juan@empresa.pe>", horas=3, leido=False):
    return Correo(asunto, asunto, de, datetime.now() - timedelta(hours=horas), leido=leido, para=para, cc=cc)


def test_rol_para_copia_y_grupo():
    para = P.clasificar(_c("A", para="Paola <paola@empresa.pe>, luis@x.pe"), YO, NOMBRE, [], [])
    copia = P.clasificar(_c("B", para="luis@x.pe", cc="PAOLA@empresa.pe"), YO, NOMBRE, [], [])
    grupo = P.clasificar(_c("C", para="equipo-finanzas@empresa.pe"), YO, NOMBRE, [], [])
    outlook = P.clasificar(_c("D", para="Ávila, Paola; Rojas, María"), set(), NOMBRE, [], [])
    outlook_cc = P.clasificar(_c("E", para="Rojas, María", cc="Ávila Mendoza, Paola"), set(), NOMBRE, [], [])
    sin_datos = P.clasificar(_c("F"), YO, NOMBRE, [], [])
    assert [para.rol, copia.rol, grupo.rol, outlook.rol, outlook_cc.rol, sin_datos.rol] == \
        ["para", "copia", "otro", "para", "copia", ""]


def test_exonerados_por_asunto_y_remitente():
    pal, rem = ["cumpleaños", "Comunicado"], ["noreply", "@boletines.com"]
    a = P.clasificar(_c("¡Feliz CUMPLEAÑOS, Ana!"), YO, NOMBRE, pal, rem)
    b = P.clasificar(_c("Ofertas", de="Promos <info@boletines.com>"), YO, NOMBRE, pal, rem)
    c = P.clasificar(_c("Tu clave", de="no-reply? <noreply@sistema.pe>"), YO, NOMBRE, pal, rem)
    d = P.clasificar(_c("Informe mensual"), YO, NOMBRE, pal, rem)
    assert a.exonerado.startswith("asunto") and b.exonerado.startswith("remitente") and c.exonerado
    assert not d.exonerado


def test_pendientes_opcionales_y_exonerados():
    asuntos = {"urgente": 5}
    para = P.evaluar_correo(P.clasificar(_c("URGENTE pago", para="paola@empresa.pe"), YO, NOMBRE, [], []), asuntos)
    copia = P.evaluar_correo(P.clasificar(_c("URGENTE pago 2", para="x@y.pe", cc="paola@empresa.pe"), YO, NOMBRE,
                                          [], []), asuntos)
    exo = P.evaluar_correo(P.clasificar(_c("Comunicado urgente", para="paola@empresa.pe"), YO, NOMBRE,
                                        ["comunicado"], []), asuntos)
    assert P.es_pendiente(para, asuntos, set()) and not P.es_pendiente(copia, asuntos, set())
    assert P.es_opcional(copia, asuntos, set()) and not P.es_opcional(para, asuntos, set())
    assert not P.es_pendiente(exo, asuntos, set()) and not P.es_opcional(exo, asuntos, set())
    assert copia.puntaje < para.puntaje and copia.motivo.startswith("estás en copia")
    assert exo.motivo.startswith("exonerado") and exo.prioridad == "baja"
    assert P.es_pendiente(copia, asuntos, set(), copia_opcional=False)        # si se desactiva, vuelve a contar


def test_nucleo_separa_y_usa_direcciones_de_las_cuentas(tmp_path, monkeypatch):
    import enaap.config as cfgmod
    from enaap.core import Nucleo
    monkeypatch.setattr(cfgmod, "dir_datos", lambda: tmp_path)
    cfg = Config(usuario="p", nombre="Paola Ávila", perfil="supervisor", carpeta_red="")
    cfg.cuentas_correo = [{"cliente": "thunderbird", "id": "x", "nombre": "paola@empresa.pe"}]
    cfg.asuntos = {"urgente": 5}
    n = Nucleo(cfg)
    n.agenda.local = AlmacenLocal(tmp_path / "l.json")
    assert n.mis_direcciones() == {"paola@empresa.pe"}
    n._publicar_correos([_c("URGENTE a mí", para="paola@empresa.pe"),
                         _c("URGENTE en copia", para="luis@x.pe", cc="paola@empresa.pe"),
                         _c("Comunicado urgente", para="paola@empresa.pe")], primera=True)
    assert [c.asunto for c in n.correos_pendientes()] == ["URGENTE a mí"]
    assert [c.asunto for c in n.correos_opcionales()] == ["URGENTE en copia"]
    assert [c.asunto for c in n.correos_exonerados()] == ["Comunicado urgente"]
    n.cfg.exonerar_palabras = []
    n.reclasificar_correos()
    assert sorted(c.asunto for c in n.correos_pendientes()) == ["Comunicado urgente", "URGENTE a mí"]
