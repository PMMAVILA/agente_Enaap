"""
Autoprueba del ejecutable: `AgenteEnaap.exe --autoprueba [ruta_informe]`.

Crea un buzon Thunderbird de prueba (miles de correos), lo lee en el proceso trabajador
mientras mide cuanto se traba el hilo principal, y vuelve a leerlo (cache incremental).
Sale con codigo 0 si todo esta bien. La usa la compilacion de Windows para comprobar que
el proceso lector funciona dentro del .exe (multiprocessing + PyInstaller).
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from email.utils import format_datetime
from pathlib import Path

N_CORREOS = 6000


def _buzon(carpeta: Path) -> Path:
    cuenta = carpeta / "ImapMail" / "imap.prueba.pe"
    (cuenta / "INBOX.sbd").mkdir(parents=True)
    ahora = datetime.now().astimezone()
    cuerpo = "Estimado equipo, adjunto el detalle solicitado para su revisión y aprobación.\n" * 30
    with open(cuenta / "INBOX", "w", encoding="utf-8") as f:
        for i in range(N_CORREOS):
            f.write(f"From - x\nX-Mozilla-Status: 000{i % 2}\nMessage-ID: <{i}@prueba>\n"
                    f"From: Prueba <p@prueba.pe>\nSubject: Reunión de aprobación {i}\n"
                    f"Date: {format_datetime(ahora - timedelta(minutes=(N_CORREOS - i) * 9))}\n"
                    f"Content-Type: text/plain; charset=utf-8\n\n{cuerpo}\n")
    (cuenta / "INBOX.msf").write_text("")
    (cuenta / "INBOX.sbd" / "Clientes").write_text(
        f"From - x\nMessage-ID: <sub@prueba>\nSubject: En subcarpeta\nDate: {format_datetime(ahora)}\n\nhola\n")
    (cuenta / "INBOX.sbd" / "Clientes.msf").write_text("")
    return cuenta


def _medir(fn):
    res, peor, t_ant = {}, 0.0, time.perf_counter()
    hilo = threading.Thread(target=lambda: res.update(valor=fn()))
    inicio = time.perf_counter()
    hilo.start()
    while hilo.is_alive():
        time.sleep(0.01)
        ahora = time.perf_counter()
        peor = max(peor, ahora - t_ant - 0.01)
        t_ant = ahora
    return res.get("valor"), round(time.perf_counter() - inicio, 2), round(peor * 1000)


def main(argv: list[str]) -> int:
    informe = Path(argv[0]) if argv else None
    from .mail.thunderbird import LectorThunderbird
    from .mail.trabajador import cerrar
    resultado = {"ok": False}
    try:
        with tempfile.TemporaryDirectory(prefix="enaap_autoprueba_") as tmp:
            cuenta = _buzon(Path(tmp))
            lector = LectorThunderbird(tmp, str(cuenta), "prueba", True, en_proceso=True)
            c1, t1, traba1 = _medir(lambda: lector.ultimos(60, 30))
            c2, t2, traba2 = _medir(lambda: lector.ultimos(60, 30))
            asuntos = {c.asunto for c in c1}
            resultado = {
                "correos": len(c1), "subcarpeta": "En subcarpeta" in asuntos,
                "tildes": any(a.startswith("Reunión") for a in asuntos),
                "primera_s": t1, "segunda_s": t2, "peor_traba_ms": max(traba1, traba2),
                "proceso_aparte": True,
            }
            resultado["ok"] = (len(c1) >= 1000 and len(c2) == len(c1) and resultado["subcarpeta"]
                               and resultado["tildes"] and t2 < 5 and resultado["peor_traba_ms"] < 250)
        if sys.platform == "win32":          # atajos globales Ctrl+K (escritorio) y Ctrl+Alt+K
            import time
            from .atajos import AtajosGlobales
            a = AtajosGlobales()
            a.iniciar()
            time.sleep(0.6)
            resultado["atajo_escritorio"] = a.ok_gancho
            resultado["atajo_global"] = a.ok_global
            a.detener()
            resultado["ok"] = resultado["ok"] and a.ok_gancho
    except Exception as e:
        resultado = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    finally:
        cerrar()
    texto = json.dumps(resultado, ensure_ascii=False)
    if informe:
        informe.write_text(texto, encoding="utf-8")
    if sys.stdout:
        print(texto)
    return 0 if resultado.get("ok") else 1
