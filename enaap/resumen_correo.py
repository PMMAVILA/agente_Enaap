"""Resumen diario por correo: tus pendientes, compromisos y reuniones del dia, enviado a ti mismo."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta


def armar(nucleo, hoy: date | None = None) -> tuple[str, str, str]:
    """(asunto, html, texto plano)."""
    from .compromiso import a_dt, texto as comp_txt
    hoy = hoy or date.today()
    pend = [r for r in nucleo.agenda.pendientes() if not r.es_reunion]
    hoy_o_antes = [r for r in pend if (r.dt and r.dt.date() <= hoy) or (a_dt(r.compromiso) and a_dt(r.compromiso).date() <= hoy)
                   or not (r.dt or r.compromiso)]
    orden = {"critica": 0, "alta": 1, "media": 2, "baja": 3}
    hoy_o_antes.sort(key=lambda r: (not r.vencido, orden.get(r.prioridad, 2)))
    reuniones = [x for x in nucleo.reuniones_proximas(dias=1, atras_horas=0) if x["inicio"].date() == hoy]
    correos = nucleo.correos_pendientes() if nucleo.cfg.puede("correo") else []
    criticos = [c for c in correos if c.prioridad in ("critica", "alta")][:8]
    comp = [(t, o, f) for t, o, f in nucleo.compromisos_proximos(0)] if hasattr(nucleo, "compromisos_proximos") else []
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    asunto = f"Enaap · tu día {dias[hoy.weekday()]} {hoy:%d/%m}: {len(hoy_o_antes)} pendientes, {len(reuniones)} reuniones"

    def lista(items):
        return "<ul style='margin:4px 0 12px 0'>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>" if items else \
            "<p style='color:#6B8577;margin:4px 0 12px 0'>Nada por aquí.</p>"
    h = [f"<div style='font-family:Arial,sans-serif;font-size:14px;color:#16301F'>"
         f"<h2 style='color:#0D5A3C;margin:0 0 4px 0'>Buenos días, {html.escape(nucleo.cfg.nombre_visible.split()[0])}</h2>"
         f"<p style='color:#4A7560;margin:0 0 14px 0'>{dias[hoy.weekday()].capitalize()} {hoy:%d/%m/%Y} · "
         f"racha de {nucleo.historial.racha()} día(s) · meta {nucleo.historial.meta}</p>"]
    h.append("<h3 style='color:#3E7CB1;margin:0'>📅 Reuniones de hoy</h3>")
    h.append(lista([f"<b>{x['inicio']:%H:%M}</b> {html.escape(x['titulo'])}"
                    + (f" · {html.escape(x['lugar'])}" if x.get("lugar") else "") for x in reuniones]))
    if comp:
        h.append("<h3 style='color:#C6821E;margin:0'>◆ Compromisos que vencen</h3>")
        h.append(lista([f"{html.escape(getattr(o, 'titulo', None) or getattr(o, 'asunto', ''))} · {comp_txt(f)}"
                        for _, o, f in comp[:10]]))
    h.append("<h3 style='color:#188A5C;margin:0'>✔ Pendientes</h3>")
    h.append(lista([("<b style='color:#C0433C'>vencida</b> · " if r.vencido else "")
                    + html.escape(r.titulo) + (f" <span style='color:#6B8577'>#{html.escape(r.proyecto)}</span>"
                                               if r.proyecto else "")
                    + (f" <span style='color:#6B8577'>(esperando a {html.escape(r.bloqueado_por)})</span>"
                       if r.bloqueado_por else "") for r in hoy_o_antes[:15]]))
    if correos:
        h.append(f"<h3 style='color:#C0433C;margin:0'>✉ Correos por atender: {len(correos)}</h3>")
        h.append(lista([f"{html.escape(c.asunto)} <span style='color:#6B8577'>· {html.escape(c.remitente.split('<')[0].strip())}"
                        f"</span>" for c in criticos]))
    h.append("<p style='color:#8AA597;font-size:12px'>Enviado por Agente Enaap. Se desactiva en Configuración → Jornada.</p></div>")
    cuerpo_html = "".join(h)
    import re
    plano = re.sub(r"<li>", "• ", cuerpo_html)
    plano = re.sub(r"</(h2|h3|p|li|ul)>", "\n", plano)
    plano = html.unescape(re.sub(r"<[^>]+>", "", plano))
    return asunto, cuerpo_html, plano.strip()


def enviar(nucleo, para: str) -> str:
    """Envia el resumen. Outlook: se envia solo. Thunderbird: abre la ventana lista para «Enviar».
    Devuelve "enviado", "redactado" o lanza la excepcion."""
    asunto, cuerpo_html, plano = armar(nucleo)
    clientes = [c.get("cliente") for c in nucleo.cfg.cuentas_correo]
    if "outlook" in clientes:
        import win32com.client
        m = win32com.client.Dispatch("Outlook.Application").CreateItem(0)
        m.To, m.Subject, m.HTMLBody = para, asunto, cuerpo_html
        m.Send()
        return "enviado"
    from .mail.thunderbird import exe_thunderbird
    exe = exe_thunderbird()
    if exe:
        import subprocess
        cuerpo = cuerpo_html.replace("'", "’").replace(",", "&#44;")
        arg = f"to='{para}',subject='{asunto.replace(chr(39), '’')}',format=1,body='{cuerpo}'"
        subprocess.Popen([exe, "-compose", arg], close_fds=True, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        return "redactado"
    nucleo.redactar(para, asunto, plano)
    return "redactado"


def toca(cfg, ahora: datetime | None = None) -> bool:
    from .feriados import es_habil
    ahora = ahora or datetime.now()
    if not cfg.resumen_correo_activo or cfg.resumen_correo_ultimo == ahora.date().isoformat() or not es_habil(ahora):
        return False
    try:
        h, m = (int(x) for x in cfg.jornada_inicio.split(":")[:2])
    except ValueError:
        h, m = 8, 30
    inicio = ahora.replace(hour=h, minute=m, second=0, microsecond=0)
    return inicio <= ahora <= inicio + timedelta(hours=3)


def enviar_con_adjunto(nucleo, para: str, asunto: str, cuerpo_html: str, adjunto: str) -> str:
    """Outlook: se envia solo. Thunderbird: abre la ventana con el adjunto, lista para «Enviar»."""
    clientes = [c.get("cliente") for c in nucleo.cfg.cuentas_correo]
    if "outlook" in clientes:
        import win32com.client
        m = win32com.client.Dispatch("Outlook.Application").CreateItem(0)
        m.To, m.Subject, m.HTMLBody = para, asunto, cuerpo_html
        m.Attachments.Add(adjunto)
        m.Send()
        return "enviado"
    from pathlib import Path
    from .mail.thunderbird import exe_thunderbird
    exe = exe_thunderbird()
    if exe:
        import subprocess
        cuerpo = cuerpo_html.replace("'", "’").replace(",", "&#44;")
        arg = (f"to='{para}',subject='{asunto.replace(chr(39), '’')}',format=1,body='{cuerpo}',"
               f"attachment='{Path(adjunto).resolve().as_uri()}'")
        subprocess.Popen([exe, "-compose", arg], close_fds=True, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        return "redactado"
    nucleo.redactar(para, asunto, f"Adjunto: {adjunto}")
    return "redactado"
