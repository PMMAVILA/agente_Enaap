"""
Almacenamiento y enlace de recordatorios.

- AlmacenLocal:   %APPDATA%\\AgenteEnaap\\recordatorios.json  (vista personal)
- CarpetaCompartida: <carpeta de red>\\AgenteEnaap\\
      usuarios\\<usuario>.json   -> quien es (nombre, perfil, equipo, ultima conexion)
      agenda\\<usuario>.json     -> recordatorios visibles por el equipo
      roles.json (opcional)      -> {"usuario": "perfil"} para fijar perfiles
- Agenda: fachada que crea/actualiza en todos los destinos usando el mismo `id`,
  de modo que local, red y Google quedan enlazados entre si.

Las escrituras en red usan un archivo .lock (creacion exclusiva) y reemplazo
atomico, para que varios equipos puedan escribir la misma agenda sin corromperla.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Optional

from .config import Config, dir_datos, equipo
from .netshare import alcanzable
from .models import (ESTADO_REASIGNADO, Recordatorio, ahora_iso, parse_iso)

CARPETA_APP = "AgenteEnaap"


# ---------------------------------------------------------------------------
# utilidades de archivo
# ---------------------------------------------------------------------------
def _leer_json(p: Path, defecto):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return defecto


def _escribir_json(p: Path, data) -> None:
    """Escritura atomica y con reintentos (ver archivos.escribir_texto)."""
    from .archivos import escribir_texto
    escribir_texto(p, json.dumps(data, ensure_ascii=False, indent=1))


class Bloqueo:
    """Lock por archivo valido en carpetas SMB (os.O_EXCL)."""

    def __init__(self, destino: Path, espera: float = 8.0, caduca: float = 30.0):
        self.lock = destino.with_name(destino.name + ".lock")
        self.espera = espera
        self.caduca = caduca
        self.fd = None

    def __enter__(self):
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        limite = time.time() + self.espera
        while True:
            try:
                self.fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.fd, f"{equipo()} {os.getpid()}".encode())
                return self
            except FileExistsError:
                try:
                    if time.time() - self.lock.stat().st_mtime > self.caduca:
                        self.lock.unlink(missing_ok=True)   # lock huerfano
                        continue
                except FileNotFoundError:
                    continue
                if time.time() > limite:
                    raise TimeoutError(f"Agenda ocupada: {self.lock}")
                time.sleep(0.15)

    def __exit__(self, *exc):
        try:
            if self.fd is not None:
                os.close(self.fd)
            self.lock.unlink(missing_ok=True)
        except OSError:
            pass


def _ts(r: Recordatorio) -> datetime:
    return parse_iso(r.actualizado) or datetime.min


def _version(r: Recordatorio) -> tuple:
    # `actualizado` tiene resolucion de segundos: si dos cambios caen en el mismo segundo
    # (crear y marcar hecho enseguida), gana el que tiene mas acciones en su historial.
    return (_ts(r), len(r.historial))


def _fusionar(base: list[Recordatorio], nuevos: Iterable[Recordatorio]) -> list[Recordatorio]:
    """Combina por id; gana la version mas reciente (en empate total, la de `nuevos`)."""
    por_id = {r.id: r for r in base}
    for r in nuevos:
        act = por_id.get(r.id)
        if act is None or _version(r) >= _version(act):
            if act is not None:
                r.bitacora = _unir_bitacora(act.bitacora, r.bitacora)
            por_id[r.id] = r
        else:
            act.bitacora = _unir_bitacora(act.bitacora, r.bitacora)
    return list(por_id.values())


def _unir_bitacora(a: list, b: list) -> list:
    """Los comentarios nunca se pierden: union de ambas versiones, en orden de fecha."""
    vistos, out = set(), []
    for c in list(a or []) + list(b or []):
        clave = (c.get("fecha"), c.get("por"), c.get("texto"))
        if clave not in vistos:
            vistos.add(clave)
            out.append(c)
    return sorted(out, key=lambda c: c.get("fecha") or "")


# ---------------------------------------------------------------------------
class AlmacenLocal:
    def __init__(self, ruta: Optional[Path] = None):
        self.ruta = Path(ruta) if ruta else (dir_datos() / "recordatorios.json")
        self._lock = threading.RLock()                 # leer y escribir nunca se cruzan entre hilos

    def todos(self) -> list[Recordatorio]:
        with self._lock:
            return self._todos()

    def _todos(self) -> list[Recordatorio]:
        # el archivo se relee solo si cambio (se consulta muchas veces por minuto)
        try:
            st = self.ruta.stat()
            firma = (st.st_size, st.st_mtime_ns)
        except OSError:
            firma = None
        if firma is None or getattr(self, "_firma", None) != firma:
            self._datos = _leer_json(self.ruta, [])
            self._firma = firma
        return [Recordatorio.from_dict(dict(d, enlaces=dict(d.get("enlaces", {})),
                                            destinos=list(d.get("destinos", [])),
                                            historial=list(d.get("historial", []))))
                for d in self._datos]

    def guardar_todos(self, items: list[Recordatorio]) -> None:
        with self._lock:
            _escribir_json(self.ruta, [r.to_dict() for r in items])
            self._firma = None

    def upsert(self, rec: Recordatorio) -> None:
        with self._lock:
            items = [r for r in self._todos() if r.id != rec.id]
            items.append(rec)
            self.guardar_todos(items)

    def eliminar(self, rec_id: str, info: Optional[dict] = None) -> None:
        with self._lock:
            self.guardar_todos([r for r in self._todos() if r.id != rec_id])
            self._anotar_borrado(rec_id, info)

    # lo borrado se recuerda: asi una copia vieja (carpeta de red) no lo hace reaparecer
    @property
    def _ruta_borrados(self) -> Path:
        return self.ruta.with_name(self.ruta.stem + "_borrados.json")

    def borrados(self) -> set[str]:
        return set(self.lapidas())

    def lapidas(self) -> dict[str, dict]:
        """{id: {"t": cuando, ...datos del espejo borrado}} (cacheado: se consulta en cada vuelta)."""
        with self._lock:
            try:
                st = self._ruta_borrados.stat()
                firma = (st.st_size, st.st_mtime_ns)
            except OSError:
                return {}
            if getattr(self, "_firma_lap", None) != firma:
                d = _leer_json(self._ruta_borrados, {})
                self._lap = {k: (v if isinstance(v, dict) else {"t": v}) for k, v in (d or {}).items()} \
                    if isinstance(d, dict) else {}
                self._firma_lap = firma
            return dict(self._lap)

    def _anotar_borrado(self, rec_id: str, info: Optional[dict] = None) -> None:
        d = dict(self.lapidas())
        d[rec_id] = dict(info or {}, t=datetime.now().isoformat(timespec="seconds"))
        if len(d) > 5000:                                   # los mas recientes
            d = dict(sorted(d.items(), key=lambda kv: kv[1].get("t", ""))[-5000:])
        _escribir_json(self._ruta_borrados, d)


# ---------------------------------------------------------------------------
class CarpetaCompartida:
    def __init__(self, raiz: str):
        self.raiz = Path(raiz) / CARPETA_APP if raiz else None

        self._ok_hasta = 0.0
        self._mal_hasta = 0.0

    @property
    def disponible(self) -> bool:
        """True si la carpeta responde. Nunca bloquea mas de ~1.5 s y cachea el
        resultado (30 s si va bien, 60 s si fallo). Llamar solo desde hilos de fondo."""
        if not self.raiz:
            return False
        ahora = time.time()
        if ahora < self._ok_hasta:
            return True
        if ahora < self._mal_hasta:
            return False
        ok = False
        if alcanzable(str(self.raiz)):
            try:
                self.raiz.mkdir(parents=True, exist_ok=True)
                ok = self.raiz.is_dir()
            except OSError:
                ok = False
        if ok:
            self._ok_hasta = ahora + 30
        else:
            self._mal_hasta = ahora + 60
        return ok

    def _agenda(self, usuario: str) -> Path:
        return self.raiz / "agenda" / f"{_seguro(usuario)}.json"

    def _perfil(self, usuario: str) -> Path:
        return self.raiz / "usuarios" / f"{_seguro(usuario)}.json"

    # --- usuarios --------------------------------------------------------
    def registrar(self, cfg: Config, avance: dict | None = None) -> None:
        datos = {
            "usuario": cfg.usuario,
            "nombre": cfg.nombre_visible,
            "perfil": cfg.perfil,
            "equipo": equipo(),
            "ultima_conexion": ahora_iso(),
        }
        if avance:
            datos["avance"] = avance          # racha y avance para el tablero del equipo
        _escribir_json(self._perfil(cfg.usuario), datos)

    def usuarios(self) -> list[dict]:
        carpeta = self.raiz / "usuarios"
        if not carpeta.is_dir():
            return []
        out = []
        for p in sorted(carpeta.glob("*.json")):
            d = _leer_json(p, None)
            if isinstance(d, dict) and d.get("usuario"):
                out.append(d)
        return out

    # --- avisos del supervisor --------------------------------------------
    def publicar_aviso(self, aviso: dict) -> None:
        _escribir_json(self.raiz / "avisos" / f"{_seguro(aviso['id'])}.json", aviso)

    def avisos(self, limite: int = 200) -> list[dict]:
        """Avisos vigentes (los mas recientes primero)."""
        carpeta = self.raiz / "avisos"
        if not carpeta.is_dir():
            return []
        archivos = sorted(carpeta.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limite]
        ahora = ahora_iso()
        out = []
        for p in archivos:
            d = _leer_json(p, None)
            if isinstance(d, dict) and d.get("id") and (not d.get("expira") or d["expira"] > ahora):
                out.append(d)
        return out

    def marcar_aviso_leido(self, aviso_id: str, usuario: str, nombre: str) -> None:
        _escribir_json(self.raiz / "avisos" / "leidos" / f"{_seguro(aviso_id)}__{_seguro(usuario)}.json",
                       {"usuario": usuario, "nombre": nombre, "fecha": ahora_iso()})

    def leidos_de(self, aviso_id: str) -> list[dict]:
        carpeta = self.raiz / "avisos" / "leidos"
        if not carpeta.is_dir():
            return []
        return [d for d in (_leer_json(p, None) for p in carpeta.glob(f"{_seguro(aviso_id)}__*.json"))
                if isinstance(d, dict)]

    # --- retos semanales ---------------------------------------------------
    def reto(self, semana: str) -> dict | None:
        d = _leer_json(self.raiz / "retos" / f"{_seguro(semana)}.json", None)
        return d if isinstance(d, dict) and d.get("tipo") else None

    def publicar_reto(self, reto: dict) -> None:
        _escribir_json(self.raiz / "retos" / f"{_seguro(reto['semana'])}.json", reto)

    # --- actas de reunion -------------------------------------------------
    def guardar_acta(self, nombre_archivo: str, texto: str) -> Path:
        p = self.raiz / "actas" / nombre_archivo
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8")
        return p

    def roles_fijados(self) -> dict:
        """roles.json opcional que un administrador coloca en la carpeta compartida."""
        d = _leer_json(self.raiz / "roles.json", {}) if self.raiz and alcanzable(str(self.raiz)) else {}
        return {str(k).lower(): v for k, v in d.items()} if isinstance(d, dict) else {}

    # --- agendas ---------------------------------------------------------
    def agenda(self, usuario: str) -> list[Recordatorio]:
        return [Recordatorio.from_dict(d) for d in _leer_json(self._agenda(usuario), [])]

    def modificar_agenda(self, usuario: str,
                         fn: Callable[[list[Recordatorio]], list[Recordatorio]]) -> list[Recordatorio]:
        p = self._agenda(usuario)
        with Bloqueo(p):
            items = fn(self.agenda(usuario))
            _escribir_json(p, [r.to_dict() for r in items])
        return items

    def upsert(self, rec: Recordatorio) -> str:
        self.modificar_agenda(rec.asignado_a, lambda items: _fusionar(items, [rec]))
        return str(self._agenda(rec.asignado_a))

    def resolver_aprobacion(self, usuario: str, rec_id: str, aprobada: bool, comentario: dict,
                            por: str, por_nombre: str) -> bool:
        """El supervisor aprueba u observa una tarea en la agenda de su dueno (bajo bloqueo)."""
        hecho = []

        def cambiar(items):
            for r in items:
                if r.id == rec_id and (r.aprobacion or {}).get("estado") == "pendiente":
                    r.aprobacion = dict(r.aprobacion, estado="aprobada" if aprobada else "observada",
                                        resuelta=comentario["fecha"], por=por, por_nombre=por_nombre,
                                        comentario=comentario.get("motivo", comentario.get("texto", "")))
                    if r.bloqueado_por.startswith("visto bueno"):
                        r.bloqueado_por, r.bloqueado_desde = "", None
                    r.bitacora = _unir_bitacora(r.bitacora, [comentario])
                    r.tocar(("aprobada" if aprobada else "observada") + f" por {por_nombre}", por)
                    hecho.append(r)
            return items
        self.modificar_agenda(usuario, cambiar)
        return bool(hecho)

    def comentar(self, usuario: str, rec_id: str, comentario: dict) -> bool:
        """Agrega un comentario a la bitacora de una tarea de otra persona (bajo bloqueo)."""
        hecho = []

        def cambiar(items):
            for r in items:
                if r.id == rec_id:
                    r.bitacora = _unir_bitacora(r.bitacora, [comentario])
                    r.tocar("comentario de " + comentario.get("por_nombre", ""), comentario.get("por", ""))
                    hecho.append(r)
            return items
        self.modificar_agenda(usuario, cambiar)
        return bool(hecho)

    def reasignar(self, rec: Recordatorio, a_usuario: str, a_nombre: str, por: str) -> Recordatorio:
        """Mueve un recordatorio de la agenda de su dueno a la de otro usuario.
        En la agenda origen queda una marca 'reasignado' para que el dueno anterior
        lo saque de sus pendientes al sincronizar."""
        de_usuario = rec.asignado_a
        marca = Recordatorio.from_dict(rec.to_dict())
        marca.estado = ESTADO_REASIGNADO
        marca.tocar(f"reasignado a {a_nombre}", por)

        nuevo = Recordatorio.from_dict(rec.to_dict())
        nuevo.asignado_a = a_usuario
        nuevo.asignado_a_nombre = a_nombre
        nuevo.origen = "reasignacion"
        nuevo.notificado = False
        if "red" not in nuevo.destinos:
            nuevo.destinos.append("red")
        nuevo.enlaces["red"] = str(self._agenda(a_usuario))
        for k in ("google", "outlook", "thunderbird"):  # eran calendarios del dueno anterior
            nuevo.enlaces.pop(k, None)
        nuevo.destinos = [d for d in nuevo.destinos if d in ("local", "red")]
        nuevo.tocar(f"reasignado desde {de_usuario}", por)

        if de_usuario and de_usuario != a_usuario:
            self.modificar_agenda(de_usuario, lambda items: _fusionar(items, [marca]))
        self.modificar_agenda(a_usuario, lambda items: _fusionar(items, [nuevo]))
        return nuevo


def _seguro(nombre: str) -> str:
    return "".join(c for c in nombre.lower() if c.isalnum() or c in "._-") or "usuario"


# ---------------------------------------------------------------------------
class Agenda:
    """Fachada: crea/actualiza recordatorios en local, red y Google (enlazados por id).

    `guardar_local` solo toca el archivo local (rapido, apto para el hilo de la
    interfaz). `publicar` sube a la carpeta de red y a Google (lento: llamarlo en
    segundo plano). `guardar` hace ambas cosas. El candado protege solo el archivo
    local; nunca se mantiene tomado mientras se espera a la red.
    """

    def __init__(self, cfg: Config, local: Optional[AlmacenLocal] = None, google=None):
        self.cfg = cfg
        self.local = local or AlmacenLocal()
        self.red = CarpetaCompartida(cfg.carpeta_red)
        self.google = google          # objeto con crear_evento/actualizar_evento o None
        self.outlook = None           # calendario de Outlook (mismo protocolo), o None
        self.thunderbird = None       # funcion(rec) -> uid: importa el evento en Thunderbird
        self.avance = None            # funcion() -> dict con la racha (se publica en la red)
        self.errores: list[str] = []
        self.lock = threading.RLock()

    def reconfigurar(self, cfg: Config) -> None:
        self.cfg = cfg
        self.red = CarpetaCompartida(cfg.carpeta_red)

    # --- consultas (solo local) ----------------------------------------------
    def mis_recordatorios(self) -> list[Recordatorio]:
        with self.lock:
            return self.local.todos()

    def pendientes(self) -> list[Recordatorio]:
        return [r for r in self.mis_recordatorios() if r.pendiente]

    # --- escritura -------------------------------------------------------------
    def nuevo(self, titulo: str, destinos: Iterable[str], publicar: bool = True, **kw) -> Recordatorio:
        permitidos = set(self.cfg.permisos["destinos"])
        destinos = [d for d in destinos if d in permitidos] or ["local"]
        rec = Recordatorio(
            titulo=titulo,
            creado_por=self.cfg.usuario, creado_por_nombre=self.cfg.nombre_visible,
            asignado_a=self.cfg.usuario, asignado_a_nombre=self.cfg.nombre_visible,
            destinos=list(destinos), **kw)
        rec.tocar("creado", self.cfg.usuario)
        self.guardar(rec) if publicar else self.guardar_local(rec)
        return rec

    def guardar_local(self, rec: Recordatorio) -> Recordatorio:
        rec.enlaces["local"] = True
        with self.lock:
            self.local.upsert(rec)
        return rec

    def publicar(self, rec: Recordatorio) -> list[str]:
        """Sube el recordatorio a red/Google y guarda los enlaces resultantes en local."""
        errores: list[str] = []
        enlaces: dict = {}
        for clave, nombre, cal in (("google", "Google", self.google), ("outlook", "Outlook", self.outlook)):
            if clave in rec.destinos and cal is not None and rec.dt:
                try:
                    if rec.enlaces.get(clave):
                        cal.actualizar_evento(rec)
                        if rec.enlaces.get(clave):          # Outlook puede recrear la cita
                            enlaces[clave] = rec.enlaces[clave]
                    else:
                        enlaces[clave] = cal.crear_evento(rec)
                except Exception as e:      # sin red / sin token / Outlook cerrado: se reintenta
                    errores.append(f"{nombre}: {e}")
        if "thunderbird" in rec.destinos and self.thunderbird is not None and rec.dt \
                and not rec.enlaces.get("thunderbird") and rec.pendiente:
            try:                            # solo al crear: Thunderbird pide confirmar la importacion
                enlaces["thunderbird"] = self.thunderbird(rec)
            except Exception as e:
                errores.append(f"Thunderbird: {e}")
        if "red" in rec.destinos:
            if self.red.disponible:
                try:
                    enlaces["red"] = self.red.upsert(rec)
                except Exception as e:
                    errores.append(f"Carpeta de red: {e}")
            else:
                errores.append("Carpeta de red no disponible (se sincronizará luego)")
        if enlaces:
            rec.enlaces.update(enlaces)
            with self.lock:     # releer: no pisar cambios hechos mientras se publicaba
                actual = next((r for r in self.local.todos() if r.id == rec.id), None)
                if actual is not None:
                    actual.enlaces.update(enlaces)
                    self.local.upsert(actual)
        self.errores = errores
        return errores

    def guardar(self, rec: Recordatorio) -> Recordatorio:
        self.guardar_local(rec)
        self.publicar(rec)
        return rec

    def completar(self, rec: Recordatorio, hecho: bool = True, publicar: bool = True) -> None:
        rec.marcar_hecho(hecho, self.cfg.usuario)
        self.guardar(rec) if publicar else self.guardar_local(rec)

    def eliminar_local(self, rec: Recordatorio, info: Optional[dict] = None) -> None:
        with self.lock:
            try:
                self.local.eliminar(rec.id, info)
            except TypeError:                       # almacenes simples (pruebas) sin lapidas
                self.local.eliminar(rec.id)

    def eliminar_remoto(self, rec: Recordatorio) -> list[str]:
        errores = []
        for clave, nombre, cal in (("google", "Google", self.google), ("outlook", "Outlook", self.outlook)):
            if rec.enlaces.get(clave) and cal is not None:
                try:
                    cal.eliminar_evento(rec.enlaces[clave])
                except Exception as e:
                    errores.append(f"{nombre}: {e}")
        if "red" in rec.destinos and self.red.disponible:
            try:
                self.red.modificar_agenda(rec.asignado_a,
                                          lambda items: [r for r in items if r.id != rec.id])
            except Exception as e:
                errores.append(f"Carpeta de red: {e}")
        return errores

    def eliminar(self, rec: Recordatorio) -> None:
        self.eliminar_local(rec)
        self.errores = self.eliminar_remoto(rec)

    # --- sincronizacion con la carpeta compartida (hilo de fondo) -------------
    def sincronizar(self) -> list[Recordatorio]:
        """Fusiona la agenda local con la propia en red. Devuelve los recordatorios
        que llegaron nuevos (p. ej. reasignados por un supervisor/ejecutivo)."""
        if not self.red.disponible:
            return []
        try:                                   # 1) leer red, sin candado
            self.red.registrar(self.cfg, self.avance() if self.avance else None)
            remotos = self.red.agenda(self.cfg.usuario)
        except OSError:
            return []
        borrados = self.local.borrados() if hasattr(self.local, "borrados") else set()
        viejos = [r for r in remotos if r.id in borrados]
        remotos = [r for r in remotos if r.id not in borrados]
        if viejos:                             # se borraron aqui pero quedaron en la red: se quitan alla
            ids = {r.id for r in viejos}
            try:
                self.red.modificar_agenda(self.cfg.usuario, lambda items: [r for r in items if r.id not in ids])
            except (OSError, TimeoutError):
                pass
        with self.lock:                        # 2) fusionar local, rapido
            locales = self.local.todos()
            ids_locales = {r.id for r in locales}
            llegados = [r for r in remotos if r.id not in ids_locales and r.pendiente]
            por_id = {r.id: r for r in locales}
            self.comentarios_nuevos = []           # comentarios de otros en mis tareas
            self.aprobaciones_resueltas = []       # visto bueno resuelto por el supervisor
            for r in remotos:
                previo = por_id.get(r.id)
                if previo is None:
                    continue
                if (previo.aprobacion or {}).get("estado") == "pendiente" \
                        and (r.aprobacion or {}).get("estado") in ("aprobada", "observada"):
                    self.aprobaciones_resueltas.append(r)
                vistos = {(c.get("fecha"), c.get("por"), c.get("texto")) for c in previo.bitacora or []}
                for c in r.bitacora or []:
                    if c.get("por") != self.cfg.usuario and (c.get("fecha"), c.get("por"), c.get("texto")) not in vistos:
                        self.comentarios_nuevos.append((r, c))
            fusion = _fusionar(locales, remotos)
            self.local.guardar_todos(fusion)
        ids_remotos = {r.id: r for r in remotos}
        subir = [r for r in fusion if "red" in r.destinos and r.asignado_a == self.cfg.usuario and
                 (r.id not in ids_remotos or _version(r) > _version(ids_remotos[r.id]))]
        if subir:                              # 3) empujar a red, sin candado
            try:
                self.red.modificar_agenda(self.cfg.usuario, lambda items: _fusionar(items, subir))
            except (OSError, TimeoutError):
                pass
        return llegados

    # --- equipo (ejecutivo / supervisor) - hilo de fondo -----------------------
    def equipo_visible(self) -> list[dict]:
        if not self.red.disponible:
            return []
        ver = set(self.cfg.permisos["ver_agenda_de"])
        return [u for u in self.red.usuarios()
                if u.get("perfil") in ver and u.get("usuario") != self.cfg.usuario]

    def agenda_de(self, usuario: str) -> list[Recordatorio]:
        return self.red.agenda(usuario) if self.red.disponible else []

    def reasignar(self, rec: Recordatorio, a_usuario: str, a_nombre: str) -> Recordatorio:
        if not self.cfg.puede("reasignar"):
            raise PermissionError("Tu perfil no permite reasignar")
        if not self.red.disponible:
            raise OSError("Carpeta de red no disponible")
        nuevo = self.red.reasignar(rec, a_usuario, a_nombre, self.cfg.usuario)
        if rec.asignado_a == self.cfg.usuario:     # si era mio, reflejar la marca en local
            rec.estado = ESTADO_REASIGNADO
            rec.tocar(f"reasignado a {a_nombre}", self.cfg.usuario)
            with self.lock:
                self.local.upsert(rec)
        return nuevo
