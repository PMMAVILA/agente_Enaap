import os
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from enaap import preparar as P  # noqa: E402
from enaap import tablero as T  # noqa: E402
from enaap.models import Correo, Recordatorio  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
AHORA = datetime(2026, 11, 24, 15, 50)


def _c(asunto, dias=1, cuerpo="", conv=None):
    return Correo(id=asunto, asunto=asunto, remitente="Luis <l@x.pe>", recibido=AHORA - timedelta(days=dias),
                  cuerpo=cuerpo, convocatoria=conv, es_convocatoria=conv is not None)


def test_palabras_clave_sin_vacias():
    assert P.palabras_clave("Reunión de seguimiento del Proyecto SIGA con TI") == ["seguimiento", "proyecto", "siga"]


def test_relacionados_por_asunto_texto_y_convocatoria():
    correos = [_c("Avance proyecto SIGA - semana 47"), _c("SIGA: errores en reportes", 3),
               _c("Almuerzo de fin de año"), _c("Seguimiento", cuerpo="sin relacion"),
               _c("Invitación: Comité de seguimiento SIGA", 5, conv={"uid": "U1", "titulo": "Comité de seguimiento SIGA"})]
    lista, claves = P.relacionados("Comité de seguimiento SIGA", correos, uid="U1")
    asuntos = [c.asunto for c in lista]
    assert asuntos[0].startswith("Invitación")                    # la convocatoria va primero
    assert "Avance proyecto SIGA - semana 47" in asuntos and "Almuerzo de fin de año" not in asuntos
    assert claves == ["seguimiento", "siga"]


def test_proximas_solo_en_la_ventana_y_una_vez():
    correos = [_c("Presupuesto 2027 versión final")]
    reuniones = [{"id": "a", "titulo": "Revisión presupuesto 2027", "inicio": AHORA + timedelta(minutes=10)},
                 {"id": "b", "titulo": "Revisión presupuesto 2027", "inicio": AHORA + timedelta(minutes=40)},
                 {"id": "c", "titulo": "Café", "inicio": AHORA + timedelta(minutes=5)}]
    lista = P.proximas(reuniones, correos, AHORA, 15, set())
    assert [p.id for p in lista] == ["a"]
    assert P.proximas(reuniones, correos, AHORA, 15, {"a"}) == []


def _rec(titulo, prio="media", vencido=False, reunion=False):
    r = Recordatorio(titulo, prioridad=prio)
    if vencido:
        r.fecha = (datetime.now() - timedelta(days=1)).isoformat()
    if reunion:
        r.inicio = (datetime.now() + timedelta(days=1)).isoformat()
    return r


def test_tablero_carga_y_balanceo():
    usuarios = [{"usuario": "ana", "nombre": "Ana", "perfil": "agente", "ultima_conexion": datetime.now().isoformat(),
                 "avance": {"correos_pendientes": 10, "sin_respuesta": 2, "racha": 4, "hoy": 1, "meta": 3,
                            "cumplimiento_7d": 0.5}},
                {"usuario": "luis", "nombre": "Luis", "perfil": "agente",
                 "ultima_conexion": (datetime.now() - timedelta(hours=3)).isoformat(), "avance": {}},
                {"usuario": "eva", "nombre": "Eva", "perfil": "agente", "avance": {}}]
    agendas = {"ana": [_rec(f"T{i}", vencido=i < 3) for i in range(9)] + [_rec("Crit", "critica")],
               "luis": [_rec("L1")], "eva": []}
    fs = T.filas(usuarios, agendas, {"usuario": "yo", "nombre": "Yo", "perfil": "supervisor", "recs": []})
    assert [f.usuario for f in fs] == ["ana", "luis", "eva", "yo"]          # mas cargado primero, yo al final
    ana = fs[0]
    assert ana.nivel == "alta" and ana.vencidos == 3 and ana.criticos == 1 and ana.estado == "en línea"
    assert fs[1].estado == "hace 3 h" and fs[2].estado == "sin conexión"
    sug = T.sugerir_balanceo(fs)
    assert sug and all(s.de.usuario == "ana" for s in sug)
    assert all(s.rec.prioridad != "critica" for s in sug)
    assert sug[0].rec.vencido                                               # lo vencido primero
    assert {s.a.usuario for s in sug} <= {"luis", "eva"}


def test_tablero_parejo_no_sugiere():
    usuarios = [{"usuario": u, "nombre": u, "perfil": "agente", "avance": {}} for u in ("a", "b")]
    fs = T.filas(usuarios, {"a": [_rec("x")], "b": [_rec("y")]})
    assert T.sugerir_balanceo(fs) == []
