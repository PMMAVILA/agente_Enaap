"""Ejecutar: python run.py  (o pythonw run.py para no mostrar consola)."""
import multiprocessing
import sys


def _usar_actualizacion() -> None:
    """Si hay una actualizacion instalada (datos/actualizacion), Enaap usa ese codigo en lugar del que trae
    el portable. Va ANTES de importar enaap y no depende de el. Nunca impide arrancar: ante cualquier duda
    (sin firma valida, archivo dañado, base distinta, fallo dos arranques seguidos) se usa el portable."""
    try:
        import hashlib
        import json
        import os
        import zipimport
        from pathlib import Path
        congelado = getattr(sys, "frozen", False)
        if not congelado and not os.environ.get("ENAAP_ACTUALIZACIONES"):
            return                                            # en desarrollo se usa el codigo de la carpeta
        exe = Path(sys.executable).resolve().parent
        if os.environ.get("ENAAP_DATOS"):
            datos = Path(os.environ["ENAAP_DATOS"])
        elif congelado and (exe / "datos").is_dir():
            datos = exe / "datos"
        else:
            base = os.environ.get("APPDATA")
            datos = Path(base) / "AgenteEnaap" if base else Path.home() / ".agente_enaap"
        carpeta = datos / "actualizacion"
        ruta_estado = carpeta / "estado.json"
        if not ruta_estado.exists():
            return
        estado = json.loads(ruta_estado.read_text(encoding="utf-8"))
        activo = estado.get("activo")
        if not activo:
            return
        ficha = activo.get("ficha") or {}                     # la ficha FIRMADA, tal como la publico GitHub
        try:
            base_exe = json.loads((exe / "compilacion.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            base_exe = {}
        hijo = any(a.startswith("--multiprocessing") for a in sys.argv) or "--autoprueba" in sys.argv
        motivo = ""
        zpath = carpeta / activo.get("archivo", "")
        try:
            import firma_enaap
            firmada = firma_enaap.verificar(ficha)
        except Exception:
            firmada = False
        if not firmada:
            motivo = "no tiene una firma válida de Enaap"
        elif base_exe and (base_exe.get("base") != ficha.get("base") or base_exe.get("numero", 0) >= ficha.get("numero", 0)):
            motivo = "el portable es más nuevo o de otra base"
        elif not zpath.is_file() or hashlib.sha256(zpath.read_bytes()).hexdigest() != ficha.get("sha256"):
            motivo = "el archivo de la actualización está incompleto"
        elif not hijo and estado.get("arranques_sin_ok", 0) >= 2:
            motivo = "la actualización no logró arrancar dos veces seguidas"
        if motivo:
            if not hijo:                                      # se vuelve al portable y se recuerda por que
                estado["descartado"] = dict(activo, motivo=motivo)
                estado["activo"] = None
                estado["arranques_sin_ok"] = 0
                ruta_estado.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
            return
        if not hijo:
            estado["arranques_sin_ok"] = estado.get("arranques_sin_ok", 0) + 1
            ruta_estado.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")

        class _Actualizacion:
            """Carga enaap y enaap.* desde el ZIP de la actualizacion (antes que el codigo del portable)."""

            def find_spec(self, nombre, path=None, target=None):
                if nombre != "enaap" and not nombre.startswith("enaap."):
                    return None
                partes = nombre.split(".")
                try:
                    imp = zipimport.zipimporter(os.path.join(str(zpath), *partes[:-1]) if len(partes) > 1
                                                else str(zpath))
                    return imp.find_spec(nombre)
                except Exception:
                    return None                               # lo que no venga en la actualizacion: el del portable

        sys.meta_path.insert(0, _Actualizacion())
        os.environ["ENAAP_ACTUALIZACION"] = str(ficha.get("numero", ""))
    except Exception:
        return


if __name__ == "__main__":
    _usar_actualizacion()
    multiprocessing.freeze_support()     # el .exe tambien arranca el proceso lector de correo
    if "--autoprueba" in sys.argv:       # verificacion de la compilacion (sin interfaz)
        from enaap.autoprueba import main as autoprueba
        sys.exit(autoprueba(sys.argv[sys.argv.index("--autoprueba") + 1:]))
    from enaap.app import main
    sys.exit(main())
