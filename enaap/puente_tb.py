"""
Puente con Thunderbird: lo que se marca como atendido en Enaap queda «leído» en Thunderbird.

Thunderbird no deja que otro programa cambie sus buzones (los mantiene abiertos y guarda el estado en
su indice), asi que lo hace un complemento de Enaap desde dentro de Thunderbird, con su API oficial:

  * Enaap deja en una cola los Message-ID a marcar (se guarda en disco: si Thunderbird esta cerrado,
    se marcan al abrirlo) y los sirve en http://127.0.0.1:<puerto>, solo dentro de esta PC y con una
    clave propia de esta instalacion.
  * El complemento pregunta cada 5 s, marca los mensajes como leidos (en IMAP, tambien en el servidor:
    Gmail, Outlook.com, Exchange…), puede abrir un mensaje en Thunderbird y avisa que termino.

El complemento (.xpi) lo arma Enaap con su puerto y su clave; se instala una vez en Thunderbird.
"""

from __future__ import annotations

import json
import logging
import secrets
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

log = logging.getLogger(__name__)

ID_COMPLEMENTO = "enaap@agente-enaap"
PUERTOS = range(47615, 47630)
VERSION = "1.5"
MAX_INTENTOS = 8                     # si no aparece en su carpeta tras unas vueltas, se deja
POR_VUELTA = 5                       # pocos por vez: Thunderbird nunca se queda pensando


class _Servidor(ThreadingHTTPServer):
    """Puerto en uso exclusivo: en Windows, SO_REUSEADDR deja «compartir» un puerto ocupado y las
    consultas llegarian a otro programa (u otra copia del puente)."""
    # Windows: SO_REUSEADDR permitiria «compartir» un puerto ocupado -> no; se pide uso exclusivo.
    # Linux/Mac: SO_REUSEADDR solo deja reusar un puerto recien cerrado (TIME_WAIT), nunca uno en uso.
    import sys as _sys
    allow_reuse_address = _sys.platform != "win32"
    daemon_threads = True

    def server_bind(self):
        import socket
        import sys
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Puente:
    def __init__(self, carpeta: Path):
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        cfg = self._leer("puente_tb.json", {})
        self.token = cfg.get("token") or secrets.token_urlsafe(24)
        self.puerto = int(cfg.get("puerto") or 0)
        cola = self._leer("tb_por_leer.json", {})
        self.leer: dict[str, int] = dict(cola.get("leer", {}))          # Message-ID -> intentos
        self.carpetas: dict[str, str] = dict(cola.get("carpetas", {}))  # Message-ID -> carpeta donde esta
        self.abrir: list[str] = list(cola.get("abrir", []))
        self.ultimo_contacto = 0.0
        self.version_complemento = ""
        self._srv = None
        # correos repetidos: {"id", "modo": analizar|limpiar, "estado", "progreso", "resultado", "csv", "incluir"}
        # Se guarda en disco: si Enaap se reinicia a mitad, la tarea sigue y su resultado no se pierde.
        self.repetidos: dict = self._leer("tb_repetidos.json", {}) or {"estado": "inactivo"}
        self._id_tarea = int(self.repetidos.get("id") or 0)
        self._ult_rep = time.time()

    # ------------------------------------------------------------------ cola
    def _leer(self, nombre, defecto):
        try:
            return json.loads((self.carpeta / nombre).read_text(encoding="utf-8"))
        except Exception:
            return defecto

    def _guardar_cola(self):
        try:
            (self.carpeta / "tb_por_leer.json").write_text(json.dumps({"leer": self.leer, "abrir": self.abrir[-20:],
                                                                       "carpetas": {k: v for k, v in self.carpetas.items()
                                                                                    if k in self.leer or k in self.abrir}}),
                                                           encoding="utf-8")
        except OSError:
            pass

    def marcar_leido(self, message_id: str, carpeta: str = "") -> None:
        mid = (message_id or "").strip()
        if not mid:
            return
        with self._lock:
            self.leer.setdefault(mid, 0)
            if carpeta:
                self.carpetas[mid] = carpeta
            if len(self.leer) > 2000:                     # nunca crece sin limite
                for k in list(self.leer)[:len(self.leer) - 2000]:
                    self.leer.pop(k, None)
            self._guardar_cola()

    def pedir_abrir(self, message_id: str, carpeta: str = "") -> None:
        with self._lock:
            self.abrir.append(message_id)
            if carpeta:
                self.carpetas[message_id] = carpeta
            self._guardar_cola()

    # ------------------------------------------------------------------ repetidos (Bandeja de entrada)
    ESPERA_MAX = 300        # s sin noticias del complemento a mitad de una tarea: Thunderbird se cerro o colgo

    def _guardar_repetidos(self) -> None:
        try:
            from .archivos import escribir_texto
            escribir_texto(self.carpeta / "tb_repetidos.json", json.dumps(self.repetidos, ensure_ascii=False))
        except OSError:
            pass

    def _csv_repetidos(self) -> None:
        """Apenas llega un resultado, su lista completa queda en un CSV (aunque la ventana este cerrada)."""
        res = self.repetidos.get("resultado") or {}
        filas = res.get("lista") or []
        if not filas:
            return
        import csv
        from datetime import datetime
        nombre = ("repetidos_movidos" if self.repetidos.get("estado") == "hecho" else "repetidos_revision")
        ruta = self.carpeta / f"{nombre}_{datetime.now():%Y%m%d_%H%M%S}.csv"
        try:
            with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh, delimiter=";")
                w.writerow(["Cuenta", "Tipo", "Asunto", "De", "Fecha", "Repetido en", "Copia que se conserva en",
                            "Message-ID"])
                for x in filas:
                    w.writerow([x.get("cuenta", ""), {"dentro": "dentro de la carpeta",
                                                      "en_bandeja": "en la Bandeja"}.get(x.get("tipo"), ""),
                                x.get("asunto", ""), x.get("de", ""), x.get("fecha", ""), x.get("en", ""),
                                x.get("carpeta", ""), x.get("mid", "")])
            self.repetidos["csv"] = str(ruta)
        except OSError:
            pass

    def pedir_repetidos(self, modo: str = "analizar", incluir: dict | None = None) -> int:
        """Pide al complemento revisar (analizar) o mover a «Repetidos (Enaap)» (limpiar) los correos de la Bandeja
        de entrada que ya estan en otra carpeta. Limpiar solo se acepta despues de un analisis."""
        with self._lock:
            if modo == "limpiar" and self.repetidos.get("estado") != "listo":
                raise ValueError("Primero hay que revisar los repetidos")
            self._id_tarea += 1
            self.repetidos = {"id": self._id_tarea, "modo": modo, "estado": "pedido", "progreso": "",
                              "resultado": self.repetidos.get("resultado") if modo == "limpiar" else None,
                              "incluir": dict(incluir or {"dentro": True, "bandeja": True}), "pedido": time.time()}
            self._ult_rep = time.time()
            self._guardar_repetidos()
            return self._id_tarea

    def estado_repetidos(self) -> dict:
        with self._lock:
            if self.repetidos.get("estado") == "en_curso" and time.time() - self._ult_rep > self.ESPERA_MAX:
                self.repetidos.update(estado="error", error="Thunderbird dejó de responder a mitad de la tarea "
                                      "(¿se cerró o se reinició?). No se perdió nada: los correos que alcanzaron a "
                                      "moverse están en «Repetidos (Enaap)». Vuelve a pulsar «Revisar».")
                self._guardar_repetidos()
            return dict(self.repetidos)

    def cancelar_repetidos(self) -> None:
        with self._lock:
            self.repetidos = {"estado": "inactivo"}
            self._guardar_repetidos()

    @property
    def conectado(self) -> bool:
        """¿El complemento pregunto hace poco (Thunderbird abierto y con el complemento)?"""
        return time.time() - self.ultimo_contacto < 30

    # ------------------------------------------------------------------ servidor local
    def iniciar(self) -> bool:
        if self._srv is not None:
            return True
        puente = self

        class _H(BaseHTTPRequestHandler):
            def log_message(self, *a):                    # sin ruido en la consola
                pass

            def _ok(self, datos, codigo=200):
                cuerpo = json.dumps(datos).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            def _clave(self, token) -> bool:
                return secrets.compare_digest(str(token or ""), puente.token)

            def do_GET(self):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                if u.path != "/pendientes" or not self._clave((q.get("token") or [""])[0]):
                    return self._ok({"error": "no"}, 403)
                puente.ultimo_contacto = time.time()
                puente.version_complemento = (q.get("v") or [""])[0]
                with puente._lock:
                    leer = list(puente.leer)[:POR_VUELTA]
                    abrir = list(puente.abrir)[:2]
                    datos = {"leer": leer, "abrir": abrir,
                             "carpetas": {m: puente.carpetas[m] for m in leer + abrir if m in puente.carpetas}}
                    if puente.repetidos.get("estado") == "en_curso" and time.time() - puente._ult_rep > 20:
                        # el complemento vuelve a preguntar sin haber terminado: Thunderbird se reinicio
                        puente.repetidos.update(estado="error", error="Thunderbird se reinició a mitad de la tarea. "
                                                "No se perdió nada: vuelve a pulsar «Revisar».")
                        puente._guardar_repetidos()
                    if puente.repetidos.get("estado") == "pedido":
                        datos["tarea"] = {"tipo": "repetidos", "id": puente.repetidos["id"],
                                          "modo": puente.repetidos["modo"],
                                          "incluir": puente.repetidos.get("incluir") or {}}
                        puente.repetidos["estado"] = "en_curso"
                        puente._ult_rep = time.time()
                        puente._guardar_repetidos()
                self._ok(datos)

            def do_POST(self):
                largo = int(self.headers.get("Content-Length") or 0)
                try:
                    # el resultado de una revision de repetidos puede traer miles de correos: hasta 64 MB
                    d = json.loads(self.rfile.read(min(largo, 64_000_000)) or b"{}")
                except ValueError:
                    return self._ok({"error": "json"}, 400)
                ruta = urlparse(self.path).path
                if ruta not in ("/hecho", "/repetidos") or not self._clave(d.get("token")):
                    return self._ok({"error": "no"}, 403)
                puente.ultimo_contacto = time.time()
                if ruta == "/repetidos":                      # avance o resultado de la revision
                    with puente._lock:
                        if d.get("id") == puente.repetidos.get("id") and puente.repetidos.get("estado") in (
                                "en_curso", "pedido"):
                            puente._ult_rep = time.time()
                            for k in ("estado", "progreso", "resultado", "error"):
                                if k in d:
                                    puente.repetidos[k] = d[k]
                            if puente.repetidos.get("estado") in ("listo", "hecho"):
                                puente._csv_repetidos()
                            if puente.repetidos.get("estado") != "en_curso" or "resultado" in d:
                                puente._guardar_repetidos()
                            cancelar = False
                        else:
                            cancelar = True                   # tarea vieja o cancelada: el complemento para
                    return self._ok({"ok": True, "cancelar": cancelar})
                with puente._lock:
                    for mid in d.get("leer") or []:
                        puente.leer.pop(mid, None)
                        puente.carpetas.pop(mid, None)
                    for mid in d.get("no_encontrados") or []:   # aun no descargado: se reintenta unas veces
                        if mid in puente.leer:
                            puente.leer[mid] += 1
                            if puente.leer[mid] >= MAX_INTENTOS:
                                puente.leer.pop(mid, None)
                            elif mid in puente.leer:            # al final de la cola: no tapa a los demas
                                puente.leer[mid] = puente.leer.pop(mid)
                    abiertos = set(d.get("abrir") or [])
                    puente.abrir = [m for m in puente.abrir if m not in abiertos]
                    puente._guardar_cola()
                self._ok({"ok": True})

        orden = ([self.puerto] if self.puerto else []) + [p for p in PUERTOS if p != self.puerto]
        for p in orden:
            try:
                self._srv = _Servidor(("127.0.0.1", p), _H)
            except OSError:
                continue
            self.puerto = p
            break
        else:
            log.warning("No hay puerto libre para el puente con Thunderbird")
            return False
        try:
            (self.carpeta / "puente_tb.json").write_text(json.dumps({"token": self.token, "puerto": self.puerto}),
                                                         encoding="utf-8")
        except OSError:
            pass
        threading.Thread(target=self._srv.serve_forever, name="enaap-puente-tb", daemon=True).start()
        return True

    def detener(self) -> None:
        if self._srv is not None:
            self._srv.shutdown()
            self._srv.server_close()
            self._srv = None

    # ------------------------------------------------------------------ complemento
    def armar_complemento(self) -> Path:
        """Escribe el .xpi con el puerto y la clave de esta instalacion."""
        ruta = self.carpeta / "complemento_thunderbird" / "enaap_thunderbird.xpi"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        manifest = {
            "manifest_version": 2,
            "name": "Agente Enaap",
            "description": "Marca como leídos en Thunderbird los correos que atiendes en Agente Enaap y limpia "
                           "los repetidos de la Bandeja a una carpeta de revisión (solo cuando tú lo pides; nunca borra).",
            "version": VERSION,
            "author": "Agente Enaap",
            "applications": {"gecko": {"id": ID_COMPLEMENTO, "strict_min_version": "115.0"}},
            "background": {"scripts": ["background.js"]},
            "permissions": ["messagesRead", "messagesUpdate", "messagesMove", "accountsRead", "accountsFolders",
                            "http://127.0.0.1/*"],
        }
        datos = self._xpi_bytes(manifest)
        # Windows puede negarse a reemplazar el .xpi anterior (antivirus, OneDrive en Descargas, un archivo
        # bloqueado): se reintenta, luego se usa otro nombre y, como ultimo recurso, la carpeta temporal.
        import tempfile
        from .archivos import escribir_bytes
        for destino in (ruta, ruta.with_name(f"enaap_thunderbird_{VERSION}_{int(time.time())}.xpi"),
                        Path(tempfile.gettempdir()) / "AgenteEnaap" / "enaap_thunderbird.xpi"):
            try:
                escribir_bytes(destino, datos)
                return destino
            except OSError as e:
                ultimo = e
                log.warning("No pude escribir el complemento en %s: %s", destino, e)
        raise ultimo

    def _xpi_bytes(self, manifest: dict) -> bytes:
        import io
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            z.writestr("background.js", _script(self.puerto, self.token))
        return buf.getvalue()

    def actualizar_instalados(self, perfiles: list[Path]) -> list[Path]:
        """Si el complemento ya esta en un perfil y es de otra version, lo reemplaza (Thunderbird toma
        el nuevo al abrirse). No lo instala donde no estaba."""
        hechos = []
        nuevo = None
        for p in perfiles:
            dest = Path(p) / "extensions" / f"{ID_COMPLEMENTO}.xpi"
            try:
                if not dest.exists():
                    continue
                with zipfile.ZipFile(dest) as z:
                    if json.loads(z.read("manifest.json")).get("version") == VERSION:
                        continue
                nuevo = nuevo or self.armar_complemento().read_bytes()
                from .archivos import escribir_bytes
                escribir_bytes(dest, nuevo)
                hechos.append(Path(p))
            except (OSError, ValueError, KeyError, zipfile.BadZipFile):
                continue
        return hechos

    def instalar_en_perfiles(self, perfiles: list[Path]) -> list[Path]:
        """Deja el complemento en la carpeta extensions de cada perfil: Thunderbird pregunta si
        activarlo la proxima vez que se abre. Devuelve los perfiles donde se dejo."""
        from .archivos import escribir_bytes
        datos = self.armar_complemento().read_bytes()
        hechos = []
        self.fallidos: list[tuple[Path, str]] = []
        for p in perfiles:
            try:
                escribir_bytes(Path(p) / "extensions" / f"{ID_COMPLEMENTO}.xpi", datos)
                hechos.append(Path(p))
            except OSError as e:                      # p. ej. Thunderbird abierto con el complemento cargado
                self.fallidos.append((Path(p), str(e)))
        return hechos


def _script(puerto: int, token: str) -> str:
    return """// Agente Enaap: marca como leidos los correos que atiendes en Enaap.
// Busca SOLO en la carpeta del correo (o en las bandejas de entrada), pocos por vuelta, y una vuelta
// no empieza hasta que termina la anterior: Thunderbird nunca se queda congelado.
const PUERTOS = [%PUERTO%, %OTROS%];
const TOKEN = "%TOKEN%";
const VERSION = "%VERSION%";
const PAUSA = 5000;
let BASE = `http://127.0.0.1:${PUERTOS[0]}`;
let CARPETAS = null, CARPETAS_EN = 0;

const dormir = (ms) => new Promise((r) => setTimeout(r, ms));

async function pedir(base) {
  const r = await fetch(`${base}/pendientes?token=${encodeURIComponent(TOKEN)}&v=${VERSION}`);
  return r.ok ? await r.json() : null;
}

function aplanar(lista, out) {
  for (const f of lista || []) {
    out.push(f);
    aplanar(f.subFolders, out);
  }
  return out;
}

async function carpetas() {
  if (CARPETAS && Date.now() - CARPETAS_EN < 600000) return CARPETAS;
  const out = [];
  for (const a of await messenger.accounts.list()) {
    let fs = a.folders;
    if (!fs && a.rootFolder) fs = a.rootFolder.subFolders || [];
    aplanar(fs, out);
  }
  CARPETAS = out; CARPETAS_EN = Date.now();
  return out;
}

function normal(t) { return String(t || "").toLowerCase().replace(/\\.sbd$/, ""); }

async function dondeBuscar(pista) {
  const todas = await carpetas();
  const p = normal(pista);
  let elegidas = p ? todas.filter((f) => normal(f.name) === p || normal((f.path || "").split("/").pop()) === p) : [];
  if (!elegidas.length) elegidas = todas.filter((f) => f.type === "inbox" || (f.specialUse || []).includes("inbox"));
  return elegidas.slice(0, 12);
}

async function enCarpeta(limpio, f) {
  let consulta = f.id !== undefined ? { headerMessageId: limpio, folderId: f.id } : { headerMessageId: limpio, folder: f };
  let pagina;
  try { pagina = await messenger.messages.query(consulta); }
  catch (e) { pagina = await messenger.messages.query({ headerMessageId: limpio, folder: f }); }
  const todos = [];
  while (true) {
    todos.push(...pagina.messages);
    if (!pagina.id) break;
    pagina = await messenger.messages.continueList(pagina.id);
  }
  return todos;
}

async function buscar(mid, pista) {
  const limpio = mid.replace(/^<|>$/g, "");
  for (const f of await dondeBuscar(pista)) {
    const msgs = await enCarpeta(limpio, f);
    if (msgs.length) return msgs;
    await dormir(20);                       // deja respirar a la ventana de Thunderbird
  }
  return [];
}

async function ciclo() {
  let datos = null;
  try { datos = await pedir(BASE); } catch (e) { datos = null; }
  if (!datos) {                   // Enaap cambio de puerto (estaba ocupado) o esta cerrado
    for (const p of PUERTOS) {
      try {
        const d = await pedir(`http://127.0.0.1:${p}`);
        if (d) { BASE = `http://127.0.0.1:${p}`; datos = d; break; }
      } catch (e) { /* siguiente */ }
    }
    if (!datos) return;
  }
  if (datos.tarea && datos.tarea.tipo === "repetidos") {
    try { await tareaRepetidos(datos.tarea); }
    catch (e) { await avisar(datos.tarea, { estado: "error", error: String(e) }); }
  }
  const pistas = datos.carpetas || {};
  const leidos = [], noEncontrados = [], abiertos = [];
  for (const mid of (datos.leer || []).slice(0, 5)) {
    try {
      const msgs = await buscar(mid, pistas[mid]);
      if (!msgs.length) { noEncontrados.push(mid); continue; }
      for (const m of msgs) {
        if (!m.read) await messenger.messages.update(m.id, { read: true });
      }
      leidos.push(mid);
    } catch (e) {
      noEncontrados.push(mid);
    }
    await dormir(50);
  }
  for (const mid of (datos.abrir || []).slice(0, 2)) {
    try {
      const msgs = await buscar(mid, pistas[mid]);
      if (msgs.length) await messenger.messageDisplay.open({ messageId: msgs[0].id, location: "tab" });
    } catch (e) { /* sin pestaña: se ignora */ }
    abiertos.push(mid);
  }
  if (leidos.length || noEncontrados.length || abiertos.length) {
    try {
      await fetch(`${BASE}/hecho`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: TOKEN, leer: leidos, no_encontrados: noEncontrados, abrir: abiertos }),
      });
    } catch (e) { /* se reenvia en el siguiente ciclo */ }
  }
}

// ---------------------------------------------------------------- correos repetidos
// Repetido = el MISMO correo (mismo Message-ID, misma fecha al minuto, mismo asunto y remitente y casi el mismo
// tamaño) que aparece dos veces: dentro de una misma carpeta, o en la Bandeja y ademas en una carpeta.
// Analizar NO toca nada. Limpiar MUEVE los ejemplares sobrantes a «Repetidos (Enaap)» de la misma cuenta:
// NUNCA se borra nada ni se usa la Papelera. De cada correo se conserva un ejemplar en su lugar: el completo y,
// entre completos, el leido / con estrella / con etiquetas (lo ya atendido).
// No se cuentan: carpetas de busqueda guardada ni la Bandeja unificada (muestran correos de otras carpetas),
// Enviados, Borradores, Plantillas, Papelera, Spam, Bandeja de salida, «Todos» / «Importantes» de Gmail. En Gmail
// estar en la Bandeja y en una etiqueta es normal: ahi solo se buscan repetidos dentro de una misma carpeta.
const NO_DESTINO = ["trash", "junk", "drafts", "templates", "outbox", "sent", "virtual"];
const REVISION = "Repetidos (Enaap)";
const GMAIL_ESPECIALES = /^(all mail|todos|todos los correos|importantes?|important|destacados|starred|chats|spam)$/i;

function esGmail(carpetas) {
  return carpetas.some((f) => /\\[(gmail|google mail)\\]/i.test(f.path || "") || /\\[(gmail|google mail)\\]/i.test(f.name || ""));
}

function tipoDe(f) {
  const usos = f.specialUse || [];
  return f.type || usos[0] || "";
}

function esVirtual(f) {
  return f.isVirtual === true || tipoDe(f) === "virtual" || (f.specialUse || []).includes("virtual");
}

function mismaCarpeta(m, f) {                          // en una busqueda guardada, m.folder es la carpeta REAL
  if (!m.folder) return true;
  if (m.folder.id !== undefined && f.id !== undefined) return m.folder.id === f.id;
  return (m.folder.path || "") === (f.path || "") && (m.folder.accountId || "") === (f.accountId || "");
}

let FALLOS = 0;
async function avisar(tarea, datos) {
  for (let intento = 0; intento < 3; intento++) {
    try {
      const r = await fetch(`${BASE}/repetidos`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.assign({ token: TOKEN, id: tarea.id }, datos)),
      });
      if (!r.ok) throw new Error(`Enaap no aceptó el aviso (código ${r.status})`);
      const j = await r.json();
      FALLOS = 0;
      return !j.cancelar;
    } catch (e) {
      if (String(e).includes("no aceptó")) throw e;
      await dormir(1000);                               // Enaap ocupado un instante: se reintenta
    }
  }
  return false;                                         // Enaap cerrado: se detiene (nada queda a medias)
}

async function mensajesDe(f, tarea, etiqueta) {
  let pagina = await messenger.messages.list(f.id !== undefined ? f.id : f);
  const out = [];
  let ultimo = 0;
  while (true) {
    for (const m of pagina.messages) if (mismaCarpeta(m, f)) out.push(m);
    if (out.length - ultimo >= 500) {                   // carpetas grandes: se ve que avanza
      ultimo = out.length;
      if (!(await avisar(tarea, { estado: "en_curso", progreso: `${etiqueta}: ${out.length} correos leídos…` }))) {
        return null;
      }
    }
    if (!pagina.id) break;
    await dormir(15);
    pagina = await messenger.messages.continueList(pagina.id);
  }
  return out;
}

function minuto(m) {
  const d = m.date instanceof Date ? m.date.getTime() : new Date(m.date).getTime();
  return Math.floor(d / 60000);
}
function clave(m) { return `${m.headerMessageId || ""}|${minuto(m)}`; }
function plano(t) { return String(t || "").trim().toLowerCase().replace(/\\s+/g, " "); }
function fechaIso(m) { return (m.date instanceof Date ? m.date : new Date(m.date)).toISOString(); }

function mismoCorreo(a, b) {                            // ademas de la clave: asunto, remitente y tamaño parecido
  if (plano(a.subject) !== plano(b.subject) || plano(a.author) !== plano(b.author)) return false;
  const x = a.size || 0, y = b.size || 0;
  if (!x || !y) return x === y;
  return Math.min(x, y) >= 0.95 * Math.max(x, y);
}

function valor(m) {                                     // cual ejemplar se conserva (mayor = mejor)
  return (m.read ? 4 : 0) + (m.flagged ? 2 : 0) + ((m.tags || []).length ? 1 : 0);
}

// de un grupo con la misma clave: [conservar, repetidos]. Un ejemplar cortado (mucho mas chico) no cuenta.
function separar(lista) {
  const max = Math.max(...lista.map((m) => m.size || 0));
  const completos = lista.filter((m) => !max || (m.size || 0) >= 0.95 * max);
  completos.sort((x, y) => valor(y) - valor(x) || x.id - y.id);
  const queda = completos[0];
  return [queda, lista.filter((m) => m !== queda && mismoCorreo(m, queda))];
}

async function carpetaRevision(cuenta, bandeja) {
  for (const f of bandeja.subFolders || []) if (f.name === REVISION) return f;
  const raiz = cuenta.rootFolder;
  for (const f of (raiz && raiz.subFolders) || cuenta.folders || []) if (f.name === REVISION) return f;
  const intentos = [() => messenger.folders.create(bandeja, REVISION), () => messenger.folders.create(bandeja.id, REVISION)];
  if (raiz) intentos.push(() => messenger.folders.create(raiz, REVISION), () => messenger.folders.create(raiz.id, REVISION));
  intentos.push(() => messenger.folders.create(cuenta.id, REVISION));
  let error = null;
  for (const crear of intentos) {
    try { const f = await crear(); if (f) return f; } catch (e) { error = e; }
  }
  throw new Error(`No pude crear la carpeta «${REVISION}» en ${cuenta.name}: ${error}`);
}

async function mover(ids, destino) {
  try { await messenger.messages.move(ids, destino); return ids.length; }
  catch (e) {
    try { await messenger.messages.move(ids, destino.id); return ids.length; } catch (e2) { /* uno por uno */ }
  }
  let hechos = 0;                                       // alguno ya no existe (lo movio una regla): se salta
  for (const id of ids) {
    try { await messenger.messages.move([id], destino.id !== undefined ? destino.id : destino); hechos++; }
    catch (e) { /* se queda donde esta */ }
  }
  return hechos;
}

async function tareaRepetidos(tarea) {
  const incluir = Object.assign({ dentro: true, bandeja: true }, tarea.incluir || {});
  const resumen = { cuentas: [], total: 0, muestra: [], movidos: 0, no_movidos: 0, lista: [], carpeta: REVISION };
  const porCuenta = [];                                 // [cuenta, bandeja, [{id, fila}]]
  for (const a of await messenger.accounts.list()) {
    let fs = a.folders;
    if (!fs && a.rootFolder) fs = a.rootFolder.subFolders || [];
    const todas = aplanar(fs, []);
    const bandejas = todas.filter((f) => tipoDe(f) === "inbox" && !esVirtual(f));
    if (!bandejas.length) continue;
    const gmail = esGmail(todas);
    const otras = todas.filter((f) => !bandejas.includes(f) && !NO_DESTINO.includes(tipoDe(f)) && !esVirtual(f)
      && f.name !== REVISION && !(gmail && GMAIL_ESPECIALES.test(f.name || "")));
    const cuenta = { nombre: a.name, gmail, bandeja: 0, revisados: 0, repetidos: 0, en_bandeja: 0, dentro: 0,
                     por_carpeta: {} };
    const elegidos = [];
    porCuenta.push([a, bandejas[0], elegidos]);
    const anotar = (m, tipo, en, queda) => {
      cuenta.repetidos += 1;
      cuenta[tipo] += 1;
      cuenta.por_carpeta[en] = (cuenta.por_carpeta[en] || 0) + 1;
      const fila = { asunto: m.subject || "(sin asunto)", de: m.author || "", mid: m.headerMessageId,
                     fecha: fechaIso(m), en, carpeta: queda, cuenta: a.name, tipo };
      if (resumen.muestra.length < 300) resumen.muestra.push(fila);
      resumen.lista.push(fila);
      if ((tipo === "dentro" && incluir.dentro) || (tipo === "en_bandeja" && incluir.bandeja)) elegidos.push({ id: m.id, fila });
    };
    const enCarpeta = new Map();                        // clave -> ejemplares que se conservan en otras carpetas
    let n = 0;
    for (const f of [...otras, ...bandejas]) {
      const esBandeja = bandejas.includes(f);
      const etiqueta = `${a.name} · «${f.name}»`;
      if (!(await avisar(tarea, { estado: "en_curso", progreso: `${etiqueta}: revisando…` }))) return;
      const mensajes = await mensajesDe(f, tarea, etiqueta);
      if (mensajes === null) return;
      const grupos = new Map();
      for (const m of mensajes) {
        cuenta.revisados += 1;
        if (esBandeja) cuenta.bandeja += 1;
        if (!m.headerMessageId) continue;               // sin identificador: nunca se toca
        const k = clave(m);
        if (!grupos.has(k)) grupos.set(k, []);
        grupos.get(k).push(m);
      }
      for (const [k, lista] of grupos) {
        const [queda, sobran] = separar(lista);
        for (const m of sobran) anotar(m, "dentro", f.name, f.name);
        if (!esBandeja) {
          if (!enCarpeta.has(k)) enCarpeta.set(k, []);
          enCarpeta.get(k).push(Object.assign({ carpeta: f.name }, queda));
        } else if (!gmail) {
          const copia = (enCarpeta.get(k) || []).find((c) => mismoCorreo(queda, c));
          if (copia) anotar(queda, "en_bandeja", f.name, copia.carpeta);
        }
      }
      if (++n % 3 === 0) await dormir(30);
    }
    resumen.total += cuenta.repetidos;
    resumen.cuentas.push(cuenta);
  }
  if (tarea.modo !== "limpiar") {
    await avisar(tarea, { estado: "listo", progreso: "", resultado: resumen });
    return;
  }
  const total = porCuenta.reduce((t, x) => t + x[2].length, 0);
  resumen.lista = [];                                   // en la limpieza: la lista de lo que SI se movio
  for (const [a, bandeja, elegidos] of porCuenta) {
    if (!elegidos.length) continue;
    const destino = await carpetaRevision(a, bandeja);
    for (let i = 0; i < elegidos.length; i += 50) {
      if (!(await avisar(tarea, { estado: "en_curso",
        progreso: `Moviendo a «${REVISION}»: ${resumen.movidos} de ${total}` }))) return;
      const tramo = elegidos.slice(i, i + 50);
      const hechos = await mover(tramo.map((x) => x.id), destino);
      resumen.movidos += hechos;
      resumen.no_movidos += tramo.length - hechos;
      if (hechos === tramo.length) resumen.lista.push(...tramo.map((x) => x.fila));
      await dormir(200);
    }
  }
  await avisar(tarea, { estado: "hecho", progreso: "", resultado: resumen });
}

async function vueltas() {
  while (true) {                  // nunca dos vueltas a la vez
    try { await ciclo(); } catch (e) { /* la siguiente vuelta lo reintenta */ }
    await dormir(PAUSA);
  }
}

vueltas();
""".replace("%PUERTO%", str(puerto)).replace("%OTROS%", ", ".join(str(p) for p in PUERTOS if p != puerto)) \
        .replace("%TOKEN%", token).replace("%VERSION%", VERSION)


_PUENTE: Puente | None = None


def puente() -> Puente | None:
    return _PUENTE


def iniciar(carpeta: Path) -> Puente:
    global _PUENTE
    if _PUENTE is None:
        _PUENTE = Puente(carpeta)
        _PUENTE.iniciar()
    return _PUENTE
