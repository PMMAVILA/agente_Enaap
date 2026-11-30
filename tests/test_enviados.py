"""Esperando respuesta: estado, espera, respuesta detectada y lo que suele tardar cada destinatario."""
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from enaap import seguimiento as SG
from enaap.models import Correo

AHORA = datetime(2026, 11, 30, 10, 0)          # lunes
YO = "Paola <paola@empresa.pe>"


def _env(i, asunto, para, horas):
    return Correo(f"<e{i}@empresa.pe>", asunto, YO, AHORA - timedelta(hours=horas), para=para)


def _resp(i, asunto, de, horas, ref):
    return Correo(f"<r{i}@x>", "RE: " + asunto, de, AHORA - timedelta(hours=horas), refs=f"<{ref}@empresa.pe>")


def test_bandeja_y_tiempos(tmp_path):
    cfg = SimpleNamespace(seguimiento_dias=3, asuntos={})
    est = SG.EstadoSeguimiento(Path(tmp_path) / "s.json")
    envs = [_env(1, "Cotización", "Carlos <carlos@p.pe>", 24 * 7), _env(2, "Viáticos", "Gerencia <g@e.pe>", 2),
            _env(3, "Contrato", "Carlos <carlos@p.pe>", 200), _env(4, "RE: algo", "Ana <a@e.pe>", 5)]
    rec = [_resp(3, "Contrato", "Carlos <carlos@p.pe>", 152, "e3")]
    b = {x.asunto: x for x in SG.bandeja(envs, rec, cfg, est, AHORA)}
    assert "RE: algo" not in b                                       # tus respuestas no se siguen
    assert b["Contrato"].estado == "respondido" and b["Contrato"].espera == timedelta(hours=48)
    assert b["Contrato"].respondio == "Carlos"
    assert b["Cotización"].estado == "atrasado" and b["Cotización"].dias >= 3
    assert b["Viáticos"].estado == "reciente"
    assert b["Cotización"].habitual == timedelta(hours=48) and b["Cotización"].mas_de_lo_habitual
    t = SG.tiempos_por_contacto(list(b.values()))
    assert t["carlos@p.pe"]["mediana"] == timedelta(hours=48) and t["carlos@p.pe"]["esperando"] == 1
    est.descartar("<e1@empresa.pe>")
    b2 = {x.asunto: x for x in SG.bandeja(envs, rec, cfg, est, AHORA)}
    assert b2["Cotización"].estado == "descartado"


def test_texto_espera():
    assert SG.texto_espera(timedelta(minutes=45)) == "45 min"
    assert SG.texto_espera(timedelta(hours=5)) == "5 h"
    assert SG.texto_espera(timedelta(days=2, hours=4)) == "2 d 4 h"
