# Agente Enaap

Avatar de escritorio que hace de agente de recordatorios. Usa a **Enaap**, la mascota de
MDY Call Reminder v2, y la paleta **Jade Light** del Call Reminder. Tiene tres perfiles:
**Ejecutivo**, **Supervisor** y **Agente**.

![Estados de Enaap](enaap/assets/enaap_estados.png)

## Qué hace cada perfil

| Función | Ejecutivo | Supervisor | Agente |
|---|:-:|:-:|:-:|
| Recordatorios locales y en la carpeta de red (enlazados) | ✅ | ✅ | ✅ |
| Recordatorios en Google Calendar (personal) | ✅ | — | — |
| Leer Outlook o Thunderbird, avisar de correos con asuntos vigilados | ✅ | ✅ | — |
| Prioridad y criticidad según el asunto y el tiempo sin atender | ✅ | ✅ | — |
| Convocatorias del correo pasan a… | Google Calendar | agenda local | — |
| Resumen de los últimos 20 correos al empezar el día | ✅ | ✅ | — |
| Ver la agenda del equipo en la carpeta compartida | supervisores y agentes | agentes | — |
| Reasignar tareas / asignar tareas nuevas | ✅ | ✅ | — |
| Checklist del día que se va tachando | ✅ | ✅ | ✅ |

Cada usuario se identifica con su **usuario de Windows** (`%USERNAME%`) y el **nombre** que escribe
en el asistente de la primera vez.

## El avatar

Es una ventana transparente que vive **en el fondo, sobre el escritorio**: queda detrás de tus
ventanas y no les quita el foco. **Solo pasa al frente cuando vence un recordatorio**, y vuelve
al fondo al responder el globo (o a los 90 s). Por defecto mide 150 px; se cambia con
Ctrl + rueda del mouse o desde Configuración.

| Acción | Cómo reacciona Enaap |
|---|---|
| Arrastrar con clic izquierdo | Lo levantas: patalea y se balancea. Al soltarlo cae con un "plop" |
| Arrastrar y soltar rápido | Sale volando con gravedad, rebota en los bordes y cae sobre la barra de tareas |
| Clic izquierdo | Cosquillas: se alegra |
| Pasar el mouse de lado a lado sobre él | Caricia: ojos ^ ^ y corazones |
| Clic derecho | Golpe: se marea. Con 3 golpes seguidos se enoja |
| Doble clic | Abre el panel |
| Clic central o Ctrl + clic derecho | Menú |

**Ánimo.** Cambia según la cantidad de pendientes, su criticidad y cuántos están vencidos:
- *feliz*: no hay nada pendiente
- *tranquilo*: poca carga
- *preocupado*: carga media; se vuelve ámbar
- *alerta*: hay críticos o mucha carga; se pone rojo y tiembla
- *triste*: tres o más recordatorios vencidos; llora
- *dormido*: lleva 10 minutos sin interacción y está tranquilo

**Recordatorios.** Cuando vence uno, Enaap pasa al frente de todas las ventanas, salta y muestra un
globo con los botones *Hecho*, *10 min* y *Abrir*. También manda una notificación a la bandeja.
Los demás avisos (resumen del día, tareas asignadas, correos) aparecen en el globo sin sacarlo del fondo.

**Red lenta o caída.** La carpeta compartida y Google se leen y escriben siempre en segundo plano;
la interfaz solo toca el archivo local. Antes de tocar `\\servidor\...` se comprueba en 1,5 s que
el servidor responda (puerto 445); si no responde, se reintenta al minuto.

## Cómo se enlazan los recordatorios

Cada recordatorio tiene un `id` único y se guarda con ese mismo `id` en todos sus destinos:

- **Local:** `%APPDATA%\AgenteEnaap\recordatorios.json`
- **Red:** `<carpeta>\AgenteEnaap\agenda\<usuario>.json`
- **Google:** evento con `extendedProperties.private.enaap_id`

Si se edita o completa en un lugar, el cambio se propaga a los demás. Cuando hay conflicto gana la
versión con fecha de actualización más reciente.

Al reasignar, la tarea pasa a la agenda del usuario de destino. En la agenda del dueño anterior
queda marcada como `reasignado`, y ese usuario recibe un aviso en el globo cuando su app sincroniza
(cada 60 s).

Estructura de la carpeta compartida:

```
\\10.10.100.12\<recurso>\AgenteEnaap\
    usuarios\<usuario>.json   nombre, perfil, equipo, última conexión
    agenda\<usuario>.json     recordatorios del usuario
    roles.json                (opcional) fija perfiles: {"jperez": "agente", "mgarcia": "supervisor"}
```

> **Seguridad:** sin `roles.json`, cada persona elige su perfil en el asistente. Si quieres que
> nadie pueda declararse Ejecutivo o Supervisor, crea `roles.json` en la carpeta compartida con
> permisos de solo lectura para los agentes. Para un control real, usa también los permisos NTFS
> del recurso compartido.

**Carpeta de red automática.** El asistente propone `\\10.10.100.12\`. El botón *Buscar carpetas*
lista los recursos del servidor (`net view`), *Examinar…* abre el selector de carpetas ya ubicado
en el servidor, y *Probar* comprueba que haya permiso de escritura.

## Correo

- **Outlook de escritorio:** se lee por COM (`pywin32`) desde la Bandeja de entrada del perfil por
  defecto. Las convocatorias (MeetingItem) se agendan solas.
- **Thunderbird:** se leen los archivos mbox del perfil (`%APPDATA%\Thunderbird\Profiles\...`).
  Solo se lee el final de cada bandeja, así que funciona aunque pesen varios GB. Las invitaciones
  `.ics` se agendan solas.

**Prioridad.** `puntaje = criticidad del asunto × 8 + dilación + importancia`.
- La criticidad sale de las palabras clave configurables (urgente = 5, incidencia = 4,
  aprobación = 3, …). Se comparan sin tildes ni mayúsculas.
- La dilación son las horas sin leer o sin atender, y crece más rápido cuando el asunto es crítico.
- Niveles: Crítica ≥ 45, Alta ≥ 28, Media ≥ 12.

Los correos críticos o altos sin atender se recuerdan cada 30 minutos.

## Google Calendar (perfil Ejecutivo)

1. En [Google Cloud Console](https://console.cloud.google.com/), habilita la *Google Calendar API*.
2. Crea una credencial OAuth de tipo **App de escritorio** y descarga `credentials.json`.
3. En Enaap, ve a Configuración → Google Calendar, selecciona el archivo y pulsa **Conectar con Google**.
   El token queda guardado en `%APPDATA%\AgenteEnaap\google_token.json`.

## Instalación

```bat
python -m pip install -r requirements.txt
pythonw run.py
```

Para generar el ejecutable `dist\AgenteEnaap.exe`, ejecuta `build_exe.bat`. El ejecutable incluye
las imágenes de Enaap y las fuentes Archivo.

En Configuración puedes activar **Iniciar con Windows**; usa la clave `HKCU\...\Run`.

## Pruebas

```bash
python -m pytest -q tests
```

## Estructura

```
enaap/
  app.py          arranque, asistente, bandeja y conexión de señales
  core.py         núcleo: temporizadores, correo, convocatorias, ánimo (hilo de fondo para COM/red)
  config.py       configuración, identidad Windows, permisos por perfil
  storage.py      almacén local, carpeta compartida (con lock), enlace y reasignación
  priority.py     motor de prioridad / criticidad
  mood.py         ánimo de Enaap
  summary.py      resumen de los últimos correos
  ics.py          lector de convocatorias iCalendar
  gcal.py         Google Calendar
  netshare.py     descubrimiento de \\10.10.100.12
  mail/           outlook.py (COM) · thunderbird.py (mbox)
  ui/             mascota.py (render de Enaap) · overlay.py · globo.py · panel.py · ajustes.py · estilo.py
  assets/         imágenes de Enaap, icono y fuentes Archivo (de mdy-call-reminder)
```
