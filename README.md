<p align="center"><img src="docs/readme/banner.svg" alt="Agente Enaap" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/PySide6-Qt-41CD52?logo=qt&logoColor=white" alt="PySide6">
  <img src="https://img.shields.io/badge/Windows-portable%20.exe-0078D6?logo=windows&logoColor=white" alt="Windows portable">
  <img src="https://img.shields.io/badge/Outlook%20%C2%B7%20Gmail%20%C2%B7%20Thunderbird-integrado-0F766E" alt="Correo">
  <img src="https://img.shields.io/badge/perfiles-Agente%20%C2%B7%20Supervisor%20%C2%B7%20Ejecutivo-5EEAD4" alt="Perfiles">
</p>

# Agente Enaap

Avatar de escritorio que hace de agente de recordatorios. Usa a **Enaap**, la mascota de
MDY Call Reminder v2, y la paleta **Jade Light** del Call Reminder. Tiene tres perfiles:
**Ejecutivo**, **Supervisor** y **Agente**.

![Estados de Enaap](enaap/assets/enaap_estados.png)

## ✨ Bondades

- **Todo tu día en un panel**: la tarjeta *Lo siguiente* pone delante lo urgente (un caso por vencer, una promesa al cliente, una tarea atrasada) con su cuenta regresiva y botones para resolverlo sin salir de Hoy.
- **Lee tus agendas y tus correos**: Outlook, Google Calendar y Thunderbird, con seguimiento de correos enviados, plazos dentro del correo y *Esperando respuesta*.
- **Casos con plazo de punta a punta**: el agente registra, el líder toma y el ejecutivo ve el cumplimiento; semáforo, reasignación con motivo y bitácora de cada caso.
- **Hecho para el equipo**: tablero del supervisor, línea de tiempo por persona (arrastrar para mover o reasignar), avisos, actas, reportes semanales en Excel y agenda en PDF.
- **Un avatar que acompaña**: Enaap avisa con globos, sonidos suaves y alerta en la bandeja; con disfraces que se cargan como módulos sin recompilar.
- **Rápido con el teclado**: `Ctrl+K` busca o crea en todo, `Ctrl+Alt+T` convierte lo copiado en tarea o caso y `Ctrl+Alt+L` abre el copiloto de llamada.
- **Mide tu avance**: gráficos animados de logros, completadas, correos y vencidos, rachas y metas diarias.
- **Portable**: un `.exe` que se compila en GitHub Actions; no necesita Python ni permisos de administrador.

## 📸 Capturas

> Capturas tomadas con **datos de demostración inventados**; no hay información real de clientes ni de asesores.

<p align="center"><img src="docs/readme/agenda.png" alt="Mi agenda" width="100%"></p>

<table>
<tr><td align="center" width="33%"><img src="docs/readme/avance.png" alt="Avance con gráficos y rachas"><br><sub>Avance con gráficos y rachas</sub></td><td align="center" width="33%"><img src="docs/readme/recordatorios.png" alt="Recordatorios con fecha, prioridad y destinos"><br><sub>Recordatorios con fecha, prioridad y destinos</sub></td><td align="center" width="33%"><img src="docs/readme/agenda_equipo.png" alt="Agenda del equipo en línea de tiempo"><br><sub>Agenda del equipo en línea de tiempo</sub></td></tr>
</table>

## 🧭 Cómo funciona

<p align="center"><img src="docs/readme/arquitectura.svg" alt="Flujo de Agente Enaap" width="100%"></p>

> La guía completa de cada función sigue abajo. Para instalarlo ve a [Instalación](#instalación) y para el código a [Estructura](#estructura).

---

## Diseño del panel

Menú superior en «píldora»: la sección activa es una píldora jade oscura que se desliza (si la ventana es
angosta, las demás quedan solo con icono y el nombre en el tooltip). A la derecha: Buscar (Ctrl+K),
Configuración (engranaje), tus iniciales (borde verde = red conectada, ámbar = sin red) y **Nuevo**.
Cada sección abre con su título grande y una línea de contexto. Las tarjetas de indicadores cuentan
hasta su valor, se elevan al pasar el mouse y la destacada (jade oscuro) trae un mini gráfico de 14 días.
Los avisos con **Deshacer** suben centrados abajo. Con los sonidos activos, la interfaz suena bajito al
cambiar de sección y al aparecer un aviso (se apaga aparte en Configuración → Avatar y disfraces).
Las animaciones se muestran **siempre** (muchos equipos de oficina o de escritorio remoto tienen apagadas las de Windows); en Configuración → Avatar y disfraces → **Animaciones** se elige *Siempre*, *Según Windows* o *Nunca*. El cambio de pestaña desliza y funde una imagen de cada vista, así que es fluido aunque la vista sea pesada.

**Un solo estilo en todas las ventanas.** El estilo se aplica a toda la aplicación: panel, diálogos,
cuadros de mensaje, menús, ventanas emergentes de casos, copiloto y globos del avatar. Cada ventana abre
con un fundido corto y un encabezado grande (título + línea de contexto). El botón principal es una
píldora jade oscura y los de salida (Cancelar, Cerrar, No, Quitar) quedan blancos. Los cuadros de
mensaje usan los iconos de Enaap y botones en castellano. Las alertas de casos y el copiloto entran
deslizándose desde la derecha. Solo el selector de archivos de Windows mantiene su aspecto propio.

## Lo siguiente (Hoy)

A la derecha de Hoy, una tarjeta jade oscura muestra **lo que viene**: arriba lo más próximo con su
cuenta regresiva («En 48 min», «Ahora · termina 16:00», «Vence en 25 min») y debajo **Después**, las
siguientes 4 cosas del día. Lo urgente pasa delante: un caso por vencer o vencido que lideras, una
promesa al cliente a punto de cumplirse o una tarea con hora atrasada; si no, una reunión en curso;
si no, lo más próximo.

| Lo siguiente es… | Botones |
|---|---|
| Reunión de Enaap | Abrir · Preparar (correos relacionados) · **+15 min** (la corre con Deshacer) · Acta si ya empezó |
| Reunión de Outlook / Google / Thunderbird | Abrir · Preparar · **Avisarme en 15** (no se mueve para los invitados) |
| Tarea con hora | ✔ Hecho · +15 min · Abrir |
| Caso que lideras | ✋ Lo tomo · Cerrar caso · Ver |
| Promesa al cliente | ✔ Ya le respondí · Ver |

## Avance con gráficos animados

Arriba eliges **Logros · Completadas · Correos · Vencidos** y **14 días · 8 semanas · 12 semanas**.
Cuatro tarjetas resumen el periodo (total con la comparación contra el periodo anterior, mejor día o
semana, el último y el promedio). La línea se dibuja de izquierda a derecha con su área y la meta diaria
punteada; las barras por semana suben escalonadas y la semana actual va en jade oscuro. Al pasar el
mouse, una etiqueta muestra el valor de ese punto o barra.

## Línea de tiempo del día

En **Agenda del equipo → Línea de tiempo** (supervisor y ejecutivo) y en **Mi agenda → Vista: línea de
tiempo** (todos): una fila por persona con sus reuniones (jade oscuro), tareas con hora (blanco, 30 min),
reuniones de Outlook/Google/Thunderbird (borde punteado) y casos (color del semáforo), más la línea de
«ahora» que avanza sola. Filtros **Todos · Míos** y **Todo · Reuniones · Tareas · Casos**, y flechas para
cambiar de día. Doble clic abre el detalle con su bitácora.

- Cada sesión mide su **duración real**. Para leer los títulos se usa el **zoom**: **−** / **+**
  (o Ctrl + rueda del mouse, que acerca donde está el puntero), **Ajustar a los títulos** (acerca lo justo
  para que se lean dentro de su sesión) y **Día completo** (todo el día en la ventana). Si no cabe, la línea
  se desplaza de lado con los nombres fijos; Enaap recuerda tu zoom.
- **Arrastrar de lado** cambia la hora en pasos de 15 min; aparece un aviso con **Deshacer** y el cambio
  llega a los destinos. Si es de otra persona, se escribe en su agenda en la red y le llega un aviso.
- **Arrastrar a otra fila** reasigna la tarea (pide confirmación).
- El agente solo mueve lo suyo; supervisor y ejecutivo, lo de su equipo. Las reuniones externas no se mueven.

**Casos por líder** (selector arriba, o Casos del equipo → **Línea de tiempo**): una fila por líder con su
estado (de turno, disponible, fuera de horario). Cada caso va de su registro a su vencimiento con la cuenta
regresiva; los sin tomar laten suave y las franjas sin ningún líder en horario se ven rosadas. Arrastrar un
caso a otro líder lo reasigna (pide el motivo, queda en la bitácora y en el reporte; solo líderes autorizados).

## Reportes del equipo (Avance → Equipo)

Supervisor y ejecutivo ven arriba de Avance el selector **Mío · Equipo**. En **Equipo**: **Completadas ·
Correos · Vencidos · Cumplimiento** de las últimas 8 semanas, para todo el equipo o una persona (selector
**Ver**). Tarjetas con el total (y la comparación de esta semana con las anteriores), la mejor semana, esta
semana y el promedio por persona; la línea animada por semana y las barras de esta semana por persona.
Para los líderes autorizados, la tarjeta **Casos · últimas 8 semanas**: % dentro del plazo, retención de
cancelaciones, tiempo hasta tomar (mediana) y abiertos, con barras por tipo en rojo si bajan del 80 %.
Debajo, el avance de cada persona. **Exportar a Excel** baja una hoja por indicador (personas × semanas,
con el total del equipo) y los casos por tipo.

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
| **Ctrl + clic izquierdo** | Barra rápida: recordatorio, reunión, buscar, Hoy, agenda, avance, correo, ocultar |
| Clic central o Ctrl + clic derecho | Menú |

## Disfraces

En **Configuración → Avatar → Disfraz** (o Ctrl+K y escribe «disfraz», o Ctrl+clic → Disfraz).
En **Automático** Enaap se viste solo según la fecha:

| Cuándo | Disfraz |
|---|---|
| 24 oct – 1 nov | Zombi o bruja |
| 1 – 26 dic | Papá Noel, duende o reno |
| 30 dic – 2 ene | Año Nuevo |
| 20 – 31 jul | Peruano (chullo, escarapela y bandera) |
| 13 – 14 feb | San Valentín |
| Febrero | Carnavalero |
| Tu cumpleaños (DD/MM en Configuración) | Cumpleañero |
| Días de pago y el día siguiente (15 y fin de mes por defecto) | Recién pagado |
| De 22:00 a 6:00 | Pijamada |

También a mano: Estudioso (anteojos, lápiz y corbatín), estilo anime y los módulos incluidos con los diseños del equipo: «Digimon y Dragon Ball» (6), «Pokémon» (11) y «One Piece» (10).

### Módulos de disfraces (sin recompilar)

Cada usuario marca qué módulos usa en **Configuración → Módulos de disfraces**. Un módulo es una
carpeta con `modulo.json` e imágenes PNG; se pone en la carpeta de disfraces de cada equipo
(botón «Abrir carpeta de disfraces») o en `<carpeta de red>\disfraces\` para todo el equipo.
También se instala desde un `.zip`.

El botón **Crear plantilla y ejemplo** genera un módulo funcional con `plantilla_disfraz.png`
(Enaap en 512×512) y un LEEME: dibujas el disfraz en una capa encima de la plantilla, lo exportas
como PNG transparente y editas `modulo.json`:

```json
{
  "nombre": "Graduación",
  "autor": "Comunicaciones",
  "disfraces": [{
    "clave": "toga", "nombre": "Toga y birrete", "grupo": "Graduación",
    "delante": "toga_delante.png", "detras": "toga_detras.png",
    "color_cuerpo": "#F0B9C8", "mezcla_color": 0.6,
    "sin_diadema": false, "ojos": "", "pose": "",
    "particulas": {"imagen": "estrella.png", "cantidad": 6, "tamano": 0.2},
    "fechas": [["12-15", "12-20"]]
  }]
}
```

El disfraz sigue a Enaap cuando salta, se aplasta o se mueve. `fechas` (MM-DD) hace que el modo
automático lo use esos días. Por seguridad un módulo solo trae JSON y PNG: no ejecuta código.
Usa dibujos propios o con permiso de su autor.

¿Tienes una lámina con varios Enaaps disfrazados (como las del equipo)? `herramientas/extraer_disfraces.py`
recorta cada disfraz, quita el cuerpo, los ojos y los audífonos, y lo alinea con la plantilla.

## Bloques de concentración

Ctrl+K → «Concentrarme 25 min» (o escribe «concentrar 40», «foco 1 hora»), la barra rápida
(Ctrl+clic sobre Enaap → Concentrar), el menú de la bandeja o **Nuevo → Bloque de concentración**.
Mientras dura, Enaap muestra la cuenta regresiva y **guarda los avisos que no son críticos**
(recordatorios, charlas, avisos de correo); los críticos sí aparecen. Al terminar celebra y te
muestra lo que guardó. Los minutos concentrados se suman en Hoy. Duración por defecto en
Configuración → Racha.

## Seguimiento de correos enviados

Si mandaste un correo y nadie respondió en **3 días hábiles** (configurable), aparece en Hoy →
**Esperando respuesta** y Enaap te avisa una vez al día. Un enviado cuenta como respondido si
llega un correo que lo cita, de la misma conversación de Outlook o con el mismo asunto.

- ✔ en la fila: «ya respondieron» (con Deshacer).
- Doble clic o **Insistir** en el globo: abre un correo de seguimiento ya redactado
  (responder a todos en Outlook, nuevo mensaje en Thunderbird).
- Por defecto sigue solo los asuntos vigilados; en Configuración → Correo puedes seguir todos
  los que envías (sin contar tus respuestas «RE:»).

### Esperando respuesta (Correos)

**Correos → Esperando respuesta** reúne **todos tus enviados** de los últimos 14 días (no solo los atrasados
ni solo los de asuntos vigilados), salvo tus respuestas «RE:»:

- Tarjetas: cuántos esperan (y cuántos están atrasados, más de 3 días hábiles), la **espera más larga**,
  cuánto **te responden en** (mediana) y cuántos esperan **más de lo habitual** para esa persona.
- Filtros **Esperando · Atrasados · Respondidos · Todos** y búsqueda por asunto o destinatario.
- Tabla con destinatario, asunto, cuándo lo enviaste, **la espera** (verde reciente, ámbar esperando, rojo
  atrasado; ⚠ si ya pasa 1,5 veces lo que esa persona suele tardar), lo que **suele responder** y el estado.
  En los respondidos, cuánto tardaron y quién respondió.
- **Quién tarda en responderte**: la mediana de cada destinatario y cuántos le esperan ahora.
- **Insistir** (correo de seguimiento ya redactado), **Ya respondieron**, **En 2 días**, **Abrir** y **Excel**
  (hojas «Enviados» y «Por persona»).

## Preparar reunión

15 minutos antes de cada reunión (propia, de Google, Outlook o Thunderbird) Enaap junta los
correos relacionados —la convocatoria y los que comparten las palabras clave del título— y te
los muestra en el globo: **Abrir el último** o **Ver todos** (abre Correos ya filtrado).
También en **Mi agenda → Preparar** para cualquier reunión. Se configura en Configuración → Correo.

## Tablero del equipo (supervisor y ejecutivo)

Panel → **Tablero del equipo**: por persona, la carga (verde / ámbar / rojo), pendientes,
vencidos, críticos, correos por atender, enviados sin respuesta, racha, logros de hoy, meta de
la semana y si está en línea o concentrado. Arriba, los totales del equipo y una alerta si
alguien tiene carga alta.

- **Balancear**: propone pasar tareas no críticas (primero las vencidas) de quien tiene
  más carga a quien tiene menos; marcas las que quieras y se reasignan con un clic.
- **Reparto sugerido**: si alguien está en rojo, la alerta trae el botón **Ver reparto sugerido**
  con 1 o 2 tareas por persona para pasar a quien tiene menos carga (y no está en rojo). Una vez
  al día el avatar también lo ofrece: «Luis está en rojo. ¿Paso «X» a Ana?». No mueve tareas
  bloqueadas ni con el cronómetro en marcha.
- **Más → Tendencias**: las últimas 8 semanas por persona (tareas completadas, correos atendidos,
  vencidos al cierre y % de cumplimiento de la meta) en barras, con una flecha que compara la
  semana actual con las 3 anteriores. Se exporta a Excel con un gráfico por indicador.
- **Ver su agenda** / **Asignar tarea**, o doble clic en la persona.
- Los datos salen de la carpeta compartida: cada Enaap publica su avance al sincronizar.

## Avisos del supervisor

Supervisor y ejecutivo: **Tablero del equipo → Enviar aviso** (o Ctrl+K «aviso»). El mensaje
aparece en el globo de Enaap de todo el equipo o de las personas que elijas, y en Hoy →
**Avisos del equipo** hasta que lo confirmen. Si es urgente, Enaap salta al frente.
Quien lo recibe pulsa **Entendido** (y tú ves «leyeron 3 de 5: …») o **Responder**.
Viajan por la carpeta compartida; durante la concentración los no urgentes esperan.

## Acta de reunión

Al terminar una reunión Enaap pregunta «¿Anotamos el acta?». También desde **Mi agenda → Acta**
o Ctrl+K «acta». Escribes asistentes, acuerdos y tareas con responsable, plazo y prioridad:
las tuyas se crean en tu agenda y las de otra persona quedan asignadas en la suya. El acta se
guarda como texto en `datos/actas` (y en la carpeta compartida) y se puede copiar o enviar por correo.

## Recordatorios que se repiten

Escribe como lo dirías: «Enviar reporte todos los lunes 9am», «Revisar bandeja de lunes a
viernes 8:30», «Pagar alquiler el 5 de cada mes», «Cierre contable cada fin de mes».
O en Recordatorios → **Repetir** (diario, de lunes a viernes, semanal, mensual, fin de mes,
anual). Al marcarlo como hecho, Enaap programa solo el siguiente.

## Seguimiento de las actas

Cada acta recuerda qué tareas creó. En la siguiente reunión con el mismo nombre, el aviso de
«Preparar reunión» muestra las que siguen abiertas (y si están vencidas), y la nueva acta
empieza con «Tareas del acta anterior: 2 de 3 cumplidas».

## Reporte semanal (Excel)

Ctrl+K «reporte», **Tablero del equipo → Reporte semanal**, o el viernes desde las 16:00
Enaap lo ofrece solo. Hojas: **Mi semana** (logros por día con gráfico, meta, racha,
concentración), y para supervisor/ejecutivo **Equipo** (carga, vencidos, correos, sin respuesta),
**Actas** (acuerdos y tareas cumplidas/pendientes) y **Avisos** (quién los leyó).

## Delegar un correo

En Hoy (clic derecho) o en Correos → **Más → Delegar a alguien del equipo…** eliges a la persona,
una nota y el plazo (si el correo pide uno, ya viene puesto). A ella le llega como tarea en su
agenda con el asunto, el remitente y el texto del correo. A ti te queda «Seguimiento: …» como
**bloqueada** esperando a esa persona, el correo pasa a atendido, sus comentarios de bitácora te
llegan, y cuando ella la cierra tu seguimiento se cierra solo con un aviso. Necesita la carpeta de
red.

## Plazos dentro del correo

Enaap lee el asunto y el texto del correo y detecta plazos como «para el viernes», «antes del 30»,
«a más tardar mañana», «plazo: 15/12», «en 3 días hábiles», «fin de mes» o «hoy mismo». En Hoy se
ve «📅 pide «para el viernes» (vie 27/11)», el correo sube de prioridad si el plazo es en 3 días o
menos, y con clic derecho → **Comprometerme para el 27/11** lo conviertes en compromiso.

## Proyectos, bloqueadas y cronómetro

- **En curso:** clic derecho en una tarea → **🔵 Marcar «En curso»** (o la casilla en el detalle, o
  arrastrarla en el Kanban). Pasa a la sección «En curso» arriba en Hoy con «en curso desde 10:15»,
  y tu supervisor la ve como «en curso» en la Agenda del equipo. No inicia el cronómetro (eso es
  aparte, salvo al arrastrarla en el Kanban); al bloquearla o terminarla deja de estar en curso.

- **Proyectos:** al escribir una tarea agrega `#Cierre2026`, o elígelo en el detalle o con clic
  derecho → Proyecto. En Hoy aparece el filtro **Todos los proyectos** con el avance de cada uno
  («#Cierre 2026 · 3/8 (38%)»).
- **Bloqueadas:** clic derecho → **Bloqueada: esperando a…** (una persona, un área o «firma de
  gerencia»). Pasan a la sección «Esperando a otros», no cuentan como atraso ni entran al Plan del
  día, y cada N días hábiles (Configuración → Jornada) Enaap te recuerda hacer seguimiento.
- **Cronómetro:** clic derecho → **▶ Iniciar cronómetro** (o desde el detalle). Solo corre uno a la
  vez y se detiene al marcar la tarea hecha. Con 3 o más tareas medidas por prioridad, el Plan del
  día usa tus tiempos reales (la mediana) en lugar de los fijos.

## Días hábiles con feriados del Perú

Los feriados nacionales (incluidos Jueves y Viernes Santo) ya vienen cargados. En Configuración →
Jornada agregas los **días no laborables** de tu institución, y el supervisor puede dejar
`feriados.json` en la carpeta de red (`["2026-12-24", {"fecha": "2026-12-31", "motivo": "Cierre"}]`)
para todo el equipo. Se respetan en las plantillas («día hábil 3»), los repetitivos «de lunes a
viernes», «pasar a mañana», el seguimiento de enviados, la racha y el plan/cierre del día.

## Silencio durante reuniones

Mientras dura una reunión de tu agenda (propia, Outlook, Thunderbird o Google), el avatar no habla:
guarda lo que iba a decir y al terminar te resume «Saliste de «Comité». Mientras tanto: 3 correos
nuevos y 2 avisos que guardé». Los recordatorios de reuniones y lo crítico sí pasan. Se desactiva
en Configuración → Jornada.

## Copia de seguridad

Una vez al día Enaap guarda un `.zip` con tus tareas, ajustes, historial, bitácoras y plantillas en
la carpeta `respaldos` de tus datos, y conserva las últimas 14 (configurable). En Configuración →
**Copia de seguridad**: crear una copia ahora, abrir la carpeta o **Restaurar…**: eliges la copia,
Enaap guarda antes cómo están tus datos ahora (por si te arrepientes) y se reinicia con la copia.

## Casos con plazo (agente → líder → ejecutivo)

Para que ningún caso pierda seguimiento ni se quede en un correo sin leer:

1. **El agente registra el caso**: Nuevo → **Caso** (o clic derecho en un correo → «Crear caso desde
   este correo…», o Ctrl+K «Nuevo caso»). Elige el **tipo**, pone un **título**, el N° de caso y el
   cliente (se detectan del correo si vienen), y completa el **detalle con la plantilla del tipo**.
2. **El plazo se calcula solo** según el tipo:

   | Tipo | Plazo |
   |---|---|
   | Cancelación | dentro del mismo día (hasta tu hora de salida) |
   | NC | en línea, máximo 2 horas |
   | OCC | máximo 48 horas |
   | Escalamiento de visita | 1 hora |

   Los tipos, plazos y plantillas se editan en Nuevo → «Editar tipos de caso…» (doble clic en la
   plantilla). El supervisor o el ejecutivo puede guardarlos **para todo el equipo** (carpeta de red).
3. **Se deriva al líder (supervisor)**: le llega a su agenda con el plazo y le salta un **pop-up**
   («📋 Nuevo caso derivado») con **✋ Lo tomo**. Cuando falta el 25 % del plazo (mínimo 10 min:
   30 min en una NC, 15 min en una visita) le salta **«⏰ Caso por vencer»** y se repite cada 10 min
   hasta cerrarlo. Si se vence, **«⛔ Caso vencido»** cada 20 min.
4. **Si se vence, se alerta al ejecutivo** (jefe de los supervisores) con un pop-up «⛔ Caso vencido
   en tu equipo»: tipo, líder, cuánto se pasó y si nunca lo tomaron. Va una sola vez por caso; si la
   PC del líder está apagada, lo envía el Enaap del agente.
5. **El agente ve todo el tiempo** su caso en Hoy → «Casos» con el semáforo (🟢 🟡 🔴 ⛔), cuánto
   falta, si el líder ya lo tomó, y cuando lo cierran se le cierra solo con la nota de cierre.
6. **Cerrar** pide elegir el **resultado** según el tipo (obligatorio), marcar «Se informó al
   cliente» y una nota de cómo se resolvió. A quien registró el caso le llega el aviso con el resultado.

   | Tipo | Resultados al cerrar |
   |---|---|
   | Cancelación | Ingresado · Retenido |
   | NC | Atendido · Rechazado |
   | OCC | Atendido · Rechazado |
   | Escalamiento de visita | Atendido · Rechazado |

   Se editan en «Tipos de caso» (columna «Respuestas al cerrar», separadas por coma). El resultado
   aparece en Casos del equipo, en el PDF y en el Excel (columna «Resultado» y conteo por tipo en
   «Resumen»).

7. **Todos los líderes ven todos los casos**: Tablero → Más → «📋 Casos del equipo» (o Hoy → Vistas,
   o Ctrl+K). Filtros por estado (abiertos, vencidos, cerrados), tipo, fechas y búsqueda por cliente,
   N°, agente o líder; doble clic abre el detalle con su bitácora.
8. **Bitácora exportable en PDF y Excel** (solo líderes autorizados): el reporte respeta los
   filtros. El Excel trae la hoja «Casos» (tipo, N°, cliente, agente, líder, creado, vence, tomado,
   cerrado, a tiempo, informó al cliente, alertas, días con alerta, escalado, rellamada, nota de
   cierre), la hoja «Bitácora» (cada comentario, alerta y escalamiento en orden) y un «Resumen» por tipo.
9. **Reincidencia y rellamada**: si un caso recibe alertas de plazo **2 o más días hábiles
   seguidos**, se marca como reincidente y salta un pop-up «🔁 Caso reincidente» al líder y al
   ejecutivo (una vez al día). Si el mismo N° de caso o el mismo cliente vuelve con un caso nuevo
   en los últimos 3 días, el caso se marca «🔁» y también se alerta al líder y al ejecutivo.

10. **Plazos según los días de trabajo**: se trabaja de **lunes a domingo, feriados incluidos**, y los
    plazos corren igual (Configuración → Jornada → «Casos: días de trabajo para los plazos»; ahí se
    puede quitar un día o los feriados si alguna vez cambia). Por defecto **NC (2 h), OCC (48 h) y
    Escalamiento de visita (1 h) corren las 24 horas del día**: una NC registrada el viernes 17:00 vence
    el viernes 19:00 y una OCC del viernes 10:00 vence el domingo 10:00. Si algún tipo debe contar solo
    dentro de la jornada, márcale «Horario laboral» en el editor de tipos (el sábado y el domingo usan el
    mismo horario salvo que se indique otro, p. ej. 09:00-13:00).
11. **Líder sugerido y de turno**: al registrar, Enaap propone tu líder habitual; si está ausente,
    desconectado o fuera de su horario (almuerzo, salida), propone al **líder de turno** de esa franja
    (Tablero → Más → «Líder de turno…», lo define un líder autorizado) u otro disponible.
12. **Si el líder no está, pasa a otro o al ejecutivo**: si no toma el caso en 15 min (o el 25 % del
    plazo, lo que sea menor) o está ausente, desconectado o fuera de su horario, el caso pasa al
    siguiente líder disponible (primero el de turno), hasta 2 veces. **Si no hay ningún líder
    disponible, se avisa al ejecutivo** con un pop-up «⚠ Caso sin líder disponible» y el botón
    **↪ Reasignar…** (también en Casos del equipo → «↪ Reasignar a otro líder…»). Cada paso queda en el
    reporte: columnas «Reasignaciones», «Detalle de reasignaciones» (de quién a quién, quién y por qué)
    y «Sin líder: aviso al ejecutivo», más cada evento en la hoja «Bitácora»; en el PDF ↪N y ⚠. El agente
    sigue viendo su caso aunque lo muevan.
13. **Promesa al cliente**: al registrar («Le prometí respuesta para el…») o con clic derecho →
    «📞 Promesa al cliente…». Pop-up 30 min antes y a la hora a quien tiene el caso (y al agente); si
    pasan 15 min sin «✔ Ya le respondí», se marca **incumplida** y se alerta al líder.
14. **Motivo obligatorio** al cerrar como Rechazado, Retenido o Ingresado (lista por tipo y
    resultado, editable en «Motivos y respuestas…»), y **respuesta para el cliente** armada sola según
    el resultado, con «Copiar respuesta» y «Enviar por correo…».
15. **Métricas**: tiempo hasta tomar (mediana por líder), **tasa de retención** de cancelaciones (por
    agente y por líder) y motivos más frecuentes, en Casos del equipo, en el PDF y en el Excel (hojas
    «Líderes», «Motivos» y «Retención»).
16. **Pantalla en vivo** (Tablero → Más → «📺 Pantalla en vivo de casos», F11 pantalla completa):
    contadores grandes y lista con cuenta regresiva para un monitor de la sala; se actualiza sola.
17. **Reporte automático**: en Configuración → Jornada el líder elige recibir el PDF de casos por
    correo cada día o cada lunes (Outlook lo envía solo; Thunderbird lo deja listo con el adjunto).

### Líderes autorizados

El ejecutivo define en Ctrl+K o Tablero → Más → **Líderes autorizados** quiénes pueden usar el
perfil Supervisor o Ejecutivo (se guarda en `lideres_autorizados.json` en la carpeta de red). Si
alguien que no está en la lista se pone uno de esos perfiles, Enaap **rechaza la conexión** con ese
perfil, muestra el aviso y **se reinicia con su perfil establecido**; lo mismo si lo quitan de la
lista mientras está conectado. En Configuración los perfiles no autorizados aparecen deshabilitados.
Mientras la lista no exista rige lo anterior (roles.json); la crea el primer ejecutivo. Nota: la
lista vive en la carpeta compartida, así que conviene que en Windows solo los ejecutivos tengan
permiso de escritura sobre ese archivo.

En el Tablero se ven los casos abiertos, por vencer, vencidos y sin tomar (también por persona:
📋3 ⛔1), y el PDF de indicadores trae la tabla por tipo con el **% dentro del plazo**.

## Expedientes y documentos

Enaap reconoce números de **Exp., Oficio, Memo/Memorando, Informe, Carta, Hoja de ruta (HR),
Resolución, Solicitud, Contrato y Orden de compra/servicio** («Oficio N° 123-2026-GG», «Exp. 2481»)
en asuntos, textos, tareas y actas. En Hoy el correo muestra «📁 Exp. 2481»; con clic derecho →
**Ver todo de «Exp. 2481»** (o Hoy → Vistas → Expedientes, o Ctrl+K escribiendo el número) ves en
una línea de tiempo todos los correos (también los ya atendidos que no se leen), tareas y actas de
ese número, aunque vengan de cadenas distintas.

## Plantilla sugerida

Según el tipo de correo (solicitud, consulta, convocatoria, conformidad, reclamo, plazo,
agradecimiento) Enaap marca con ⭐ la plantilla de respuesta que mejor encaja, arriba en
«Responder con…» (Hoy y Correos). Si una plantilla tiene `"tipo": "solicitud"` en el archivo, gana.

## Visto bueno (aprobaciones)

Clic derecho en una tarea → **Pedir visto bueno a mi supervisor…** (con una nota). La tarea queda
«⏳ espera visto bueno de …» y no cuenta como atraso. Al supervisor le llega un aviso y en el
Tablero aparece **Por aprobar (N)**: **✅ Aprobar** u **✏ Observar** con lo que hay que corregir.
La respuesta queda en la bitácora y a la persona le aparece el globo «Jefa aprobó / observó…».

## Matriz urgente / importante

Hoy → Vistas → **Matriz urgente / importante**: Hacer ya · Planificar · Delegar · Descartar.
Urgente = vencida o para hoy/mañana; importante = crítica, alta o de un proyecto. Arrastrar a
«Hacer ya» la sube a alta; a «Delegar» te pregunta a quién y se la pasa (te queda bloqueada como
seguimiento); a «Descartar» la cierra como descartada (o la deja ahí para después).

## Objetivos de la semana

Los lunes (hasta el miércoles) el avatar pide tus objetivos; también en Hoy → Vistas → Objetivos.
Hasta 5, con tareas vinculadas: el avance (▰▰▱▱▱ 40%) se calcula solo y aparece arriba en Hoy; sin
tareas, los marcas como logrados. Entran al reporte semanal en la hoja «Objetivos».

## Mi jornada

Avance → **🕘 Mi jornada** (o Ctrl+K): entrada y salida aproximadas de cada día (primera y última
actividad de teclado o mouse en la PC, menos el almuerzo), total y promedio del mes, y Excel. Es
privado: no se publica en la carpeta de red. Se desactiva en Configuración → Jornada.

## Resumen del día por correo

En Configuración → Jornada marca **«Cada mañana, enviarme el resumen del día por correo a…»**. Al
empezar la jornada llega un correo con tus reuniones, compromisos que vencen, pendientes y correos
por atender, para verlo desde el celular. Con Outlook se envía solo; con Thunderbird se abre listo
para «Enviar». También: Ctrl+K → «Enviarme el resumen del día por correo».

## Indicadores para gerencia

Tablero → Más → **Indicadores para gerencia (PDF)**: una página con personas, completadas en la
semana (y la diferencia con la anterior), pendientes, vencidas, cumplimiento de la meta, alertas
(carga alta, pedidos de ayuda, tareas vencidas que asignaste) y la tabla por persona.

## Buscar en todo (Ctrl+K)

Ctrl+K busca a la vez en pendientes (incluidas notas de la tarea, proyecto y **bitácora**),
correos (también el texto y los expedientes), correos atendidos antiguos del historial,
expedientes, notas, actas, avisos, plantillas y tareas hechas.

## Preguntas que te hacen en un correo

Enaap lee el texto nuevo del correo (sin la cadena citada de abajo) y detecta lo que te preguntan o
piden: «¿podrías…?», «¿me confirmas…?», «necesito que…», «por favor envía…». En Hoy se ve
«❓ 3 preguntas»; con clic derecho (o Correos → Más → Preguntas que me hacen…) se abre la lista
para marcarlas a medida que respondes.

## Resumen semanal de opcionales

Los viernes desde las 15:00 Enaap ofrece repasar los comunicados y correos en copia de la semana
(también en Correos → Más o Ctrl+K). Resalta montos (S/ 1,200), fechas (15/12, viernes 28) y
nombres tuyos o de tu equipo; primero lo que tiene algo destacado. «Marcar todos como vistos» los
atiende de una vez.

## Tiempos de respuesta

Correos → Más → **Tiempos de respuesta**: cuánto tardas en atender, por remitente o por área
(dominio), con la mediana y el más lento de los últimos 30/60/90 días. Si un **remitente clave**
espera más de 1,5 veces lo habitual (mínimo 2 h), el avatar te avisa con «Abrir» y «Recibido».

## Kanban

Hoy → **Kanban** (o Ctrl+K): tus tareas en columnas **Por hacer · En curso · Bloqueada · Hecho
(7 días)**, con filtro por proyecto. Arrastras una tarjeta: a «En curso» inicia el cronómetro, a
«Bloqueada» te pregunta a quién esperas, a «Hecho» la completa. Doble clic abre el detalle.

## Copiloto de llamada (Ctrl+Alt+L)

Al contestar una llamada pulsa **Ctrl+Alt+L** (o bandeja / Ctrl+K «llamada»): aparece una tarjeta
flotante, siempre visible y que se puede arrastrar o plegar, con **cronómetro**, cliente, N° de caso
y un espacio para anotar mientras hablas. Mientras escribes, Enaap detecta en vivo:

- el **tipo de caso** («quiere dar de baja» → Cancelación; «nota de crédito» → NC…),
- el **N° de caso / ticket** y el **cliente** («Cliente Juan Pérez», «Sra. Rosa Quispe»),
- la **promesa** que le haces («lo llamo el jueves a las 10» → jue 03/12 10:00),
- y si el cliente **ya tiene casos** en los últimos 30 días (abiertos primero): «⚠ Juan Pérez ya tiene
  1 caso…».

Al colgar: **✔ Registrar caso** (con un clic: tipo, plazo, líder sugerido, promesa y las notas con la
duración de la llamada), **Revisar…** (abre el formulario de caso lleno), **Solo tarea** o **Descartar**.

## Mapa de calor de la operación (líderes)

Tablero → Más → **🗺 Mapa de calor** (o Ctrl+K): días × horas con los casos registrados por semana
(últimas 4, 8 o 12 semanas, por tipo), los **casos que se vencieron** o los **casos por líder**,
cruzado con los líderes en horario (según su jornada y los turnos). Borde rojo = franja con casos
y ningún líder. Abajo, **recomendaciones** («Lunes 08–10 h: llega el 6 % de los casos, sobre todo NC,
y solo hay 1 líder») con **«Poner líder de turno…»**, que crea el turno en un clic.

## Tarea o caso desde lo copiado (Ctrl+Alt+T)

Copia un texto en cualquier programa (Word, WhatsApp Web, el sistema de casos, un correo…) y pulsa
**Ctrl+Alt+T**: el avatar pregunta **«¿Qué hago con lo copiado?» → ✔ Tarea · 📁 Caso**.

- **Tarea**: la primera línea es el título, el resto va a las notas, el plazo detectado («para el
  viernes») queda como compromiso y el `#proyecto` si lo escribiste. Avisa si ya tienes algo parecido
  y trae «Deshacer».
- **Caso**: abre el formulario de caso ya lleno: título (primera línea), N° de caso o ticket,
  **tipo adivinado** por las palabras (cancelación/baja → Cancelación; nota de crédito/cobro doble → NC;
  reclamo/OCC → OCC; visita/técnico → Escalamiento de visita), la plantilla del tipo con el texto
  copiado debajo y, si el texto pide una fecha («a más tardar mañana»), la **promesa al cliente**.
  Revisas, eliges el líder y «Registrar caso».

También en el menú de la bandeja y en Ctrl+K («copiado»).

## Mi tiempo por proyecto

Avance → **⏱ Mi tiempo por proyecto** (o Ctrl+K): en qué se fue la semana según el cronómetro, por
proyecto, más el tiempo en reuniones, y las tareas que más te tomaron. Se puede ver semanas
anteriores y exportar a Excel con gráfico.

## Pausas activas

Si llevas 90 minutos (configurable) usando el teclado o el mouse sin una pausa de 5 minutos, el
avatar te sugiere estirarte, tomar agua o descansar la vista, con «Pausa de 5 min» (te avisa al
volver) o «En 20 min». Nunca durante una concentración o una reunión.

## Escalamiento automático

Si una tarea que **asignaste o delegaste** vence sin cerrarse, Enaap avisa a esa persona (aviso del
equipo). Si al día hábil siguiente sigue abierta, te avisa a ti con «Reasignar…» y, si no eres
supervisor, también al supervisor del equipo. Se desactiva en Configuración → Jornada.

## Pulso del equipo

Una vez al día (con carpeta de red) el avatar pregunta «¿Cómo vas hoy?»: 😌 Tranquilo, 😅 A tope o
🙋 Necesito ayuda. El supervisor lo ve junto al nombre en el Tablero; «Necesito ayuda» le llega como
aviso urgente y aparece en la alerta del tablero. Se desactiva en Configuración → Jornada.

## Reconocimientos

En el Tablero (Más → 👏 Reconocer…) o en Agenda del equipo (👏 Reconocer, por la tarea elegida)
envías un «¡Bien hecho!». A la persona le aparece con el avatar celebrando y en el tablero se ve
el contador de la semana (👏3).

## Agenda de la semana en PDF

Mi agenda → **PDF de la semana** (o Ctrl+K): una página horizontal con tus reuniones (●),
compromisos (◆) y tareas (○) de lunes a viernes, los feriados, y abajo lo que está sin fecha o
atrasado. Lista para imprimir o enviar.

## Tareas repetidas

Al crear una tarea (barra rápida, Ctrl+K o Ctrl+Alt+T) Enaap avisa si ya tienes pendiente algo
parecido. En Hoy, los correos que ya convertiste en tarea muestran «✔ ya es tarea» o
«→ delegado a Luis», y «Recordármelo» te advierte antes de duplicar.

## Bitácora de cada tarea

En el detalle de una tarea (doble clic) hay dos pestañas: **Pasos** y **Bitácora**. En la bitácora
anotas avances, acuerdos o bloqueos; cada comentario queda con fecha y autor. En *Hoy* se ve el
último comentario bajo la tarea. El supervisor abre con doble clic una tarea en **Agenda del
equipo** y comenta ahí: el comentario se escribe en la agenda de esa persona en la carpeta de red y
a ella le aparece un globo «Nuevo comentario en tus tareas». Los comentarios nunca se pierden al
sincronizar: se unen las dos versiones.

## Alerta en el icono de la bandeja

El icono de Enaap junto al reloj de Windows muestra un **punto rojo** si tienes tareas vencidas o
críticas, o si alguien de tu equipo (supervisor/ejecutivo) tiene vencidos o carga alta, y un
**punto ámbar** con correos críticos o carga media en el equipo. Al pasar el mouse, el tooltip dice
quién y cuántos. Se actualiza cada 30 segundos.

## Plan del día

Al empezar la jornada (o con **Plan del día** en Hoy, Nuevo o Ctrl+K) Enaap acomoda tus
pendientes en los huecos libres: respeta las reuniones y el almuerzo, pone primero lo vencido
y lo crítico (si hay 2 o más críticos y un hueco grande, un **bloque de concentración**), agrupa
los correos importantes en un bloque y deja «para mañana» lo que no cabe.
**Ponerme avisos** pone aviso a la hora del plan a las tareas que no tenían hora; **Empezar
concentración** arranca el primer bloque. Jornada y almuerzo: `jornada_inicio`, `jornada_fin`,
`almuerzo`, `almuerzo_min` en la configuración.

## Traspaso por ausencia

**Nuevo → Me ausento** (o Ctrl+K «vacaciones»): fechas, motivo y a quién pasar tus pendientes
(repartidos entre el equipo según la carga, o todo a una persona). El primer día Enaap traspasa
los que vencen durante la ausencia, los vencidos y los sin fecha (las reuniones y los que se
repiten se quedan contigo). En el Tablero apareces «ausente hasta…» y no recibes balanceos.
Al volver te devuelve lo que siga pendiente y te cuenta cuántos resolvió el equipo.
Necesita la carpeta compartida.

## Más herramientas

- **Plantillas de tareas** (Nuevo → Desde una plantilla, o Ctrl+K): procesos que se repiten
  («Cierre de mes», «Ingreso de personal») con responsable (yo, una persona o automático según la
  carga), día hábil relativo, hora y prioridad. Vista previa antes de crear; se pueden compartir.
- **Retos semanales** (Tablero → Reto): el supervisor propone uno (cero vencidos el viernes,
  meta toda la semana, bandeja en cero, 5 h concentrado, nada esperando respuesta). Quien lo
  cumple aparece con 🏆 en el Tablero y desbloquea el disfraz **Campeón**.
- **Plantillas de respuesta** con {nombre}, {asunto}, {fecha}, {manana}, {mi_nombre}:
  Correos → **Responder con…**, o Ctrl+K «plantilla» para copiarla.
- **Respuesta rápida**: cuando llega un correo urgente, Enaap se asusta y el globo ofrece
  «Recibido, lo reviso hoy», «Pedir plazo» o «Abrir» (abre la respuesta lista y lo marca atendido).
  Con la bandeja en cero, Enaap celebra.
- **Crear desde lo copiado**: copia un texto y en Ctrl+K (o Ctrl+Alt+K) elige «Crear desde lo copiado».
- **Subtareas**: doble clic en un pendiente → pasos con barra de avance; al completarlos todos,
  te ofrece cerrar la tarea. En Hoy se ve «▰▰▱ 2/3 pasos».
- **Notas rápidas**: Ctrl+K «nota: …» y Ctrl+K «Mis notas» para verlas o convertirlas en tarea.
- **Búsqueda global en Ctrl+K**: también encuentra notas, actas, avisos, correos atendidos,
  tareas hechas y plantillas.
- **Cierre del día**: a la hora de salida, «Hoy resolviste 5, quedan 3 para mañana» con
  **Pasarlos al 26/11** (los reprograma al siguiente día hábil desde tu hora de entrada,
  escalonados y los críticos primero). También en Ctrl+K «Cierre del día».
- **Para mí / en copia / exonerados** (Configuración → Correo): los correos dirigidos a ti son
  pendientes; donde estás **en copia** (o llegan a un grupo) bajan de prioridad y van a Hoy →
  **En copia y comunicados (opcional)**, sin contar como pendientes. **Opcional (asuntos /
  remitentes)**: comunicados, boletines, cumpleaños, noreply… no son pendientes pero no se pierden
  (quedan en Opcionales mientras no los leas).
  En Correos, pestañas con contador: **Pendientes · Opcionales · Todos**.
- **Atender varios a la vez**: en Correos selecciona varios (Ctrl o Shift + clic, Ctrl+A) y pulsa
  **Atendido**, o **Atender todos** los que ves con el filtro. En Hoy, clic derecho en un correo →
  «Marcar los N de la sección como atendidos». Siempre con Deshacer. Tus direcciones salen de tus
  cuentas; en **Mis direcciones** agregas alias. En Outlook también se reconoce tu nombre.
- **Correo para después**: en Correos → **Para después**, o clic derecho en Hoy (en 1 hora, esta
  tarde, mañana 9:00, el lunes). El correo se esconde y vuelve a esa hora con un aviso.
- **Fecha de compromiso** (aparte del aviso): clic derecho en una tarea o correo → «Comprometerme
  para…» (hoy, mañana, el viernes, la próxima semana o una fecha), en el detalle de la tarea, en
  Recordatorios o en Correos → Más. Se ve «vence hoy», «vence vie 28/11» o «vencido hace 2 d» en
  rojo. Un correo comprometido siempre es pendiente. Al empezar la jornada Enaap avisa lo que vence
  hoy; el Plan del día lo prioriza y Correos se puede ordenar por compromiso.
- **Historial de atendidos** (Hoy → Historial, o Ctrl+K): correos atendidos y tareas terminadas día
  por día (hoy, ayer, esta semana, semana pasada, este mes o fechas), con búsqueda y Excel. Desde ahora
  guarda asunto y remitente al atender, aunque el correo luego salga del periodo leído.
- **Pestañas en Hoy**: Todo · Tareas · Correos · Opcionales · Hecho hoy, con contador.
- **Clic derecho en Hoy**: abrir, para después, responder con plantilla, posponer, pasar a mañana…
- **Jornada** en Configuración: entrada, salida, almuerzo y si quieres el plan y el cierre del día.
- **Sonidos** (apagados por defecto): Configuración → Avatar → Sonidos, con volumen y «Probar».

## Buscar o crear con Ctrl+K

Una ventana flotante para ir a cualquier opción, encontrar un pendiente, una reunión o un
correo, o **crear algo escribiéndolo como lo dirías**: «Llamar a Juan mañana 10am»,
«Reunión con TI el jueves 15:30», «Enviar informe en 2 horas urgente».

| Dónde estás | Atajo |
|---|---|
| En el escritorio o la barra de tareas | **Ctrl + K** |
| En cualquier ventana de Enaap | **Ctrl + K** |
| En cualquier otro programa | **Ctrl + Alt + K** (Ctrl+K se deja a Word, Outlook o el navegador) |

También desde el buscador del panel, la barra rápida del avatar o el menú de la bandeja.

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

## Mi agenda (todos los perfiles)

Pestaña **📅 Mi agenda**: calendario del mes con los días ocupados resaltados (en rojo si hay algo
crítico), vista de **día** o de **semana** ordenada por hora, y filtros por fuente
(⏰ Enaap · 🌐 Google · 📘 Outlook · 🐦 Thunderbird).

### Qué lee la agenda
| Fuente | Cómo se lee |
|---|---|
| Enaap (local y carpeta compartida) | Recordatorios, reuniones, sesiones y convocatorias |
| 🌐 Google Calendar | Vía API (perfil Ejecutivo conectado) |
| 📘 Outlook | Calendario predeterminado por COM, con citas repetitivas |
| 🐦 Thunderbird | Todos los calendarios del perfil (locales, CalDAV, Google suscrito), desde `calendar-data/*.sqlite`, con repeticiones y excepciones. La base se copia antes de leerla, así que no se toca la de Thunderbird. |

- Si un evento está en varias fuentes, se muestra una sola vez.
- Los calendarios se actualizan cada 10 minutos o con **↻ Actualizar calendarios**.
- Enaap avisa 10 minutos antes de los eventos de Google, Outlook y Thunderbird.

### Lo creado nuevo se sincroniza con todo
Al crear una reunión, sesión o recordatorio con hora, en **Sincronizar con** eliges los destinos:

| Destino | Cómo se escribe | Ejecutivo | Supervisor | Agente |
|---|---|:-:|:-:|:-:|
| Este equipo | Directo | ✅ | ✅ | ✅ |
| Carpeta compartida | Directo | ✅ | ✅ | ✅ |
| Google Calendar | Directo (API) | ✅ | — | — |
| Outlook | Directo (COM): crea, actualiza, marca ✔ y borra | ✅ | ✅ | — |
| Thunderbird | Calendario «Agente Enaap» suscrito (archivo local que Thunderbird relee cada minuto). Sin asistente de importación; la primera vez hay que volver a abrir Thunderbird. Refleja ediciones y lo terminado. | ✅ | ✅ | — |

- Quedan marcados por defecto todos los destinos automáticos que estén conectados.
- Si después marcas el evento como hecho o lo borras, el cambio llega a Google y Outlook.
- Solo aparecen los destinos disponibles en el equipo (por ejemplo, Outlook solo si está instalado).

**Recordatorios de sesiones.**
- Las convocatorias que llegan por correo (Outlook o un `.ics` en Thunderbird) se agendan solas
  con su hora de inicio y fin, y Enaap avisa 10 minutos antes.
- En las sesiones creadas a mano, Enaap avisa con la anticipación que elijas.

### Sincronizar todas las agendas

Con **Configuración → Calendarios → Sincronizar mis agendas** (viene activo), cada evento de Outlook, Google
y Thunderbird pasa a Enaap como un registro enlazado a su original:

- **Se puede marcar como atendido** (✔ en Mi agenda, en el globo o en «Lo siguiente») y deja de
  recordarse. Las reuniones que ya terminaron hace más de una hora quedan atendidas solas (sin sumar a la racha).
- Aparece en **Hoy**, en **«Lo siguiente»**, en la **línea de tiempo** y, por la carpeta compartida, en la
  **agenda del equipo**.
- Con **Copiarlos también a mis otros calendarios** se copia a los demás calendarios conectados
  (lo de Thunderbird a Outlook y Google, lo de Google a Outlook y Thunderbird…). La copia se crea solo en
  tu calendario: no se invita ni se avisa a nadie, y nunca vuelve al calendario de donde vino.
- Si en su calendario cambia de hora, de título o de lugar, se actualiza solo (y sus copias también); si lo
  borran o lo cancelan, desaparece de Enaap y de las copias. Una lectura vacía (Outlook cerrado, permiso de
  Google vencido) no borra nada.
- No se duplica: lo que coincide en título y día con algo de Enaap se toma como su copia, y lo que empieza
  con «✔» (una copia ya atendida) nunca se vuelve a traer.
- Su hora la manda el calendario de origen: en la línea de tiempo se ve con borde punteado y no se arrastra.
- Se sincronizan los próximos 30 días (configurable de 7 a 90). Los avisos propios de Thunderbird o de
  Google siguen siendo de esos programas.

Sin sincronizar, **Hecho** sobre un evento externo en Mi agenda igual lo deja atendido y no se vuelve a recordar.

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

**Elegir la cuenta.** Al abrir el asistente o Configuración, Enaap busca solo las cuentas de
correo del equipo: las cuentas y buzones del perfil de Outlook, y cada cuenta de cada perfil de
Thunderbird (lee `profiles.ini` y `prefs.js`). En **Trabajar con** marcas **una o varias cuentas**,
incluso mezclando Outlook y Thunderbird; sin ninguna marcada, no se lee correo. La primera vez
quedan marcadas todas las detectadas. **🔍 Buscar cuentas** vuelve a escanear. Cada correo muestra
de qué cuenta viene, y si una cuenta falla (p. ej. Outlook cerrado) las demás se siguen leyendo.

**Qué carpetas lee.** La Bandeja de entrada y, si está marcada la opción (viene marcada por
defecto), sus subcarpetas y las carpetas propias de la cuenta, por ejemplo las que llenan los
filtros o las reglas. No lee enviados, borradores, papelera, spam ni archivados. Dos correos solo
se consideran duplicados si tienen el mismo Message-ID **y** la misma fecha: algunos sistemas
automáticos repiten el Message-ID. El botón **🩺 ¿Falta un correo?** muestra qué carpetas se
leyeron y desde qué fecha, y avisa si Thunderbird no tiene descargados en el equipo los mensajes
antiguos de una cuenta IMAP.

**Dónde busca Thunderbird.** En `%APPDATA%\Thunderbird`, en la versión de la Microsoft Store
(`%LOCALAPPDATA%\Packages\…Thunderbird…`) y, si ahí no aparece, en **todas las unidades locales**
(C:, D:, USB…): baja hasta 7 niveles de carpetas, se salta las del sistema y tarda como máximo
25 s. Admite bandejas mbox y maildir ("un archivo por mensaje"). Si aun así no lo encuentra,
usa **📂 Elegir carpeta de Thunderbird…** con la ruta que muestra Thunderbird en
*Ayuda → Información para solucionar problemas → Carpeta de perfil*. Los perfiles hallados se
recuerdan para las siguientes búsquedas.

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

**Remitentes clave.** En *Configuración → Correo → Remitentes clave* anotas direcciones, dominios
(`@gerencia.pe`) o nombres («Rosa Quispe»). Sus correos suman +25 puntos, muestran el motivo
«remitente clave» y **siempre** cuentan como pendientes, aunque solo estés en copia o el asunto
parezca un comunicado.

**Agrupar por conversación.** Con la opción marcada (viene así), en *Hoy* las respuestas de un
mismo hilo (por `In-Reply-To`/`References`, la conversación de Outlook o el asunto sin «RE:» cuando
hay respuestas) se muestran en **una sola fila** con «💬 N en la conversación». Al marcarla se
atienden todos los correos del hilo, y los contadores cuentan conversaciones, no correos.
En la pestaña **Correos** también: cada conversación es una fila «▸ (3) Asunto original» con la
prioridad más alta del hilo, quiénes escribieron («Carlos, Ana») y cuántos faltan leer. Un clic en
▸ la despliega y muestra cada correo debajo («↳»). Atendido, Atender todos, Comprometerme,
Recordármelo y Delegar sobre la fila aplican a **toda la conversación**; sobre un correo desplegado,
solo a ese. *Más* tiene «Agrupar por conversación» (activar/desactivar), «Desplegar / Plegar todas»,
y la exportación a Excel deja cada conversación junta con la columna «Conversación».

## Marcar como leído en Thunderbird, Outlook y Gmail

Al marcar un correo como **atendido** en Enaap (uno, varios o toda una conversación), también queda
**leído** en su programa de correo:

- **Outlook de escritorio:** directo. Como Outlook sincroniza con su servidor, se ve leído también en
  Outlook web, Microsoft 365 y el celular.
- **Thunderbird:** con el **complemento de Enaap** (Configuración → Correo → **Thunderbird: marcar como
  leído → Instalar en Thunderbird**). Enaap lo deja en tu perfil y, la próxima vez que abras Thunderbird,
  te pregunta si lo activas. También se instala a mano: Herramientas → Complementos y temas → ⚙ →
  Instalar complemento desde archivo… (botón **Abrir carpeta del complemento**). Thunderbird 115 o posterior.
- **Gmail (y cualquier cuenta IMAP):** si la lees en Thunderbird u Outlook, el leído llega al servidor y
  se ve en Gmail web y en el celular.

Cómo funciona: Thunderbird no deja que otro programa toque sus buzones, así que lo hace el complemento
desde dentro, con su API oficial. Enaap guarda en una cola los correos a marcar (si Thunderbird está
cerrado, se marcan al abrirlo) y el complemento los pide cada 5 s a Enaap por `127.0.0.1`, solo dentro
de tu PC y con una clave propia de tu instalación. Con el complemento, **Abrir** muestra el correo en
Thunderbird mismo (sin él, como archivo .eml). El estado («✔ Conectado») se ve en Configuración.

## Google Calendar (perfil Ejecutivo)

Hay dos modos, y el usuario final no tiene que configurar nada en ninguno de ellos:

| Modo | Qué hace el usuario | Qué hace Enaap |
|---|---|---|
| **Credencial incluida** (recomendado) | Pulsa **Conectar con Google** una vez y entra con su Gmail | Crea, actualiza y tacha los eventos solo, e importa las convocatorias automáticamente |
| **Navegador** (sin credencial) | Pulsa **Guardar** en la página que se abre | Abre Google Calendar con el evento ya escrito. En las convocatorias ofrece el botón *Agregar a Google* |

### Incluir la credencial en el portable (lo hace el administrador una sola vez)

1. En [Google Cloud Console](https://console.cloud.google.com/), crea un proyecto y habilita la
   **Google Calendar API**.
2. En **Google Auth Platform** (pantalla de consentimiento):
   - Público: **Externo**.
   - Pulsa **Publicar app**. Así el acceso no vence cada 7 días.
3. En **Clientes**, crea un **ID de cliente OAuth** de tipo **App de escritorio** y descarga el JSON.
4. En GitHub, ve a este repositorio → **Settings → Secrets and variables → Actions → New repository secret**:
   - Nombre: `GOOGLE_OAUTH_CLIENT`.
   - Valor: pega el contenido completo del JSON.
5. Haz un push o ejecuta el workflow *Portable Windows*. El nuevo ZIP ya trae la credencial incluida.

Mientras Google no verifique la app, cada usuario verá una vez el aviso "Google no verificó esta
app" y tendrá que pulsar *Configuración avanzada → Ir a Agente Enaap*. Sin verificación, el límite
es de 100 usuarios.

**Si el permiso vence o se revoca** («invalid_grant: Token has been expired or revoked»), Enaap
borra el permiso guardado, avisa con el avatar y al pulsar **Conectar con Google** lo pide de nuevo.
Si vence cada 7 días, la app de Google Cloud sigue en modo «Prueba»: en Google Auth Platform →
Público pulsa **Publicar app**.

La credencial de una app de escritorio no es un secreto real: Google sabe que se puede extraer del
`.exe`. Aun así, no publiques el ZIP fuera de la empresa. Las autorizaciones de cada usuario se
guardan solo en su equipo, en `google_token.json`.

## Instalación

```bat
python -m pip install -r requirements.txt
pythonw run.py
```

Para generar el ejecutable `dist\AgenteEnaap.exe`, ejecuta `build_exe.bat`. El ejecutable incluye
las imágenes de Enaap y las fuentes Archivo.

En Configuración puedes activar **Iniciar con Windows**; usa la clave `HKCU\...\Run`.

## Racha y dashboard de avance

**Racha 🔥**
- Un día está **cumplido** si llegas a la **meta diaria** (3 por defecto, se cambia en
  Configuración). Suman los recordatorios tachados y los correos atendidos.
- También es día cumplido si ese día no tenías nada pendiente.
- Los fines de semana no rompen la racha (opcional).
- Medallas a los 3, 7, 15, 30, 60 y 100 días.
- Enaap festeja cuando cumples la meta o ganas una medalla. A partir de las 17:00 avisa cuántos
  faltan para no perder la racha.
- El historial se guarda en `datos/historial.json`.

**Pestaña 📊 Avance**
- Indicadores: racha actual, mejor racha, avance de hoy contra la meta, pendientes, vencidos y
  porcentaje de días cumplidos en los últimos 7.
- Gráfico de los últimos 14 días: las barras son lo completado y la línea, los pendientes al
  cierre de cada día. Ambos van en el mismo eje, la meta se marca con una línea punteada y al
  pasar el mouse se ve el detalle del día.
- Pendientes por prioridad y por origen.
- **Ejecutivo y Supervisor:** tabla con el avance de cada persona del equipo (racha, hoy, logros
  de 7 días, pendientes, vencidos y cumplimiento). Cada usuario publica su resumen en la carpeta
  compartida al sincronizar.
- Exportación a Excel: hoja *Mi avance* con 60 días y hoja *Equipo*.

## Rendimiento con buzones grandes

- La lectura de Thunderbird y de Outlook corre en un **proceso aparte con prioridad baja**. Por
  más que pesen los buzones, la ventana y el avatar no se traban (el GIL de Python queda fuera).
- **Lectura incremental:**
  - si el archivo del buzón creció, solo se lee lo nuevo;
  - si solo cambió una marca de leído o borrado, se relee esa cabecera;
  - si se compactó, se lee completo.
- La Bandeja de entrada se muestra primero. Las subcarpetas tienen un tope de 48 MB y de 20 s
  por revisión; lo que falte se completa en las siguientes.
- La tabla de correos es **virtual**: solo dibuja las filas que se ven, haya 30 o 30.000. El
  panel solo refresca la pestaña visible y no hace nada si está cerrado.
- `AgenteEnaap.exe --autoprueba informe.json` arma un buzón de 6.000 correos, lo lee en el
  proceso aparte y mide la traba de la interfaz. La compilación de Windows lo ejecuta y falla si
  algo no está bien.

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
