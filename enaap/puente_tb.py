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
VERSION = "1.0"
MAX_INTENTOS = 60                    # ~5 min con Thunderbird abierto: si no aparece el mensaje, se deja


class _Servidor(ThreadingHTTPServer):
    """Puerto en uso exclusivo: en Windows, SO_REUSEADDR deja «compartir» un puerto ocupado y las
    consultas llegarian a otro programa (u otra copia del puente)."""
    allow_reuse_address = False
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
        self.abrir: list[str] = list(cola.get("abrir", []))
        self.ultimo_contacto = 0.0
        self.version_complemento = ""
        self._srv = None

    # ------------------------------------------------------------------ cola
    def _leer(self, nombre, defecto):
        try:
            return json.loads((self.carpeta / nombre).read_text(encoding="utf-8"))
        except Exception:
            return defecto

    def _guardar_cola(self):
        try:
            (self.carpeta / "tb_por_leer.json").write_text(json.dumps({"leer": self.leer, "abrir": self.abrir[-20:]}),
                                                           encoding="utf-8")
        except OSError:
            pass

    def marcar_leido(self, message_id: str) -> None:
        mid = (message_id or "").strip()
        if not mid:
            return
        with self._lock:
            self.leer.setdefault(mid, 0)
            if len(self.leer) > 2000:                     # nunca crece sin limite
                for k in list(self.leer)[:len(self.leer) - 2000]:
                    self.leer.pop(k, None)
            self._guardar_cola()

    def pedir_abrir(self, message_id: str) -> None:
        with self._lock:
            self.abrir.append(message_id)
            self._guardar_cola()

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
                    datos = {"leer": list(puente.leer)[:200], "abrir": list(puente.abrir)}
                self._ok(datos)

            def do_POST(self):
                largo = int(self.headers.get("Content-Length") or 0)
                try:
                    d = json.loads(self.rfile.read(min(largo, 2_000_000)) or b"{}")
                except ValueError:
                    return self._ok({"error": "json"}, 400)
                if urlparse(self.path).path != "/hecho" or not self._clave(d.get("token")):
                    return self._ok({"error": "no"}, 403)
                puente.ultimo_contacto = time.time()
                with puente._lock:
                    for mid in d.get("leer") or []:
                        puente.leer.pop(mid, None)
                    for mid in d.get("no_encontrados") or []:   # aun no descargado: se reintenta unas veces
                        if mid in puente.leer:
                            puente.leer[mid] += 1
                            if puente.leer[mid] >= MAX_INTENTOS:
                                puente.leer.pop(mid, None)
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
            "description": "Marca como leídos en Thunderbird los correos que atiendes en Agente Enaap.",
            "version": VERSION,
            "author": "Agente Enaap",
            "applications": {"gecko": {"id": ID_COMPLEMENTO, "strict_min_version": "115.0"}},
            "background": {"scripts": ["background.js"]},
            "permissions": ["messagesRead", "messagesUpdate", "accountsRead", "http://127.0.0.1/*"],
        }
        with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            z.writestr("background.js", _script(self.puerto, self.token))
        return ruta

    def instalar_en_perfiles(self, perfiles: list[Path]) -> list[Path]:
        """Deja el complemento en la carpeta extensions de cada perfil: Thunderbird pregunta si
        activarlo la proxima vez que se abre. Devuelve los perfiles donde se dejo."""
        xpi = self.armar_complemento()
        hechos = []
        for p in perfiles:
            try:
                dest = Path(p) / "extensions" / f"{ID_COMPLEMENTO}.xpi"
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(xpi.read_bytes())
                hechos.append(Path(p))
            except OSError:
                continue
        return hechos


def _script(puerto: int, token: str) -> str:
    return """// Agente Enaap: marca como leidos los correos que atiendes en Enaap.
const PUERTOS = [%PUERTO%, %OTROS%];
const TOKEN = "%TOKEN%";
const VERSION = "%VERSION%";
let BASE = `http://127.0.0.1:${PUERTOS[0]}`;

async function pedir(base) {
  const r = await fetch(`${base}/pendientes?token=${encodeURIComponent(TOKEN)}&v=${VERSION}`);
  return r.ok ? await r.json() : null;
}

async function buscar(mid) {
  const limpio = mid.replace(/^<|>$/g, "");
  let pagina = await messenger.messages.query({ headerMessageId: limpio });
  const todos = [];
  while (true) {
    todos.push(...pagina.messages);
    if (!pagina.id) break;
    pagina = await messenger.messages.continueList(pagina.id);
  }
  return todos;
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
    if (!datos) return;           // se reintenta en el siguiente ciclo
  }
  const leidos = [], noEncontrados = [], abiertos = [];
  for (const mid of datos.leer || []) {
    try {
      const msgs = await buscar(mid);
      if (!msgs.length) { noEncontrados.push(mid); continue; }
      for (const m of msgs) {
        if (!m.read) await messenger.messages.update(m.id, { read: true });
      }
      leidos.push(mid);
    } catch (e) {
      noEncontrados.push(mid);
    }
  }
  for (const mid of datos.abrir || []) {
    try {
      const msgs = await buscar(mid);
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

ciclo();
setInterval(ciclo, 5000);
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
