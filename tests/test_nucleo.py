import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = _TMP          # aislar la configuracion de pruebas
os.environ["USERNAME"] = "jperez"

from enaap import mood, priority  # noqa: E402
from enaap.config import ASUNTOS_DEFECTO, Config  # noqa: E402
from enaap.ics import parsear_convocatoria  # noqa: E402
from enaap.mail.thunderbird import leer_cola_mbox, mensaje_a_correo  # noqa: E402
from enaap.models import Correo, Recordatorio  # noqa: E402
from enaap.netshare import parsear_net_view, ruta_unc  # noqa: E402
from enaap.storage import AlmacenLocal, Agenda  # noqa: E402
from enaap.summary import resumir  # noqa: E402

ICS = """BEGIN:VCALENDAR
METHOD:REQUEST
BEGIN:VEVENT
UID:abc-123@outlook
SUMMARY:Comité de calidad
DTSTART:20991201T150000Z
DTEND:20991201T160000Z
LOCATION:Sala 2
ORGANIZER;CN=Ana:mailto:ana@empresa.pe
END:VEVENT
END:VCALENDAR
"""


def correo(asunto, horas=0, leido=False, imp=False):
    return Correo(id=asunto, asunto=asunto, remitente="Ana <ana@x.pe>",
                  recibido=datetime.now() - timedelta(hours=horas), leido=leido, importante=imp)


def test_prioridad_por_asunto_y_dilacion():
    a = priority.evaluar_correo(correo("URGENTE: caída de sistema", 1), ASUNTOS_DEFECTO)
    b = priority.evaluar_correo(correo("Boletín semanal", 1), ASUNTOS_DEFECTO)
    c = priority.evaluar_correo(correo("Reporte mensual", 30), ASUNTOS_DEFECTO)
    assert a.prioridad in ("critica", "alta") and b.prioridad == "baja"
    assert c.puntaje > priority.evaluar_correo(correo("Reporte mensual", 1), ASUNTOS_DEFECTO).puntaje
    assert priority.es_pendiente(c, ASUNTOS_DEFECTO, set())
    assert not priority.es_pendiente(c, ASUNTOS_DEFECTO, {c.id})
    assert priority.peso_asunto("Reunión de aprobación", ASUNTOS_DEFECTO)[0] == 3   # sin tildes


def test_ics():
    ev = parsear_convocatoria(ICS)
    assert ev["uid"] == "abc-123@outlook" and ev["titulo"] == "Comité de calidad"
    assert ev["lugar"] == "Sala 2" and ev["organizador"] == "ana@empresa.pe"
    assert ev["fin"] - ev["inicio"] == timedelta(hours=1)


def test_thunderbird_mbox(tmp_path: Path):
    mbox = tmp_path / "INBOX"
    msg1 = ("From - Mon Nov 20 08:00:00 2026\nX-Mozilla-Status: 0001\nMessage-ID: <1@x>\n"
            "From: Ana <ana@x.pe>\nSubject: Informe listo\nDate: Fri, 20 Nov 2026 08:00:00 -0500\n\nHola\n")
    msg2 = ("From - Mon Nov 20 09:00:00 2026\nX-Mozilla-Status: 0000\nMessage-ID: <2@x>\n"
            "From: Luis <l@x.pe>\nSubject: Convocatoria\nDate: Fri, 20 Nov 2026 09:00:00 -0500\n"
            "MIME-Version: 1.0\nContent-Type: multipart/mixed; boundary=XX\n\n--XX\n"
            "Content-Type: text/plain\n\nTe invito a la reunion de seguimiento semanal\n--XX\n"
            "Content-Type: text/calendar; method=REQUEST\n\n" + ICS + "\n--XX--\n")
    mbox.write_text(msg1 + "\n" + msg2)
    crudos = leer_cola_mbox(mbox)
    assert len(crudos) == 2
    c1, c2 = (mensaje_a_correo(x) for x in crudos)
    assert c1.leido and not c2.leido
    assert c2.es_convocatoria and c2.convocatoria["uid"] == "abc-123@outlook"
    assert "reunion" in c2.cuerpo


def test_agenda_local_red_y_reasignacion(tmp_path: Path):
    red = tmp_path / "share"
    red.mkdir()
    sup = Config(usuario="msupervisor", nombre="María", perfil="supervisor", carpeta_red=str(red))
    ag1 = Config(usuario="jperez", nombre="Juan", perfil="agente", carpeta_red=str(red))
    ag2 = Config(usuario="lruiz", nombre="Lucía", perfil="agente", carpeta_red=str(red))
    a_sup = Agenda(sup, AlmacenLocal(tmp_path / "sup.json"))
    a1 = Agenda(ag1, AlmacenLocal(tmp_path / "a1.json"))
    a2 = Agenda(ag2, AlmacenLocal(tmp_path / "a2.json"))
    for a in (a_sup, a1, a2):
        a.sincronizar()                     # registra usuarios en la carpeta

    rec = a1.nuevo("Llamar a cliente", ["local", "red", "google"], prioridad="alta")
    assert "google" not in rec.destinos     # el agente no tiene Google
    assert rec.enlaces["local"] and rec.enlaces["red"].endswith("jperez.json")
    assert [r.id for r in a_sup.agenda_de("jperez")] == [rec.id]
    assert {u["usuario"] for u in a_sup.equipo_visible()} == {"jperez", "lruiz"}

    # el supervisor reasigna de Juan a Lucía
    a_sup.reasignar(a_sup.agenda_de("jperez")[0], "lruiz", "Lucía")
    llegados = a2.sincronizar()
    assert [r.titulo for r in llegados] == ["Llamar a cliente"]
    a1.sincronizar()
    assert all(r.estado == "reasignado" for r in a1.mis_recordatorios())
    assert a1.pendientes() == []

    # Lucía lo completa y el supervisor lo ve hecho
    r2 = a2.pendientes()[0]
    a2.completar(r2)
    assert a_sup.agenda_de("lruiz")[0].estado == "hecho"

    # un agente no puede reasignar
    with pytest.raises(PermissionError):
        a1.reasignar(r2, "msupervisor", "María")


def test_supervisor_no_ve_ejecutivos(tmp_path: Path):
    red = tmp_path / "share"
    eje = Config(usuario="ceo", nombre="Eje", perfil="ejecutivo", carpeta_red=str(red))
    sup = Config(usuario="sup", nombre="Sup", perfil="supervisor", carpeta_red=str(red))
    a_e, a_s = Agenda(eje, AlmacenLocal(tmp_path / "e.json")), Agenda(sup, AlmacenLocal(tmp_path / "s.json"))
    a_e.sincronizar()
    a_s.sincronizar()
    assert [u["usuario"] for u in a_e.equipo_visible()] == ["sup"]
    assert a_s.equipo_visible() == []


def test_animo():
    assert mood.calcular([], []).estado == "feliz"
    pocos = [Recordatorio("a", prioridad="baja")]
    assert mood.calcular(pocos, []).estado == "tranquilo"
    muchos = [Recordatorio(f"r{i}", prioridad="critica") for i in range(5)]
    assert mood.calcular(muchos, []).estado == "alerta"
    vencidos = [Recordatorio(f"v{i}", fecha=(datetime.now() - timedelta(hours=2)).isoformat(),
                             prioridad="baja") for i in range(3)]
    assert mood.calcular(vencidos, []).estado == "triste"


def test_resumen():
    cs = [priority.evaluar_correo(correo(f"Asunto {i}", i), ASUNTOS_DEFECTO) for i in range(25)]
    cs[0].asunto = "URGENTE incidencia"
    priority.evaluar_correo(cs[0], ASUNTOS_DEFECTO)
    r = resumir(cs, 20)
    assert len(r["items"]) == 20 and "20 correos" in r["frase"]
    assert "URGENTE incidencia" in r["urgentes"]


def test_netshare():
    salida = ("Recursos compartidos en \\\\10.10.100.12\n\nNombre de recurso  Tipo  Usado como  Comentario\n"
              "-------------------------------------------------------\nAgenda    Disco\nIPC$   IPC\n"
              "Publico   Disco   Carpeta\nSe ha completado el comando correctamente.\n")
    assert parsear_net_view(salida) == ["Agenda", "Publico"]
    assert ruta_unc("10.10.100.12", "Agenda") == "\\\\10.10.100.12\\Agenda"
