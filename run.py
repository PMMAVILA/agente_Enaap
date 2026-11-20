"""Ejecutar: python run.py  (o pythonw run.py para no mostrar consola)."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()     # el .exe tambien arranca el proceso lector de correo
    if "--autoprueba" in sys.argv:       # verificacion de la compilacion (sin interfaz)
        from enaap.autoprueba import main as autoprueba
        sys.exit(autoprueba(sys.argv[sys.argv.index("--autoprueba") + 1:]))
    from enaap.app import main
    sys.exit(main())
