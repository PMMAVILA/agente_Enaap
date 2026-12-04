import json
import zipfile

from PIL import Image

from enaap import modulos_disfraz as M
from enaap.config import Config
from enaap.ui import temas
from enaap.ui.mascota import EnaapRender


def _cfg(tmp_path, **kw):
    return Config(usuario="u", nombre="Ana", perfil="agente", carpeta_red="", **kw)


def test_ejemplo_se_carga_y_dibuja(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "carpeta_local", lambda: tmp_path)
    M.crear_ejemplo(tmp_path)
    M.recargar(_cfg(tmp_path))
    try:
        assert "local:ejemplo_lentes" in temas.MODULOS_EXTRA
        clave = "local:ejemplo_lentes/lentes"
        assert temas.obtener(clave)
        r = EnaapRender(140)
        r.tema = clave
        for _ in range(4):
            r.avanzar()
        assert r.frame().size == (140, 140)
        # el usuario apaga el modulo: deja de estar disponible
        cfg = _cfg(tmp_path, modulos_inactivos=["local:ejemplo_lentes"])
        assert clave not in {t.clave for t in temas.disponibles(cfg)}
    finally:
        M.aplicar({}, {})


def test_fechas_de_modulo_externo(tmp_path, monkeypatch):
    from datetime import datetime
    carpeta = tmp_path / "grad"
    carpeta.mkdir()
    Image.new("RGBA", (512, 512)).save(carpeta / "a.png")
    (carpeta / "modulo.json").write_text(json.dumps({"nombre": "Grad", "disfraces": [
        {"clave": "toga", "nombre": "Toga", "delante": "a.png", "fechas": [["12-28", "01-03"]]}]}), encoding="utf-8")
    monkeypatch.setattr(M, "carpeta_local", lambda: tmp_path)
    M.recargar(_cfg(tmp_path))
    try:
        assert temas.automatico(datetime(2026, 12, 29, 10)) == "local:grad/toga"     # rango que cruza el año
        assert temas.automatico(datetime(2027, 1, 2, 10)) == "local:grad/toga"
    finally:
        M.aplicar({}, {})


def test_zip_no_escapa_de_la_carpeta_ni_trae_ejecutables(tmp_path):
    z = tmp_path / "mod.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("mio/modulo.json", json.dumps({"nombre": "Mio", "disfraces": []}))
        f.writestr("mio/../../malo.png", b"x")
        f.writestr("mio/virus.exe", b"x")
        f.writestr("mio/ok.png", b"x")
    destino = tmp_path / "dest"
    carpeta = M.instalar_zip(str(z), destino)
    archivos = sorted(p.name for p in carpeta.rglob("*") if p.is_file())
    assert archivos == ["modulo.json", "ok.png"]
    assert not (tmp_path / "malo.png").exists()


def test_imagen_fuera_del_modulo_se_rechaza(tmp_path, monkeypatch):
    carpeta = tmp_path / "m"
    carpeta.mkdir()
    (carpeta / "modulo.json").write_text(json.dumps({"disfraces": [
        {"clave": "x", "delante": "../fuera.png"}]}), encoding="utf-8")
    monkeypatch.setattr(M, "carpeta_local", lambda: tmp_path)
    M.recargar(_cfg(tmp_path))
    try:
        assert "imagen no válida" in temas.MODULOS_EXTRA["local:m"]["error"]
        assert not [k for k in temas.EXTRA if k.startswith("local:m/")]
    finally:
        M.aplicar({}, {})


def test_creaciones_incluidas(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "carpeta_local", lambda: tmp_path)
    M.recargar(_cfg(tmp_path))
    try:
        info = temas.MODULOS_EXTRA["incluido:creaciones"]
        assert not info["error"]
        assert info["disfraces"] == ["Agumon", "Gabumon", "WarGreymon", "Aura Dragon Ball", "Goku Base", "Goku SSJ Blue"]
        for k in [k for k in temas.EXTRA if k.startswith("incluido:creaciones/")]:
            r = EnaapRender(150)
            r.tema = k
            r.avanzar()
            assert r.frame().size == (150, 150)
    finally:
        M.aplicar({}, {})


def test_pokemon_y_one_piece_incluidos(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "carpeta_local", lambda: tmp_path)
    M.recargar(_cfg(tmp_path))
    try:
        assert len(temas.MODULOS_EXTRA["incluido:pokemon"]["disfraces"]) == 11
        assert len(temas.MODULOS_EXTRA["incluido:onepiece"]["disfraces"]) == 10
        assert temas.obtener("incluido:onepiece/jinbe").color is not None      # piel azul
        cfg = _cfg(tmp_path, modulos_inactivos=["incluido:pokemon"])
        assert not [t for t in temas.disponibles(cfg) if t.modulo == "incluido:pokemon"]
    finally:
        M.aplicar({}, {})
