import os


def pytest_configure(config):
    dias = float(os.environ.get("VIAJE_DIAS", "0") or 0)
    horas = float(os.environ.get("VIAJE_HORAS", "0") or 0)
    if dias or horas:
        import datetime as _dt
        import time_machine
        config._viaje = time_machine.travel(_dt.datetime.now() + _dt.timedelta(days=dias, hours=horas), tick=True)
        config._viaje.start()
