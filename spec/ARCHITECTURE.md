# Arquitectura y decisiones

## Objetivo

MITO significa **My Integrated Terminal Orchestrator**.

Continuar la idea de EAP simplificando el modelo de datos. MITO es un proyecto
independiente, no utiliza el motor de Scoop ni depende de una instalación de EAP.
El catálogo público de Scoop es la fuente del manifiesto; el motor de instalación
y activación es Python. Pocketools aporta paquetes compartidos de comandos.

## Módulos

| Módulo | Responsabilidad |
| --- | --- |
| `bootstrap.ps1`, `bootstrap.py` | Obtener y preparar el runtime privado fijado |
| `storage.py` | Rutas confinadas, JSON atómico, exclusión de mutaciones |
| `transfer.py` | HTTP/HTTPS, hashes, extracción ZIP validada y limitada |
| `catalog.py` | Snapshots de buckets, resolución y clasificación |
| `engine.py` | Dependencias, instalación, profiles, entorno y lanzamiento |
| `shortcuts.py`, `icons.py` | Accesos de apps al escritorio e iconos Pillow multirresolución |
| `ui.py` | Navegación Textual y operaciones en workers |
| `self_update.py`, `self_update_ui.py`, `update_checks.py` | Consulta diaria configurable de releases, confirmación y actualización desde un CMD externo |
| `i18n.py`, `locales/*.json` | Bundles de textos propios de MITO; idioma por gestor, también en workers |
| `__main__.py` | CLI sobre los mismos servicios de la interfaz |
| `diagnostics.py`, `startup.py`, `error_tracking.py` | Log local rotado desde arranque, captura de errores y cola persistente de PostHog |

### Trazas remotas opcionales

El log local funciona independientemente de PostHog. PowerShell escribe desde el
bootstrap inicial; diagnostics.py usa sólo la biblioteca estándar y continúa desde
bootstrap.py. Ambos escriben JSON por línea en logs/mito.log con un límite
de 1 MiB y tres copias .1..3, bajo un lock de byte compartido entre procesos. Cada
registro está acotado; un error de log no sustituye el error de aplicación. Si falla
esa ubicación se intenta %TEMP%/MITO-logs/<hash-de-raíz> y se indica la ruta. Sin
permisos en ambas ubicaciones sólo queda la consola. No se guarda un transcript de
consolas, variables, argumentos ni contenido de archivos de usuario.

CLI, UI, instalación, actualizaciones, Pocketools, configuración, hilos no controlados
y trabajos MCP aportan errores; las fases de instalación añaden contexto explícito.
startup.py guarda fallos al importar CLI y mito.cmd registra códigos nativos negativos
o 9009 a través de PowerShell. No captura fallos internos de aplicaciones externas,
cierres forzados, errores anteriores a que PowerShell pueda ejecutar el script o todos
los códigos de salida de procesos hijos. El bootstrap registra versión de Windows,
bits de proceso, PowerShell/Python, fase y salida de preparación del runtime.

Las nuevas distribuciones incluyen el proyecto público europeo de MITO y envío
activado, por autorización del propietario. `posthog.enabled=false` lo desactiva sin
desactivar el log. No se exporta la configuración privada de la instancia; las
actualizaciones conservan la configuración existente. Se envían tipo, mensaje
depurado, funciones, líneas, versión, operación, fase y componente cuando están
disponibles. Se ocultan patrones de credenciales, claves, queries de URL y rutas
conocidas de usuario/instancia; no es un detector universal de secretos en texto libre.
No se incluyen variables locales ni código fuente. UUID aleatorio por proceso y
`$process_person_profile=false`, además de `$geoip_disable=true`.

Los informes se escriben atómicamente antes del envío en logs/pending, con UUID y
fecha originales y huella del destino, sin almacenar la clave del proyecto. Hasta
100 informes de 128 KiB por ubicación, caducidad de siete días revisada al usar la
cola; al llenarse se descartan los más antiguos. Un cambio de proyecto no reenvía
informes del anterior. Python registra hasta 20 trazas distintas e intenta hasta 20
envíos por proceso; reintenta pendientes al arrancar, con un hilo daemon temporal.
PowerShell intenta hasta tres pendientes al terminar/fallar el bootstrap. Sin timers
ni servicios, y sin reintentos en bucle en una sesión. Fallos de envío se registran
localmente y conservan la cola; recepción HTTP elimina el pendiente. Dos procesos
pueden intentar el mismo UUID: la entrega no garantiza exactamente una recepción.
Python espera hasta seis segundos al cerrar; DNS puede exceder los timeouts de socket
y un envío sin confirmar permanece en disco. `posthog-check` muestra el resultado
HTTP del diagnóstico; `logs` muestra ubicaciones, sin provocar errores ni enviar.

## Contratos

El bootstrap inicial muestra una bienvenida y requiere respuesta afirmativa antes
de crear tools/staging o descargar. Cancelar sólo registra el diagnóstico local;
no se considera error remoto. La confirmación se repite tras una preparación
incompleta y se omite cuando existe el marcador del runtime. El actualizador usa
`-Approved` tras su confirmación previa; `-PreviewWelcome` sólo muestra el diálogo.

`profiles/<name>.json` contiene `workspace` relativo a `workspaces/`,
`apps` como lista ordenada de IDs `bucket/app`, `env` como objeto de cadenas y,
opcionalmente, `files` (archivos de configuración) y `trust` (sitios HTTPS).
No hay campo schema; el formato anterior sólo se convierte mediante migrate-storage.
El nombre viene del archivo.
El inventario instalado se descubre mediante `.mito.json` en cada payload y contiene
el manifiesto completo una sola vez por instalación. Resolver selecciones no consulta
el catálogo; una referencia ausente produce un error explícito al activar el entorno.
Cada bucket/app tiene una única versión instalada en core/apps/<bucket>/<app>.
Versión y huella del manifiesto viven sólo en .mito.json, no en rutas ni selecciones.

Activar/desactivar cambia el profile sin instalar ni borrar payloads. Componentes
distintos pueden estar activos simultáneamente, incluidos runtimes de la misma
familia. No se detectan conflictos de runtime: PATH conserva orden de activación; env_set y aliases repetidos se
sobrescriben en ese orden, sin promesa de coherencia entre comandos y variables.

Los snapshots de bucket almacenan el origen y los manifiestos originales.
Los ZIP remotos se validan y sus manifiestos se leen directamente, sin extraer
el repositorio. La clasificación valida sintaxis de rutas sin acceder al disco;
las operaciones de archivos mantienen resolución física y confinamiento.
Importar una fuente local los copia; nunca deja un enlace necesario a C:\scoop.
Refrescar un bucket no modifica los locks de los profiles ni ejecuta código.
Al abrir el gestor, un worker consulta como máximo una vez al día local los
manifiestos de las claves instaladas,
sin depender de la activación y deduplicando claves. Lee JSON individuales de
la rama predeterminada de GitHub (bucket/ o raíz) o de la carpeta local configurada;
usa el origen del snapshot cuando no hay configuración. Fusiona cada resultado
atómicamente bajo lock, conservando las otras entradas y el manifiesto del payload.
Los errores conservan el catálogo anterior y se muestran en el log. No instala
actualizaciones automáticamente ni sincroniza catálogos completos al arrancar.

«Buscar actualizaciones» en ACCIONES repite las consultas de componentes instalados
y de MITO sin reutilizar la caché diaria; conserva la prioridad del paquete offline
de MITO y registra el nuevo resultado para siguientes arranques. Espera las consultas
del arranque antes de comenzar; cada servicio informa sus errores independientemente.
Instalar desde el catálogo refresca sólo la clave elegida desde su origen. Si falla,
conserva el catálogo y detiene esa instalación. Una versión numéricamente posterior
a la mostrada exige un diálogo con ambas versiones, Instalar y Cancelar. La aprobación
usa el plan del motor, que vuelve a validarse antes de publicar; las confirmaciones
de descargas sin hash, incluidas dependencias, siguen siendo independientes.

La instalación resuelve y valida las dependencias antes de descargar. Comprueba
hashes declarados, extrae todo el plan en staging y valida las entradas `bin`.
El log distingue descarga, extracción, preparación y validación. La extracción MSI
informa de cada CAB y del número de archivos completados; la copia al payload
también emite recuentos cada 1.000 archivos y al terminar, sin timers ni procesos
auxiliares. Los recuentos describen cada fase, no un porcentaje global estimado.
Publica las bases en rutas estables y reconstruye las copias aisladas. Conserva
los árboles anteriores en staging hasta publicar profiles y lanzadores; los errores
previos a la limpieza revierten la sustitución. Instalar un manifiesto diferente
del mismo bucket/app también sustituye el componente, incluidas dependencias.
La generación de accesos de apps es explícita desde la UI o `app-shortcut`.
El cuarto elemento de la entrada shortcuts seleccionada puede declarar un icono
relativo .ico/.exe/.dll. Se resuelve en el payload del profile, se compone con la
etiqueta y se usa también al regenerar accesos registrados (app actual o installation
legado). Icono ausente usa el ejecutable; si no puede leerse un icono, se usa MITO.
Rutas externas/traversal y formatos o índices de recurso no soportados se rechazan
en el catálogo. No se elige el icono de otra entrada de lanzamiento.
Las mutaciones usan un lock liberado por el OS
al terminar el proceso. Un cierre abrupto puede dejar staging para diagnóstico.

La persistencia genérica usa `home/persist/<bucket>/<app>/`. Los defaults quedan
guardados en `.mito-defaults` del payload. Se crean junctions para directorios y
hardlinks para archivos; el motor registra los enlaces y los reconstruye antes
de activar, también tras mover la instancia. Los enlaces de un ZIP/TAR/7z nunca
se aceptan como enlaces gestionados. Los componentes sin la combinación persist + shortcuts comparten payload y datos.
Los que declaran ambos campos utilizan copias y persistencia separadas por profile.
No hay políticas por ID. pre_install y después installer.script o installer.file se ejecutan en
PowerShell después de extraer y antes de validar/publicar;
post_install se omite y se comunica en detalles y log. Los demás pasos no soportados
bloquean la instalación. La compatibilidad se
calcula sólo a partir de campos del manifiesto. No se generan variables particulares
de Node ni VS Code: únicamente se aplican las declaradas mediante env_set.

## Home y procesos

### Pocketools compartidas

pocketools.py lee pocketool.<nombre> de config.properties. Cada origen es un Git
HTTP/HTTPS, una carpeta local absoluta heredada o la ruta portable pocketools/<nombre>.
Esta última debe coincidir exactamente con el nombre configurado.
Exige pocketool.json en la raíz con info como texto no vacío. La UI muestra las
configuradas y un botón Actualizar sólo para orígenes externos. No se gestionan runtimes, dependencias,
activaciones por profile, submódulos ni scripts de instalación.

Las fuentes remotas requieren Git en el PATH o un git.exe declarado por un componente
instalado. Clone superficial de la rama predeterminada sin checkout, sin hooks y sin
submódulos; git archive exporta el snapshot y el extractor validado de MITO lo prepara.
No se ejecutan filtros smudge ni se conserva .git. Git utiliza el proxy configurado;
sin prompt de credenciales, necesita autenticación ya disponible en Git para repos privados.
No se soporta Git LFS ni selección de ramas. Las fuentes locales copian su árbol actual
sin .git y rechazan enlaces. pocketool.json identifica el formato, no certifica sus scripts.

Para orígenes externos, la nueva copia se valida en staging antes de sustituir pocketools/<nombre> bajo lock.
Si falla la obtención o validación, se conserva la anterior. Actualizar reemplaza las
ediciones locales de la copia sincronizada y elimina archivos retirados del origen.
Sólo las raíces de paquetes configurados y válidos entran en PATH de todos los profiles;
no se añaden subcarpetas. Quitar la configuración retira esa entrada del nuevo PATH,
sin borrar archivos. pocketools/ queda fuera de Git y de las releases.

La autoría vive en pocketool_authoring.py y pocketool_editor_ui.py. Crear paquete sólo
pide nombre, descripción y Git opcional; crea pocketools/<nombre> y registra esa ruta
relativa a la instancia, sin selector de ubicación ni navegación por carpetas.
Admite reutilizar una carpeta vacía; nunca adopta silenciosamente archivos existentes.
Ese directorio es el árbol de trabajo: update valida in situ, prepara lanzadores y
conserva .git y auxiliares, sin staging ni sustitución. Se mantienen los orígenes
absolutos previos por compatibilidad, sin migrarlos automáticamente. Los demás
directorios internos siguen bloqueados como fuentes editables.
El editor exige nombres ASCII sin extensión, espacios ni nombres de dispositivo,
escribe UTF-8/CRLF (BOM para PS1), limita el contenido a 1 MiB y compara una huella
del archivo original antes de reemplazarlo atómicamente. Un cambio de nombre o tipo
retira el archivo anterior tras guardar el nuevo. No sobreescribe colisiones.
Guardar deja el comando disponible directamente; sólo los orígenes externos heredados
requieren publicar una copia. Un fallo posterior a la escritura se comunica sin
descartar el archivo guardado. No existe Aplicar cambios: los auxiliares del Explorador
ya viven en el paquete local, sin observadores ni sincronización en caliente.
Editar y Acceso directo se habilitan sólo con comando seleccionado (y profile para
el acceso); los handlers y script_path rechazan valores NoSelection sin TypeError.

pocketool_git.py maneja sólo la carpeta elegida. Los clones de autoría conservan
.git y materializan blobs regulares mediante ls-tree/cat-file, sin checkout ni
filtros; read-tree prepara el índice. Rechaza enlaces, gitlinks, nombres incompatibles
o duplicados en Windows, más de 10000 entradas, blobs mayores de 16 MiB y árboles
mayores de 64 MiB. No limita el tamaño del historial descargado por Git. Los clones
de consumo siguen usando el snapshot superficial existente. No ejecuta hooks,
fsmonitor ni filtros clean/smudge/process durante las operaciones de autoría.
Git mantiene su identidad y autenticación ya disponibles, sin diálogos de credenciales.

Antes del commit se revisan rama, HEAD, origin, estado y huellas de archivos.
Una revisión obsoleta se rechaza. Sólo los paths elegidos entran en git add y
commit --only; los demás cambios del índice se conservan. Un fallo puede dejar los
archivos seleccionados preparados, pero nunca descarta su contenido. Se bloquean
conflictos, HEAD separado y operaciones merge/rebase/cherry-pick/revert pendientes.
El push explícito usa la URL revisada y HEAD:refs/heads/<rama>, sin force, pull,
hooks, selección de ramas ni creación del remoto. Fallar el push conserva el commit;
Subir commits permite reintentar. La subida abarca los commits pendientes de la rama.
No se cambia origin si difiere de la URL solicitada. Los paquetes editables usan
la carpeta como pocketool.<nombre>; actualizar no sustituye su repositorio.
Comandos permite convertir un consumo por URL en copia local editable: clona a staging
y adjunta exclusivamente .git al árbol instalado, conservando todos sus archivos.
Si no hay copia instalada, publica el checkout validado completo. Registra después
la ruta portable. Un fallo al guardar configuración puede dejar .git adjunto; se puede
reintentar la conversión. La actualización de snapshots rechaza cualquier destino
que ya contenga .git, incluso si conserva la configuración remota anterior.

pocketool_execution.py deriva lanzadores CMD de los PS1 con nombre admitido en el
paquete cuando no existe CMD/BAT/EXE/COM homónimo. En los árboles locales los lanzadores
forman parte del repositorio y se ofrecen en la revisión Git. Se identifican por su
contenido completo: no se duplican en la lista de comandos y sólo se retiran huérfanos
sin modificaciones. Los lanzadores personalizados se conservan.
Los accesos de comandos reutilizan el compositor y diálogo de etiqueta/color,
añaden argumentos y conservan profile, paquete y archivo en core/state/pocketool-shortcuts.
Usan pocketools.ico sólo en el .lnk y apuntan al pythonw privado con pocketool-run,
que abre el Terminal y termina. Así Windows no asocia el icono del acceso de Pocketools
al ejecutable de la ventana compartida. Terminal conserva mito.ico en sus recursos y
perfiles. prepare migra los enlaces antiguos registrados cuyo destino y argumentos
siguen coincidiendo, conservando IconLocation y el resto de propiedades. Los enlaces
modificados manualmente o ausentes no se sustituyen; los fallos se registran sin bloquear
el gestor. El hijo pocketool-run --owned
resuelve el comando instalado al abrirse, construye execution_context del profile
y espera el árbol de procesos mediante ProcessJob. Los argumentos atraviesan Windows
Terminal como JSON/base64 para que sus separadores no se interpreten como acciones
de pestaña. CMD usa batch_command; PowerShell usa -NoProfile -ExecutionPolicy Bypass
-File sólo en ese proceso. Tras terminar, la pestaña espera Intro y muestra el código
de salida. No hay PATH global, dependencias automáticas ni ejecución durante Guardar.

`hooks.py` ejecuta pre_install y luego installer.script o installer.file (con override
de arquitectura) mediante
PowerShell -NoProfile -NonInteractive. Recibe contexto JSON separado del código:
$dir/$original_dir apuntan al payload temporal; $app, $bucket, $version, $manifest,
$architecture=64bit y $global=false describen la instalación. $fname contiene
el nombre local de la descarga (lista ordenada si hay varias URL), conservando
mayúsculas y el alias #/nombre. No incluye extract_to;
el script debe anteponer ese subdirectorio cuando corresponda. Un archivo ya
extraído no se conserva automáticamente para el hook. El entorno de home es
privado. $persist_dir usa la persistencia compartida o una carpeta temporal vacía
para bases aisladas; nunca toma datos de un profile para sembrar otras copias.
Se ejecuta sólo al instalar un payload nuevo, no al activarlo. Instalaciones antiguas
que omitieron el hook requieren reinstalación. Los errores abortan la publicación;
no se revierten efectos externos que el script haya causado.

installer admite dos formas excluyentes: script (texto/lista) o file (.ps1 relativo
dentro del payload) con args opcional (texto/lista de cadenas). EXE/MSI, args sin
file, la combinación file+script, keep y otros campos se rechazan en preflight.
El archivo se verifica existente y confinado después de pre_install, se ejecuta
con PowerShell sin perfil mediante el runner y se conserva en el payload.
args se tokeniza antes de sustituir $dir, $original_dir, $persist_dir, $version,
$architecture y $global (también con llaves); se pasa como array posicional,
sin evaluar expresiones. Otras variables permanecen literales. No se implementa
enlace de parámetros nombrados de PowerShell desde args ni inferencia de file.
null u objeto vacío omiten
esa fase; script vacío es una operación vacía. Cada fase usa un proceso PowerShell
nuevo con el mismo contexto y helpers; comparten archivos, no variables creadas por
el script anterior. Se aborta ante error de PowerShell, salida no cero o enlaces
no gestionados en el payload; pre_install fallido impide ejecutar installer.
La fase no se repite al activar ni al reutilizar una instalación idéntica.

Helpers iniciales: info/warn/error/abort, Expand-7zipArchive y Expand-InnoArchive
con Path, DestinationPath, ExtractDir y Removal. Ambos llaman a extractores privados
validados dentro del payload; el helper Inno admite sólo `{app}` y `{code_<Func>}`. Get-HelperPath
expone únicamente innounp e Invoke-ExternalCommand ejecuta herramientas explícitas,
comprueba su salida y puede escribir su log. Parámetros y helpers no implementados
dan error.
No se importa Scoop ni se ejecuta post_install o hooks de desinstalación.

El runner expone también `$bucketsdir`, apuntando a copias privadas de `scripts/`
de los buckets referenciados por pre_install/installer.script. El plan reconoce
rutas literales `$bucketsdir/<bucket>/scripts/...` y la variante con `$bucket`
(incluidas llaves); referencias dinámicas no resolubles se marcan no soportadas.
No analiza el contenido futuro de installer.file ni descubre referencias transitivas
en scripts auxiliares. Orígenes se toman de configuración o del índice del catálogo;
las referencias entre buckets necesitan un origen registrado, sin depender de Scoop.
Antes de ejecutar hooks, se copian recursos locales o se obtiene un ZIP GitHub
validado en staging. Recursos remotos sin hash requieren la confirmación del plan,
también en dependencias. Cambiar los orígenes invalida el plan confirmado.
Ambas fases usan la misma copia; se descarta al acabar. Se obtiene el estado actual
del origen, no un commit fijado al manifiesto consultado previamente; no hay caché
offline de recursos ni sincronización al activar. El índice sigue conteniendo sólo
manifiestos. No se importa código Python de los catálogos.

Expand-DarkArchive interpreta bundles WiX 3/Burn con cabecera v2, un CAB UX y un
CAB adjunto. Lee rangos de PE/.wixburn, contempla la firma original del engine,
extrae con 7-Zip privado y reconstruye UX/ y AttachedContainer/ desde el manifiesto
UTF-8. Valida inventario, rutas, tamaños y hashes declarados antes de copiar.
Destinos repetidos con fuentes internas distintas se admiten sólo si todos los
archivos extraídos son idénticos byte a byte; se verifica cada tamaño/hash antes
de consolidarlos en una copia. Contenido distinto aborta indicando el destino.
Fuentes internas duplicadas y colisiones archivo/directorio siguen rechazadas.
Las entradas Payload externas del manifiesto se omiten con aviso, como en el lector
de WiX: no forman parte del inventario del CAB ni se leen o descargan. Una entrada
incrustada ausente sigue siendo error; si el hook necesita un archivo externo,
fallará al intentar usarlo. Packaging desconocido y UX externo se rechazan.
Otros formatos/versiones y CAB encadenados se rechazan; no se
ejecuta el bundle ni se añade WiX al bootstrap. Expand-MsiArchive reutiliza msi.py,
sin ejecutar acciones de instalación. Ambos helpers quedan confinados al payload,
admiten Removal y MSI admite ExtractDir. Parámetros ajenos al contrato se rechazan.
El formato se contrastó con
[BurnCommon.cs](https://github.com/wixtoolset/wix3/blob/develop/src/tools/wix/BurnCommon.cs)
y [BurnReader.cs](https://github.com/wixtoolset/wix3/blob/develop/src/tools/wix/BurnReader.cs).

HOME, USERPROFILE, APPDATA, LOCALAPPDATA, TEMP, TMP, HOMEDRIVE y HOMEPATH se
construyen desde una única raíz `home/`. Engine.initialize crea allí las carpetas de
usuario conocidas (Desktop, Documents, Downloads…, AppData/LocalLow), porque Windows
no resuelve `%USERPROFILE%\<carpeta>` inexistentes. Los profiles no pueden redefinirlas. `env` se aplica después de env_set y puede
sobrescribir variables de componentes; sus valores son literales, sin expansión ni
ejecución. PATH y MITO_* también están reservadas. Nombres sin distinción de
mayúsculas, valores de cadena y limpieza al cambiar de profile en procesos hijos.
El PATH de activación anterior no se acumula al abrir otra terminal desde MITO.
`home/custom-commands` y `core/commands` se añaden sólo a procesos hijos.
Engine.context_variables lee sin activar componentes las variables de rutas gestionadas:
MITO_PROFILE, MITO_ROOT, MITO_WORKSPACE y las de home/AppData/temporales. La construcción
del entorno reutiliza esos valores. MITO_WORKSPACE es workspaces/<workspace del profile>,
absoluto y recalculado al cambiar profile o mover la instancia; comparte la reserva MITO_*.
Directorio de trabajo: las pestañas, las aplicaciones (Abrir, accesos .lnk) y los
trabajos MCP empiezan en el workspace. Los comandos de consola (`run --bin`, invocados
por los shims de bin) heredan el directorio actual de quien los llama, como cualquier
comando del PATH; sólo si no se puede leer se usa el workspace.
El editor Pocketools usa esta lectura para comentar las plantillas CMD/PS1 del profile
de referencia, sin copiar variables personalizadas ni activar componentes al abrirlo.

No hay tratamiento especial de VS Code en activación, lanzamiento ni persistencia.
Se aplica env_set/persist y los argumentos declarados por el manifiesto, igual que
para cualquier componente. Los datos antiguos por profile se conservan sin migración.

La UI ofrece apertura independiente o acoplada para cualquier aplicación lanzable,
incluidas referencias del host. El modo acoplado abre una pestaña dedicada en la
ventana nombrada de esta instancia; su título procede de la etiqueta `shortcuts`, del
ID genérico o del nombre del archivo externo. El Python de la pestaña crea el proceso
suspendido, lo asigna a un Job Object con kill-on-close y sólo entonces lo reanuda.
El handle no se hereda y pertenece al proceso de la pestaña. La pestaña espera a que
el job quede sin procesos, no sólo al ejecutable inicial. Al cerrarla, Windows cierra
el handle y termina el árbol sin incluir Windows Terminal ni otras pestañas.

Ambos modos aceptan argumentos introducidos por el usuario para ejecutables de
`shortcuts`, de `bin` y del host. Se tokenizan con las reglas de línea de comandos de
Windows y se añaden después de los argumentos fijos del manifiesto. BAT/CMD usa el
mismo transporte por variables temporales que los trabajos para evitar una segunda
expansión de `%`, `!` y metacaracteres. El runner acoplado muestra el código de salida
y espera Intro al terminar, también con código cero y ante fallo de arranque. Así
se conserva el diagnóstico de scripts que no propagan los errores de sus hijos.
Los argumentos BAT/CMD simples se transmiten sin comillas adicionales para que
las comparaciones literales de `%1` funcionen; valores vacíos, espacios y caracteres
especiales conservan comillas y el transporte por variables de una sola expansión.

Los accesos de aplicaciones guardan el modo y los argumentos elegidos y siguen
resolviendo profile y bucket/app o referencia del host al ejecutarse. Acoplado significa terminación del
árbol, no cierre elegante. Instancias previas, servicios y brokers externos no pasan
a pertenecer al job. Si no puede asignarse el proceso antes de reanudarlo, el
lanzamiento falla; no se mantiene una lista de excepciones por producto.

## Alcance de portabilidad

Longitud de la raíz: sin `LongPathsEnabled=1` en HKLM, Python y muchas herramientas
fallan con rutas de más de 260 caracteres, y los árboles de terceros (node_modules,
recursos de Electron) se preparan en core/staging y se publican en core/apps. Por eso
`bootstrap.ps1` (salvo `-Approved` del actualizador, que prepara fuera de la instancia)
y los comandos `ui`, `start` y `bootstrap` se niegan a continuar si la raíz absoluta
supera 32 caracteres; el resto de comandos (apps, shims, MCP) no se bloquea. Umbral y
mensaje compartidos por `path_limit.py` y `Get-YitoRootPathProblem`. No se usan rutas
`\\?\`: una raíz corta no garantiza que quepa cualquier árbol.

El core no registra programas ni modifica PATH global por sí mismo. Los scripts
pre_install e installer se ejecutan con los permisos del usuario y pueden modificar el host:
el entorno privado no es un sandbox. Una app declarativa puede también escribir fuera del
home mediante APIs del sistema; la clasificación `Compatible` significa que el
motor entiende su instalación, no una auditoría de todas sus escrituras.

Los ZIP rechazan traversal, rutas Windows reservadas, ADS, symlinks, entradas
duplicadas sin distinguir mayúsculas y tamaños excesivos. Se aceptan hashes
MD5, SHA-1, SHA-256 y SHA-512, además de algoritmos de digest fijo disponibles
en hashlib con prefijo explícito. Hash ausente, vacío, null o `skip` desactiva la
verificación para esa descarga. Un hash declarado inválido o distinto se rechaza. Las descargas y redirecciones
admiten HTTP y HTTPS, incluidas redirecciones de HTTPS a HTTP.

Si la verificación del certificado TLS falla (equipos con inspección TLS
corporativa o intermedios ausentes), transfer.download reintenta una vez sin
verificarlo, con o sin hash declarado, y el aviso queda en el log. Con hash, la
integridad la garantiza el hash declarado; sin hash la descarga queda sin
protección de integridad, aceptado porque esas descargas ya exigen confirmación
explícita y HTTP está permitido: MITO prioriza funcionar en todos los escenarios.

Tras un corte, transfer.download conserva los bytes recibidos y reanuda con Range
sólo si el resultado sigue siendo verificable (If-Range con ETag fuerte o
Last-Modified, o hash declarado); si no, o si el servidor no continúa el archivo,
empieza de cero. El progreso y la cancelación llegan por mito.operation: una
Operation por hilo, no-op sin ella. Cancelar interrumpe la lectura en curso y el
motor lo comprueba entre pasos hasta publish_plan; sustituir rutas estables no es
cancelable. La UI muestra OperationDialog durante instalaciones.

Descargar no cambia instalaciones ni profiles, así que Engine.install descarga
antes de tomar el lock de mutación (download_cache.prefetch, tras las confirmaciones)
y sólo extrae y publica con él. Las descargas van a la caché persistente
`core/cache/downloads/<bucket>/<app>/<huella del manifiesto>/download-N`, con
`download-N.partial` mientras llegan y un lock por componente: dentro del proceso
los hilos esperan su turno (cancelable) y otro proceso falla en el acto con un aviso;
componentes distintos se descargan a la vez sin bloquear a quien publica. Tras un cierre brusco, el siguiente intento reanuda el parcial con Range si
el manifiesto declara hash (los bytes del disco se vuelven a resumir y, si ya están
completos, no se usa la red); sin hash empieza de nuevo. Cada uso vuelve a comprobar
el hash del archivo de la caché y lo descarga otra vez si no coincide. La extracción
lee el archivo en su sitio. Publicar un componente o eliminarlo borra sus descargas;
un fallo al publicar (por ejemplo, la aplicación abierta) las conserva para reintentar
sin descargar. Cancelar sigue descartando la descarga en curso.

Descargas en segundo plano (download_queue.py, downloads_ui.py): Instalar, Actualizar
y Actualizar todos ofrecen descargar ahora (el flujo de siempre) o en segundo plano;
si la descarga ya está completa, instalan directamente. La cola vive en un hilo del
gestor, sin procesos auxiliares, y descarga en orden con Engine.download_only o
components.download_update: mismo plan, mismas comprobaciones y confirmación de
descargas sin hash antes de descargar; nunca instala ni sustituye nada. Se guarda en
core/state/download-queue.json (pendientes y descargadas; los fallos no) y continúa al
abrir el gestor; al restaurar se descartan las descargadas que ya no están en la caché
o ya están instaladas. El botón Descargas muestra el progreso y abre la lista, desde
la que se cancela, reintenta, quita (borra lo descargado sin usar) o se instala/
actualiza de forma explícita. En Inicio, el botón de actualización es verde si hay
versión nueva, amarillo («En cola»/«Descargando…», abre Descargas) mientras la cola la
descarga y azul cuando ya está descargada; se repinta sólo al cambiar de estado. Salir con descargas pendientes pide confirmación y las
pausa; cerrar la ventana no se puede impedir, pero tampoco causa daño.

La URL determina un nombre local estable: alias #/nombre o último segmento de
la ruta, decodificado y validado como nombre Windows. Se ignoran query, nombres
de redirecciones y Content-Disposition; una ruta vacía requiere alias. Se admiten
nombres sin extensión: ZIP/TAR se detectan por contenido y 7z/RAR por firma;
los demás se copian como archivos sueltos para su uso o renombrado en pre_install.
No se infiere que un archivo suelto sea un ejecutable ni se ejecuta al copiarlo.
Los nombres .jar y .ico se copian íntegros antes de detectar contenedores: un JAR
no se descomprime por tener estructura ZIP. Un alias explícito #/archivo.zip permite
solicitar extracción. Los JAR declarados en bin o shortcuts se lanzan con java.exe
-jar, resolviendo Java por el PATH del profile y conservando argumentos, entorno y
workspace. Falta de Java produce un error; no se instala ni se elige una versión
automáticamente. Un wrapper .cmd declarado en shortcuts conserva su prioridad y
su propio comando (por ejemplo javaw); no se reescribe.
MSI sigue requiriendo extensión .msi; otras extensiones no soportadas se bloquean.
El extractor informa si extrajo un contenedor o copió un archivo suelto. extract_dir
sólo selecciona una carpeta en el primer caso; una carpeta ausente en un contenedor
sigue siendo error. extract_to mantiene su destino para ambos casos. Las listas
de extract_dir/extract_to conservan su correspondencia posicional con las URL.
El extractor acepta ZIP/nupkg, 7z, RAR, TAR y sus compresiones gzip/xz/bzip2. Los archivos
sueltos se copian usando el nombre del fragmento Scoop `#/nombre`; el extractor
no ejecuta los .exe sueltos. MSI se lee mediante las APIs de base de datos de
Windows Installer en modo read-only: nunca se abre un paquete ni se invoca msiexec
o una acción MSI. Se reconstruye la imagen de archivos con Directory/Component/File
y Media, nombres largos y directorios de origen (target:source), sin prefijo SourceDir,
para aplicar después extract_dir/extract_to como en Scoop. Los CAB incrustados se
leen de _Streams y se descomprimen con el 7-Zip privado, con límites y validación de
rutas, duplicados, inventario y tamaños. No requiere nuevas herramientas de bootstrap.
Sólo se admiten archivos contenidos en CAB internos independientes; medios externos,
archivos sueltos y CAB divididos se rechazan sin publicar. No se ejecutan condiciones,
acciones personalizadas, servicios, registro ni selección de features del MSI: se
extraen todos sus archivos. La presencia de bin valida instalación, no funcionamiento
sin dependencias del host. No se declara compatibilidad total con código PowerShell.

Con innosetup: true, las descargas cuyo nombre efectivo termina en .exe se extraen
con innounp 2.71.1 privado, fijado por URL inmutable y SHA-256 en bootstrap.lock.json.
Nunca se ejecuta el instalador. Se valida su listado UTF-8 antes de extraer: rutas
portables, duplicados y solapamientos sin distinguir mayúsculas, hasta 150000 archivos
y el límite MAX_EXPANDED. Sólo se extrae {app}, eliminando ese prefijo. Como en Scoop
(innounp -c), un extract_dir que sea exactamente una constante de script `{code_<Func>}`
(DefaultDirName={code:Func}) selecciona esa raíz en lugar de {app} y no se aplica como
subcarpeta; las constantes del sistema ({sys}, {tmp}…) siguen sin admitirse. Se comprueban
inventario, tamaños y ausencia de enlaces antes de copiar al payload. Después se
aplican extract_dir/extract_to, hooks y validación/publicación habituales.
Los archivos auxiliares de otras extensiones siguen el extractor ordinario.
Se rechazan formatos desconocidos por innounp y errores sin publicar; no se solicitan
contraseñas ni medios externos. No se reproducen registro, servicios, condiciones,
tareas ni código del instalador, y los destinos fuera de {app} se omiten. Esta
extracción no garantiza que una aplicación funcione sin esos pasos o dependencias.
Las instalaciones existentes incorporan la herramienta mediante mito.cmd bootstrap.

## Interfaz y Windows Terminal

`mito.language` es una propiedad global finita: `system` (predeterminado) o uno
de los idiomas oficiales de la Unión Europea. Sin propiedad o con `system`,
GetUserDefaultUILanguage detecta el idioma de interfaz del usuario de Windows,
incluidas variantes regionales. Cada idioma oficial usa su bundle; cualquier
idioma desconocido o fallo de detección utiliza inglés. La selección manual tiene
prioridad sobre Windows.
El gestor carga su bundle al abrirse; guardar otro idioma requiere
volver a abrirlo y muestra un aviso. No altera entornos ni profiles. Los JSON UTF-8
viven en core/app/mito/locales y se incluyen explícitamente en la distribución.
Las claves son plantillas españolas y los argumentos se interpolan después de
traducir: IDs, rutas y valores del usuario nunca son claves de traducción.
Un valor de configuración desconocido vuelve a inglés; una traducción ausente o con
parámetros incompatibles busca el bundle inglés y, si también falta, conserva el
texto fuente. El editor rechaza valores no admitidos.
El contexto del gestor cubre sus workers, sin un idioma global compartido entre
instancias. La CLI y bootstrap mantienen su salida en español; los diálogos nativos
de autenticación leen el idioma de la instancia al abrirse.
Descripciones, notes, info de pocketools, scripts y salidas de terceros se muestran
literalmente. La clasificación interna `Compatible` no cambia con el idioma.

Configuración en ACCIONES edita config.properties; Configuración dentro de Gestionar
profile edita sólo env del JSON seleccionado. configuration.py declara propiedades
reconocidas, valores finitos y validaciones; configuration_ui.py comparte el editor.
Las claves administradas son fijas y los booleanos usan Select; las variables libres
ocultan env. en la UI global y recuperan el prefijo al guardar. bucket.<nombre> y
proxy_authentication_form_field.<nombre> permiten propiedades administradas dinámicas.
Los comentarios y propiedades desconocidas existentes se conservan. Guardar valida
y escribe atómicamente bajo lock; detecta cambios externos desde la apertura para
evitar sobrescribirlos. Cerrar descarta los cambios. No se sincronizan entornos vivos.

Inicio enseña el inventario completo con checkboxes, uno por instalación. La
pantalla de catálogo busca e instala sin activar. Cambiar de profile actualiza
las casillas. No hay exclusión entre Java 11, 21, 25 u otras familias.

Windows Terminal 1.24.11911.0 y 7-Zip 26.02 pertenecen al bootstrap con hashes.
El terminal usa `.portable` y guarda ajustes bajo su carpeta privada. Los profiles
se abren desde las pestañas, sin accesos de terminal/profile. Los .lnk de apps llaman
al Python privado, guardan rutas absolutas y se regeneran al trasladar la carpeta.

Al instalar las herramientas del bootstrap y al preparar el Terminal privado, MITO
sincroniza su ICO con los recursos externos `Images/terminal_contrast-black.ico` y
`terminal_contrast-white.ico`. También deriva `YitoTerminal.exe` desde el binario
verificado y sustituye sus recursos `RT_ICON`/`RT_GROUP_ICON`; éste es el ejecutable
que abre la ventana. El `WindowsTerminal.exe` original conserva bytes, hash y firma;
la copia personalizada queda sin firma al cambiar sus recursos y se reconstruye si
cambia el original o `mito.ico`. No hay procesos auxiliares. El acceso del gestor
apunta directamente al Terminal privado; `mito.cmd` permanece como entrada de
consola, ya que un script CMD no puede contener un recurso de icono.

Al montar el gestor o iniciar un hijo de terminal, terminal_identity.py asigna
AppUserModel.ID por ruta de instancia y las propiedades RelaunchIconResource,
RelaunchCommand y RelaunchDisplayNameResource a su ventana mediante IPropertyStore.
El icono es siempre mito.ico; relanzar desde la barra abre el gestor mediante el
pythonw privado. La selección de ventanas comprueba clase de Terminal y ruta completa
del proceso para no afectar al Terminal del host ni otras instalaciones. No hay
watcher, limpieza global de caché ni reinicio de Explorer. La aplicación se registra
en logs como terminal.identity con número de ventanas; un fallo no impide el inicio.

Actualización de identidad y pestañas: el comando usa `--maximized` y un nombre
de ventana derivado de la raíz, para reutilizar la ventana de esta instancia.
`prepare` genera GUIDs estables para MITO, PowerShell(profile) y CMD(profile),
paletas verde/azul/ámbar y un menú explícito que oculta las entradas del host.
La ventana se abre maximizada, con pestañas visibles; opacidad 94 y acrílico.
Los ajustes previos se conservan una vez en core/state/terminal-settings-before-branding.json.
Los perfiles de Terminal llaman al Python privado y `shell --type powershell|cmd`.
Se reconstruye el entorno al abrir cada pestaña, sin actualizar procesos existentes.
El refresco de menús aprovecha la recarga nativa del JSON de Windows Terminal;
MITO no añade watchers, servicios ni un protocolo propio entre procesos.

`terminal.defaultShell=cmd|powershell|mito` elige la entrada predeterminada para
«+» y la primera del menú (`Ctrl+Shift+1`); el valor ausente o inválido usa cmd.
El profile es el seleccionado en el gestor; se actualiza al abrirlo, cambiar su
selector o guardar Configuración global. Se conserva en core/state/terminal-profile.json
para que las regeneraciones del motor no lo sustituyan. Si desaparece, se usa el
primero disponible; sin profiles se usa MITO. El ajuste es único por instancia:
entre varios gestores prevalece la última selección. Cambiar el foco entre pestañas
no cambia ese estado. El arranque explícito del gestor sigue abriendo MITO.

El logo, el JPG original y el ICO multirresolución viven en core/assets/branding.
Pillow compone cada resolución del ICO de la aplicación con una etiqueta inferior
derecha, usando el compositor de EAP adaptado a 1–4 letras/números (defecto MITO).
Los recursos EXE/DLL se leen como datos, sin ejecutar el archivo. Si no hay icono
extraíble se usa el ICO de MITO. Los derivados quedan en core/state/icons. La base mito.ico se genera desde
mito_icon.png con transparencia real. El diálogo de creación solicita la etiqueta
(máximo cuatro, MITO por defecto); no existe un campo permanente en el menú.

## Accesos explícitos de aplicación

### Ejecutables externos del host

Inicio divide su fila inferior entre búsqueda del catálogo y Agregar aplicación del
host. El selector nativo admite .exe/.bat/.cmd/.ps1. host_apps.py registra referencias
absolutas por huella de ruta en core/state/host-applications.json, sin copiar binarios
ni modificar los profiles. Se muestran en Inicio, compartidas por la instancia.
Antes del selector, host_apps.discover lista candidatos ligeros: los .lnk del menú
Inicio y del escritorio del host (usuario y todos los usuarios, por
SHGetFolderPath y no por APPDATA, que apunta a home). Sus destinos se resuelven
en una sola llamada (relocation.link_targets) y se conservan los .exe/.bat/.cmd/.ps1
existentes fuera de MITO, sin desinstaladores ni apps ya agregadas, deduplicados
por ruta y nombrados como el acceso. El diálogo filtra por texto; Examinar abre
el selector nativo. No se lee el registro ni se escanean Program Files.

Abrir reconstruye engine.environment(profile): APPDATA, HOME, USERPROFILE, PATH,
variables y workspace son los de MITO, igual que para componentes instalados. No se
restaura un entorno del host. CMD y PowerShell usan procesos hijos; el paso de rutas
BAT/CMD evita reinterpretar %, ! o &. No se registra persistencia especial ni se
modifican asociaciones, PATH global o archivos de la aplicación externa.

Los accesos usan el compositor Pillow y host-run con ID y profile fijados, cargando
el entorno actual de ese profile al abrirlos y el interceptor de red existente.
Info muestra archivo/carpeta y permite abrirla. Eliminar requiere confirmación y
retira la referencia de MITO y sus junctions de datos/caché; conserva binario y datos del host. Archivos ausentes siguen
visibles para quitar la referencia, con Abrir/Acceso directo deshabilitados.
Estas rutas locales no se exportan con profiles ni se incluyen en releases.

host_data.py gestiona junctions optativas desde home/AppData/Roaming (Host data)
y home/AppData/Local (Host cache) hacia carpetas del host. Known Folders localiza
el AppData real aunque el proceso herede el entorno MITO. La búsqueda recursiva
usa el nombre del ejecutable sin extensión, sin distinguir mayúsculas, conserva
las coincidencias más externas y no recorre junctions ni propone el árbol que
contiene el ejecutable. Primero ofrece Roaming y después Local, con confirmación
individual por candidato. No hay reglas por producto.

Los botones Cache/Data · link/unlink permanecen en todas las apps externas. Sin
enlaces buscan candidatos de nuevo; si no hay candidatos o se rechazan, permiten
selección manual desde AppData Local/Roaming y revisión con origen/destino y botón Enlazar; con enlaces permiten
desenlazar la categoría. Las rutas dentro del AppData correspondiente conservan
su ruta relativa; las externas usan su nombre de carpeta bajo el AppData de MITO.
El registro separado core/state/host-data-links.json contiene ID, categoría,
ruta relativa y destino absoluto. Los enlaces son compartidos por todos los
profiles, como el home; el estado visible comprueba la junction y su destino.
También se reconocen sin escribir el registro las junctions manuales del AppData
portable cuyo nombre/ruta coincide con el ejecutable y cuyo destino es la misma
ruta relativa en el AppData real del host. No se recorren sus destinos. Los botones
permiten retirarlas con confirmación y Eliminar las incluye. Enlazar una junction
existente al destino solicitado la registra sin borrarla ni recrearla; repetir la
operación es idempotente. Enlaces a otros destinos siguen protegidos.

Una carpeta local existente exige una segunda confirmación de borrado. Se mueve
temporalmente a staging y se restaura si falla la creación o el registro; después
del éxito se elimina. Se rechazan rutas solapadas con otros enlaces gestionados,
enlaces ajenos y destinos internos/circulares. Eliminar una app retira sus junctions
mediante rmdir, nunca sus destinos del host. Desenlazar no copia datos a MITO.
Las junctions modificadas externamente se rechazan sin borrar la carpeta sustituta.
No se migran asociaciones ni se controla una instancia de la app ya abierta:
el usuario debe cerrar la aplicación antes de cambiar los enlaces. Local/Roaming
son convenciones; una app puede ignorar estas variables o guardar datos fuera.

host_exposure.py ofrece la dirección inversa («En host» en MIS COMPONENTES) para
componentes con ejecutable declarado: junctions desde el AppData real del host
(Known Folders) hacia home/AppData/{Roaming,Local} de MITO. Así una app arrancada
por el host sin pasar por `mito run` (inicio automático, asociaciones, otro programa)
encuentra los mismos datos. Sólo se comparten datos: no se aplican PATH, variables,
workspace ni dependencias del profile. Como home es único, no hay ambigüedad de
profile. Candidatos genéricos: carpetas reales de home/AppData cuyo nombre contiene
el nombre (≥3 caracteres, sin extensión, sin mayúsculas) de un ejecutable declarado
en shortcuts/bin; se conservan las coincidencias más externas y no se recorren
junctions. Confirmación por candidato. Una carpeta existente del host nunca se
borra: con segunda confirmación se renombra a `<nombre>.mito-backup-<fecha>` y se
restaura al desenlazar. Se rechazan enlaces ajenos, rutas ya gestionadas y rutas
circulares; un fallo al crear la junction restaura la carpeta apartada. El registro
core/state/host-exposed-links.json guarda bucket/app, categoría, ruta relativa y
copia apartada; el destino se deriva de la raíz actual. La comprobación compara el
destino almacenado de la junction (os.readlink) sin resolverla. Desenlazar y
eliminar el componente retiran la junction con rmdir y conservan los datos de MITO;
una junction modificada fuera de MITO se rechaza. relocation reapunta las junctions
que apuntan a la raíz anterior tras un traslado y deja de registrarlas tras una copia.

open_with.py registra por petición explícita (botón «Extensiones ✓/✗» en
componentes activos con ejecutable) un ProgID HKCU\Software\Classes\MITO.<16 hex>
por profile + bucket/app + entrada. Su comando es el mismo lanzador de los accesos
(`pythonw -m mito run --profile P --app bucket/app [--shortcut X] -- "%1"`), así
que se aplican entorno, workspace y copias por profile. Nombre e icono se publican
en DefaultIcon, Application (ApplicationName/ApplicationIcon) y FriendlyAppName
para que el menú no muestre Python; el icono es el compuesto con la etiqueta.
Las extensiones las indica el usuario (los manifiestos no declaran tipos) y se
añaden como valores en .<ext>\OpenWithProgids. Nunca se escribe UserChoice ni la
aplicación predeterminada. Se usa winreg, sin PowerShell, y SHChangeNotify avisa
al Explorador. core/state/open-with.json guarda ProgID, profile, bucket/app,
entrada y extensiones. El botón abre siempre el diálogo de gestión: tabla de
extensiones registradas por entrada, desplegable de presets (open_with.PRESETS:
grupos con nombre de aplicaciones conocidas como Word, Excel, 7-Zip o VLC),
desplegable de extensiones habituales (open_with.COMMON) y texto libre validado.
Presets y habituales son sólo sugerencias de la UI: añaden filas a la tabla, no
eligen componente ni aplican reglas por producto; Guardar devuelve
{entrada: [extensiones]} y open_with.apply registra, sustituye o, con lista vacía,
retira cada entrada cambiada. Registrar de nuevo sustituye las extensiones. Sólo se
borran ProgIDs con el patrón MITO.<hash>. Eliminar el componente o el profile
retira sus entradas; desactivar no (como los accesos del escritorio, el lanzador
informará del error). relocation reescribe comando e icono tras un traslado y deja
de registrarlas tras una copia.

protocols.py reclama por petición explícita (botón «Protocolos», sin marca,
junto a «Extensiones») esquemas URL como claude:// o vscode://. El reclamo es
temporal: dura mientras el diálogo está abierto (protocols.Session). El diálogo
lo comprueba cada 5 s y lo reescribe si otra app lo ha sobrescrito (las apps
Electron se registran al arrancar y al iniciar sesión), conservando la primera
copia. Al cerrar el diálogo se libera todo lo reclamado desde él; un reclamo que
quedó por cerrar MITO con el diálogo abierto se libera al volver a abrirlo. No
hay enganches al desactivar, eliminar ni trasladar. El texto siguiente describe
el resto del mecanismo. Un navegador entrega esos
enlaces (por ejemplo, el retorno de un inicio de sesión) a Windows, que ejecuta
HKCU\Software\Classes\<esquema>\shell\open\command o, en su defecto, el de HKLM;
la copia del host suele ser su dueña y el enlace no llega a la instancia de MITO.
Reclamar escribe la clave en HKCU (URL:<esquema>, URL Protocol, DefaultIcon) con el
mismo lanzador que «Abrir con» (`pythonw -m mito run … -- "%1"`), nunca el
ejecutable directo, para que entren entorno y datos del profile y la instancia
única abierta reciba la URL. El diálogo lista candidatos genéricos (claves con
URL Protocol en HKCU/HKLM cuyo comando ejecuta un archivo con el nombre de un
ejecutable declarado), los ya reclamados y los escritos a mano, con su comando
actual y estado: De este profile, Otro profile de MITO, Ejecutable de MITO sin
entorno, Otra app o No registrado. Se rechazan esquemas de sistema (http, https,
file, mailto, ms-*, mito…). core/state/protocols.json guarda esquema, profile,
bucket/app, entrada y una copia del árbol de la clave HKCU previa (null si no
existía) sólo mientras dura el reclamo. Un esquema pertenece a un solo profile.
Liberar (botón Liberar o cerrar el diálogo) restaura la copia sólo si la clave
sigue con el comando de MITO; si otra app la tomó después de la última
comprobación, sólo se olvida el registro.

Crear profiles, activar o instalar refresca los ajustes de Terminal sin generar enlaces.
application_link se llama únicamente por petición explícita (botón o CLI). Usa
Known Folder Desktop de Windows, registra la ruta creada y evita sobrescribir un
archivo ajeno con el mismo nombre. Fija profile y bucket/app en el comando del
Python privado, sin versión ni huella. El registro estable usa profile + bucket/app
y guarda app en lugar de installation. Nombre de los nuevos enlaces: profile - bucket-app.
El resolver existente exige un componente activo coincidente; si está
inactivo o un nombre corto coincide con varios buckets, no lo abre. No copia datos ni payloads al escritorio.

application_target es el resolver compartido entre Abrir y la visibilidad de los
botones. Usa shortcuts y bin del manifiesto efectivo y comprueba el archivo. Los
componentes sin esos puntos de entrada no muestran acciones, aunque contengan
otros ejecutables internos.
application_entries enumera destinos disponibles, sin exigir persistencia. Si hay
varios, Abrir y Acceso directo presentan un selector. La etiqueta elegida viaja como
--shortcut por CLI, pestañas y enlaces; se resuelve otra vez contra el manifiesto
actual, sin fijar versión ni ruta. Etiquetas ambiguas o ausentes producen error.
Los enlaces de destinos distintos tienen registros y nombres separados, conservan
argumentos e icono del destino. CHM usa hh.exe del directorio Windows con entorno y
workspace del profile; otras extensiones documentales no se abren por asociación.
La apertura predeterminada prioriza ejecutables frente a CHM.

Tras preparar las descargas Inno, un destino declarado en bin/shortcuts que falte
puede recuperarse desde variantes nombre,1.ext, nombre,2.ext, etc., contiguas desde 1:
deben existir al menos dos y tener el mismo SHA-256. Se copia el contenido idéntico
al nombre declarado, conservando los originales. Si difieren se rechaza la instalación;
no se interpretan condiciones del setup ni se elige una variante arbitraria.

## Fuentes consultadas

- EAP: README, guía de contribución, mapa de especificaciones, runtime y lanzadores.
- Scoop local: `Scoop-master/lib/install.ps1` y manifiestos Main, Extras, Versions.
- [Contrato de manifiestos Scoop](https://github.com/ScoopInstaller/Scoop/wiki/App-Manifests).
- [Textual DataTable](https://textual.textualize.io/widgets/data_table/) y
  [workers](https://textual.textualize.io/guide/workers/).
- [CLI VS Code: entornos separados](https://code.visualstudio.com/docs/configure/command-line).

## Gestión de profiles, entrada del gestor y releases

### Actualización de la propia distribución

`update_checks.daily` persiste fecha local, huella de configuración y resultado en
core/state/mito-update-check.json y component-updates-check.json. Bajo un lock corto
registra el intento antes de conectar; errores, 404 e interrupciones no se repiten
durante ese día. Los fallos se comunican una sola vez y los éxitos mantienen el botón
disponible desde caché. No mantiene el lock durante la red. Un token impide que una
respuesta antigua sobrescriba una consulta de otra configuración. Cambiar URL o
versión de MITO invalida su caché; cambiar inventario o fuentes de componentes
invalida la suya. La primera apertura del día siguiente vuelve a consultar, sin
servicios ni timers. La actualización manual de catálogos conserva su acción explícita.

Al abrir el gestor o pulsar Inicio · Instalados, un worker busca primero en update/
el ZIP local con mayor versión posterior, con nombre canónico de release Windows x64.
Comprueba tamaño y release.json al detectarlo; verifica íntegramente el ZIP y su
código al prepararlo. Un candidato local tiene prioridad y evita consultar GitHub.
Su `.zip.sha256` adyacente, si existe, es obligatorio y debe corresponder al mismo
nombre; si falta exige la confirmación habitual sin hash. La copia externa verifica
hash y tamaño mientras lee, conservando el ZIP original. Rechaza rutas redirigidas.
El modal muestra Offline y la ruta local. update/ está excluida de Git y las releases.
No hay watcher: pulsar Inicio vuelve a comprobar archivos añadidos o retirados.

Si no encuentra una release local posterior, consulta la URL de `mito.update_url`,
editable en Configuración. Por defecto es la API pública
`https://api.github.com/repos/danielgube/mito/releases/latest`. Debe devolver un
objeto JSON de release, no HTML: tag_name, assets con name/size/browser_download_url,
draft/prerelease opcionales y digest opcional. Es compatible con el contrato de
GitHub/Gitea y con servidores que publiquen ese formato, sin adaptadores por producto.
La configuración admite HTTP/HTTPS sin credenciales en la URL y mantiene el proxy
de la instancia, timeout y respuesta limitada. No implementa autenticación propia
de repositorios privados. La autoridad de confianza es el endpoint configurado:
sus adjuntos pueden usar otras rutas u orígenes HTTP/HTTPS, incluidos CDN.
Sólo una versión estable mayor.menor.parche posterior con su ZIP
`mito-<versión>-windows-x64.zip` muestra Actualizar MITO. Errores, 404 y límites de
GitHub quedan en el log sin bloquear Inicio. Un error retira el candidato anterior.
No hay polling ni instalación automática.

El modal exige guardar el trabajo y cerrar aplicaciones, pestañas y Terminal;
también las aplicaciones externas abiertas desde MITO. Se verifica el digest del
asset o, si falta, el `.zip.sha256` de la misma release. Sólo cuando no se declara
ninguno se solicita consentimiento explícito sin hash antes de descargar. Las URLs
de assets declaradas se validan como HTTP/HTTPS sin credenciales; el transporte y los hashes reutilizan
transfer.py. ZIP máximo 64 MiB, expansión 256 MiB, sin enlaces, traversal ni archivos
ajenos al formato de distribución. Se cotejan release.json y __version__ sin ejecutar
el archivo de versión. El bootstrap exige SHA-256 de Python, wheels y herramientas.

La preparación usa un directorio único en Temp del AppData Local real del host,
fuera de la instancia. Copia allí el Python mínimo y el código actual del actualizador.
Si cambia bootstrap.lock.json, prepara el bootstrap completo de la nueva release
en esa carpeta con hashes fijados y el proxy configurado. Un fallo deja la instancia
intacta y conserva la preparación/log para diagnóstico. No usa un Python global.

Offline compara semánticamente el lock del bootstrap con el instalado: si cambia,
se detiene antes de ejecutar bootstrap o conectarse a la red. Las releases mínimas
no contienen runtimes ni dependencias y no se inventa un modo offline capaz de
descargarlos. Con el mismo lock reutiliza las herramientas actuales. No se admiten
paquetes de bootstrap offline adicionales en esta primera implementación.

El CMD del sistema arranca con consola/grupo nuevos y breakaway del Job Object,
sin handles heredados, con cwd, runtime y home temporales externos. El gestor espera
confirmación de arranque antes de salir y detiene MCP por su flujo habitual. Si el
host impide el lanzamiento independiente, informa del error y mantiene el gestor.
El CMD espera Intro del usuario y enumera ejecutables bajo la raíz de MITO con su
ruta relativa. Sólo si el usuario escribe C los cierra a la fuerza, revalidando que
cada PID sigue ejecutando un binario de la instancia. Antes informa, sin modificarlos,
de los valores Run/RunOnce de HKCU/HKLM que lanzan programas de la instancia
(agentes que una app instalada en el home registró para arrancar con Windows).
Las apps del host, servicios y procesos inaccesibles requieren el cierre
manual indicado: no se promete detectar cualquier proceso que use datos del home.

Publicación bajo el lock común, con versión local revalidada y procesos comprobados
antes y después de copiar a staging del mismo volumen. Sólo sustituye core/app/mito,
los archivos de arranque, lock, ICO y release.json; si cambia el bootstrap, también
core/tools y su marcador. No toca configuración, profiles, home, workspaces, apps,
profile-apps, pocketools ni otros registros de core/state. Rechaza destinos redirigidos
por enlaces y checkouts .git. La copia anterior queda en core/staging/self-update-*/backup.
Fallos de sustitución intentan restaurar todos los destinos; una restauración incompleta
indica la ruta recuperable. Interrupciones abruptas no tienen recuperación automática.
Los temporales y backups se conservan, sin limpieza automática ni reinicio automático;
el CMD muestra el resultado e indica volver a abrir MITO.

`delete_profile` protege el último profile bajo el lock de mutación, conserva los
metadatos del inventario y archiva la configuración antes de retirarla. No elimina
home, payloads ni workspaces. Se actualiza el menú del Terminal.

`shortcut --profile N` crea un enlace explícito al gestor: Python privado ejecuta
`start --profile N`, que abre una pestaña MITO con `ui --profile N`. El profile
inicial se transmite por argumentos, sin modificar el estado de otras ventanas.
La interfaz comparte el diálogo de etiqueta con los accesos de aplicaciones.

`release --local` detecta la versión declarada en core/app/mito/__init__.py mediante AST,
sin ejecutar ese archivo ni consultar la red. Empaqueta sólo código Python, el ICO
y los archivos de arranque,
con configuración pública y profile default nuevos. No lee datos del home ni
incluye herramientas instaladas. Verifica el ZIP y escribe un SHA-256; no sobrescribe
una release existente. Bootstrap descarga las dependencias fijadas al primer arranque.
Si una instancia no tiene profiles (checkout del fuente), mito.cmd, ui y start crean
ese mismo profile default vacío mediante Engine.ensure_default_profile.


`publish.py` implementa `release [mayor|minor|hotfix]`, tomando la mayor versión
numérica local/remota como base M.m.p. Sin argumento o con hotfix genera M.m.(p+1);
minor genera M.(m+1).1 y mayor genera (M+1).0.1. El parche reinicia en 1 en ambos
saltos, por contrato de MITO. No se introduce una versión literal como argumento.
Requiere main limpio, origin del repositorio MITO y permisos
push. Usa la credencial de Git en memoria; no la guarda ni la imprime. Ejecuta las
pruebas antes del commit de versión. Publica mediante la API REST de GitHub: borrador,
assets verificados por SHA-256 y publicación final. Estado en pending-release.json
permite reanudar el mismo commit y ZIP después de errores de red; bloqueo local
impide dos publicadores simultáneos. Nunca fuerza pushes ni reemplaza assets distintos.
Al reanudar se conserva la versión pendiente independientemente del tipo solicitado;
no se vuelve a incrementar. --local rechaza tipos explícitos porque sólo empaqueta
la versión actual; --output sigue disponible tanto al publicar como en modo local.

Las notas incluyen los títulos y enlaces de los commits desde el último commit
`release: vX.Y.Z` de la línea principal, excluido, hasta el HEAD previo al incremento.
Incluyen commits integrados por merge; sin marcador previo se usa todo el historial.
No se infiere contenido de los diffs ni se requiere disponer de tags locales.
La misma sección se añade a CHANGELOG.md con versión y fecha local de preparación,
en el commit de versión, conservando las secciones manuales y «Sin publicar».
Las notas de GitHub conservan también las instrucciones de arranque y se guardan en
pending-release.json para reanudar sin recalcularlas. Pendientes antiguos sin notas
mantienen el texto anterior. No se reconstruyen releases históricas automáticamente.
`release --local` no modifica el changelog y el ZIP mínimo sigue sin documentación.


`search.py` comparte ranking entre UI y CLI: tokeniza palabras/números y normaliza
acentos/separadores. Ordena por cobertura, coincidencias en identificador, bucket,
nombre exacto y orden alfabético. La versión y notas aportan coincidencias secundarias.
Se muestran coincidencias parciales al final, sin inventar metadata LTS. Los filtros
por bucket de la UI persisten en core/state/catalog-filters.json y no afectan a la
resolución de dependencias ni a las instalaciones. El panel de detalles muestra notes
como texto literal y permite desplazarse; las filas instaladas, sus casillas y sus
botones ocupan una línea, tienen una línea de separación y alternan dos tonos para
facilitar su lectura.


components.py gestiona instalaciones por ID, sin excepciones por producto. Eliminar
mueve el payload a staging antes de retirar referencias de profiles; revierte si falla
la escritura. rmtree de Python en Windows no recorre destinos de junctions, preservando
persist. Si quedan archivos bloqueados se informa de la ruta de staging. Se regeneran
shims y menú del Terminal. La confirmación pertenece a la UI.

Actualizar compara versiones numéricas y sufijos prerelease genéricos contra el catálogo
local; sólo instala manifiestos compatibles. Instala el plan antes de modificar profiles,
prepara las copias nuevas de profiles activos o con copias anteriores y conserva sus
destinos persistentes. Rechaza cambios en persist o en el aislamiento sin migración
explícita. Conserva el ID bucket/app en cada profile afectado, añade sus dependencias
y mantiene la inactividad de los demás. No existen versiones paralelas de un mismo componente.
Convierte los accesos antiguos registrados con ID de instalación a bucket/app para
profiles vigentes, conservando ruta y etiqueta. Los accesos estables ya no requieren
migración entre versiones. Regenera shims. Comprueba acceso de eliminación de archivos en Windows
sin recorrer junctions. Retira a staging la base antigua y todas sus copias; revierte
referencias, accesos y movimientos si falla antes de la limpieza final. Elimina staging
sin recorrer destinos persistentes. Un fallo en la limpieza se informa como pendiente,
con la nueva versión instalada. Si falla la sustitución, se restaura la instalación
anterior. No hay rollback de efectos externos de pre_install ni recuperación automática de una interrupción abrupta del proceso.


## Aislamiento declarativo por profile

isolation.py decide con el manifiesto efectivo: bool(persist) and bool(shortcuts).
La instalación base sigue identificando el inventario y los locks, sin duplicar filas.
Al construir el entorno se valida la base y prepara una copia real (no hardlinks)
en core/profile-apps/<profile>/<bucket>/<app>. La copia se publica
tras completarse en staging; no se siguen junctions ni se copian los enlaces persist
compartidos. .mito-defaults aporta los datos iniciales. No se migra el estado compartido.
Persist se dirige a home/profiles/<profile>/persist/<bucket>/<app>; la API de persist
recibe el destino, sin conocer aplicaciones. El entorno y el lanzamiento usan esa copia.
Las copias sobreviven a desactivación y eliminación de profile; eliminar la instalación
retira todas las copias incluso inactivas, sin recorrer las junctions de datos.
Actualizar reemplaza todas las copias existentes, incluso inactivas, conservando
sus rutas y la persistencia independiente de cada profile.
La regla no añade adaptadores de aplicaciones ni ejecuta hooks por profile (los
comandos de preparación son aparte y siempre explícitos; ver Intercambio de profiles).


persistence.locations resuelve cada entrada y alias de persist mediante persist_root,
sin preparar payload ni crear rutas. ComponentInfoDialog muestra descripción, notas,
binarios base, copia del profile cuando corresponde y todas las entradas persistentes.
Cada ruta existente tiene un botón Abrir; las pendientes quedan deshabilitadas.
Archivos abren su carpeta contenedora con Explorer. Funciona en componentes inactivos
y respeta el profile seleccionado.

## Variables globales

Engine.global_env lee env.NOMBRE=valor de config.properties en cada entorno nuevo.
Comparte validate_env con los profiles, sin caché. Prioridad:
env_set de componentes, globales, profile. Se normalizan nombres a mayúsculas y
se registran en MITO_ACTIVE_VARS para retirarlos al reconstruir otro entorno.
Las claves duplicadas en un mismo origen se rechazan sin distinguir mayúsculas.

Los valores globales y de profile se guardan tal cual y se expanden al construir
cada entorno (`engine.expand_references`) sólo para `%MITO_ROOT%`, `%MITO_WORKSPACE%`,
`%MITO_PROFILE%`, `%HOME%`, `%USERPROFILE%`, `%APPDATA%`, `%LOCALAPPDATA%`, `%TEMP%`
y `%TMP%`, sin distinguir mayúsculas, con los valores de context_variables del
profile. Cualquier otro `%TEXTO%` queda literal: no se leen variables del host ni de
otras entradas, así que el resultado no depende del orden ni de dónde se abra. Junto
con las rutas estables de componentes permite valores portables entre instancias
(`%MITO_ROOT%\core\apps\main\kafka`).

## JVM dentro del home portátil

Java en Windows obtiene `user.home` de la carpeta de perfil del sistema e ignora
USERPROFILE, por lo que cualquier JVM (Maven, Gradle, IDEs) escribiría en el home del
host. Como ampliación del home portátil, no como regla de producto, cada entorno
recibe `JAVA_TOOL_OPTIONS` con `-Duser.home=<home>` y
`-Djavax.net.ssl.trustStoreType=Windows-ROOT` delante del valor que resulte de
host, componentes, globales y profile (`engine.java_tool_options`). Al ir delante,
una propiedad repetida en ese valor o en la línea de comandos prevalece:
`-Djavax.net.ssl.trustStoreType=PKCS12` en un profile vuelve al cacerts del JDK.
Windows-ROOT hace que Java confíe en las mismas CA que Windows, incluida la de un
proxy con inspección TLS; sólo ve las raíces ya presentes en el almacén (Windows
descarga algunas públicas bajo demanda). Con espacios en la ruta, user.home va entre
comillas, que requieren JDK 9+. Cada JVM imprime «Picked up JAVA_TOOL_OPTIONS» en
stderr. Node no recibe un equivalente por defecto: las versiones que no conocen
`--use-system-ca` abortan con opciones desconocidas en NODE_OPTIONS.

## Proxy y portal de autenticación

network.py lee http_proxy/https_proxy/no_proxy; destinos vacíos suprimen herencia.
El motor aplica esas variables a hijos y transfer.download recibe la raíz explícita
para elegir su opener, también en catálogos y bootstrap Python. No cambia os.environ.
Network.check espera el estado configurado sin seguir redirects y con timeout.
UI lanza workers puntuales al inicio y al pulsar el estado, sin servicio ni polling.
ProxyDialog solicita credenciales, limpia la contraseña y ejecuta POST fuera del hilo UI.
Al pulsar el estado sin Internet, network.diagnose prueba la ruta configurada, la de
Windows y, si había proxy configurado, la directa. La de Windows se obtiene con
GetSystemWebProxy mediante PowerShell, porque urllib no evalúa PAC. Clasifica como el
bootstrap (también la variante HTTP de la URL de comprobación) y sólo propone claves
para una ruta que da Internet o un portal. NetworkSetupDialog las muestra, y
network.apply las guarda mediante Configuration (mismo lock, validación y comentarios).
Después se abre ProxyDialog si hay portal. Nada se guarda sin confirmación.
CLI run sin --bin intercepta los accesos existentes pythonw mediante un diálogo nativo
WinForms; sólo datos por pipes en memoria, ningún secreto en comandos ni archivos.
Cancelar permite lanzar. Sesión CookieJar efímera; formularios sólo mismo origen,
POST HTTPS por defecto y redirecciones de POST nunca reenviadas. Comprobación final
independiente del CookieJar. No implementa autenticación HTTP 407 ni cookies en hijos.

bootstrap.ps1 (Initialize-YitoProxy) resuelve el proxy antes de descargar CPython.
config.properties manda: https_proxy vacío fuerza conexión directa y cualquier clave
de proxy desactiva la detección. Sin ellas usa HTTPS_PROXY del entorno o
GetSystemWebProxy (manual, PAC, WPAD) para la URL de Python, porque urllib no evalúa
PAC. Sondea network.check_url sin redirects (y su variante HTTP si falla) y clasifica
ok, 407 con esquemas, portal por Location, bloqueado o inalcanzable. NTLM/Negotiate
se reintenta con credenciales de Windows sólo para PowerShell. Las claves propuestas
(proxy, no_proxy desde ProxyOverride, portal y campos detectados) se guardan sólo
con confirmación y conservando el resto del archivo; si no, pasan a Python como
HTTP(S)_PROXY/NO_PROXY del proceso. El login de portal en consola replica
Network.authenticate en PowerShell. -Approved nunca pregunta ni guarda.

Los ZIP se validan y extraen con Python. Si la lectura encuentra un método de
compresión no implementado, archives.extract_7zip reutiliza el extractor privado,
con listado previo, límites y rechazo de enlaces. No se relajan hashes ni rutas.

## Nombres de comandos

command_name valida aliases bin como nombres de archivo Windows individuales,
separados de identifier (IDs internos). Admite espacios y signos como +. Los shims
usan comillas, escapan porcentajes literales y desactivan expansión retardada para
conservar !. Rutas, ADS, caracteres prohibidos y nombres reservados siguen rechazados.

## Confirmación de descargas sin hash

Engine.install recibe confirm_unverified. Tras resolver y validar todas las
instalaciones, reúne descargas sin hash de payloads ausentes, incluidas dependencias,
y pide una única confirmación antes de descargar. Sin callback o con rechazo cancela
sin cambiar profiles ni publicar payloads. UI espera un ModalScreen desde el worker;
CLI pide confirmación por stdin. components.update transmite el mismo callback.

## Acceso al gestor sin profile fijo

shortcuts.mito_link(engine, None) crea «MITO.lnk» con el mismo comando del Terminal
privado pero sin `--profile`: la UI abre el último profile seleccionado
(terminal.remembered_profile). Se registra en core/state/mito-shortcuts/_manager.json
con `profile: null`; relocation.relink_manager lo reescribe igual que los de profile.
Se crea desde Configuración global, con `mito shortcut` sin `--profile` y, una única
vez, en la primera ejecución (ui/start) de una instancia sin core/state/instance.json
(el registro de ubicación aún no existe) y con Windows Terminal presente
(shortcuts.first_run_link). El marcador core/state/first-run-shortcut.json se
escribe también si falla, para no reintentar ni recrear un acceso que el usuario
borró. Un fallo sólo se registra.

## Traslado y copia de la instancia

relocation.check se ejecuta en cada arranque de la CLI (salvo bootstrap) tras
initialize. Compara core/state/instance.json con la raíz actual; sin registro sólo
lo crea. Si difiere, bajo mutation: aparta a core/staging/relocated-persist-* las
carpetas reales donde .mito-persist.json espera un junction (copias materializadas;
nunca se borran) y revisa los .lnk registrados en core/state/application-shortcuts
y mito-shortcuts leyendo su TargetPath. Si la ruta anterior sigue siendo una
instancia (copia), retira de esta instancia los registros que apuntan a ella; si no
(traslado), los reescribe con la nueva raíz y el icono regenerado. Avisa de Host
data/cache materializados. Los mensajes van al log y a core/state/relocation-notice.json,
que la UI muestra una vez al abrirse. Un fallo no impide arrancar: el registro no
se actualiza y se reintenta. Entorno, shims, settings del Terminal y junctions de
persistencia ya se regeneraban al lanzar.

## Versiones concretas y retención

versions.py resuelve otra versión de bucket/app sin adaptadores por aplicación.
Primero el histórico Git del bucket (sólo GitHub): API commits?path=bucket/<app>.json
(hasta 5 páginas), versiones deducidas de los mensajes y, para la elegida, el commit
más reciente que la menciona y cuyo manifiesto (raw por SHA) declara esa versión;
así se recogen correcciones «app@x: Fix hash». Después autoupdate, como
`scoop install app@versión`: sustituye $version, $majorVersion… (sin distinguir
mayúsculas) en los campos de autoupdate y sus arquitecturas, retira el hash de cada
URL cambiada y lo recalcula con autoupdate.hash en modo extract (url + regex/find,
$basename, $sha256…). jsonpath/xpath u otros modos y variables de checkver ($match…)
no se emulan: sin hash, la descarga pasa por la confirmación habitual; con $match en
URLs se rechaza.

components.install_version llama a Engine.install con manifests={key: manifiesto} y
pins={key: origen}. El registro de .mito.json guarda pinned {version, source,
commit}. Mientras exista, available_update no propone versiones y el plan de
instalación conserva el manifiesto instalado aunque el componente aparezca como
dependencia. Cambiar sólo la retención también republica el payload.
release_version la quita sin tocar binarios. hold_version retiene la versión ya
instalada sin reinstalar: escribe pinned {version, source: "installed"} en el
registro, con el mismo efecto que una versión elegida (Actualizar no la propone y el
export la incluye en pinned). En Inicio, la versión de cada fila es un botón que abre
el diálogo Retener versión / Liberar para actualizar; sólo la casilla de la fila
activa o desactiva el componente. Sigue habiendo una versión por
componente, en la misma ruta; profiles y accesos no fijan versión.

## Intercambio de profiles

profile_transfer exporta {apps: [bucket/app,...]} desde las selecciones activas y,
si los hay, pinned {bucket/app: versión} de los componentes retenidos, `env` del
profile y los archivos de configuración elegidos en la tabla `files`. Deduplica
nombres y no copia el JSON del profile, records instalados, aplicaciones del
host, «En host», «Abrir con», protocolos, accesos ni el workspace completo.

`inactive` (opcional) lista bucket/app instalados pero desactivados que el usuario
marca al exportar (`include`): los activos siempre viajan y no se pueden quitar, para
no romper entradas `persist` de `files`. Al importar se instalan en el mismo plan que
`apps` y quedan fuera de la selección del profile; sus dependencias, al formar parte
del mismo plan, sí quedan activas. `pinned` admite claves de `apps` o `inactive`.
La revisión recibe `inactive` como quinto argumento y marca esas filas «sin activar».

`env` se exporta con shareable_env: los nombres sensibles según
profile_files.sensitive (la misma heurística de Sanitizar) viajan como XXX salvo
que el valor sea una referencia o vacío, y cada aparición de la raíz de la
instancia, sin distinguir mayúsculas, se escribe como `%MITO_ROOT%`. Las variables
globales `env.*` no viajan: son de la instancia. Al leer, `env` se valida con
validate_env (reservadas, duplicados y tipos).

Antes de planificar, profile_transfer.ensure_catalogs comprueba los snapshots: si
falta alguno de los buckets que nombran `apps`/`inactive`, importa (import_bucket,
bajo el lock) todos los buckets configurados sin snapshot, porque las dependencias
pueden estar en otros. Nunca refresca un snapshot existente. Sin fuente configurada
no hace nada y el plan falla como antes.

La importación usa los catálogos del destinatario y Engine.install con una lista de
peticiones: un plan completo de dependencias, revisión antes de descargar y la
confirmación habitual de hashes ausentes. Con variables, la revisión recibe
env_review: cada variable con estado `secret` (llega como XXX) o `local` (ruta
absoluta fuera de MITO); no se reescribe nada. Sólo tras éxito escribe un profile
nuevo con workspace propio, apps resueltas, el `env` recibido (XXX visibles para que
se rellenen) y la tabla `files` recibida (si no está vacía); no sobrescribe
profiles existentes. No importa fuentes, versiones
históricas ni manifiestos externos. La revisión distingue componentes ya instalados
de sustituciones que afectan a los demás profiles. Si la instalación termina y falla
después la creación del nuevo profile, los componentes quedan instalados; un fallo
durante la publicación del plan revierte sus binarios.

### Tabla de archivos del profile

El JSON del profile admite `files`, una lista elegida por el usuario
(profile_files.py). Cada entrada es un archivo o una carpeta, con `sanitize: true`
opcional:

- `{"root": "home", "path": ".m2/settings.xml", "sanitize": true}`
- `{"root": "workspace", "path": ".vscode"}`
- `{"root": "persist", "app": "bucket/app", "path": "data/user-data/User"}`

`home` es la raíz única `home/`; `workspace` es el workspace del profile;
`persist` es `persist_root` del componente para ese profile (aislado o compartido
según la regla genérica persist + shortcuts). `app` es el componente al que pertenece
la entrada: obligatorio con `persist`, donde además define la raíz (owner); opcional
en `home` y `workspace`, donde sólo la asocia (component) y no participa en la
identidad de la ruta ni en los miembros del ZIP. Info del componente muestra, para el
profile seleccionado, «Gestionado por el profile» con las entradas cuyo component es
ese bucket/app, con Abrir y Editar en Configuración. Detectar… propone la asociación:
cada sugerencia lleva el comando de su herramienta y profile_files.provider devuelve
el único componente activo que lo aporta (alias de `bin` o ejecutable
.exe/.cmd/.bat/.com/.ps1 en sus rutas de component_environment), o ninguno. Un MITO
anterior rechaza exports con asociaciones; sin ellas siguen siendo compatibles. `path` es relativo, con separador `/`, validado con portable_path (sin
`.`/`..`, unidades, rutas absolutas, `:` ni nombres reservados). En home se
rechazan las áreas internas `profiles/`, `persist/` y `tmp/`, que contienen nombres
de profile o datos de otros. Se rechazan duplicados sin distinguir mayúsculas y
entradas contenidas en otra. Una entrada puede apuntar a una ruta inexistente.

El botón Archivos de Gestionar profile abre la tabla con raíz, ruta y tamaño actual.
Añadir acepta una ruta escrita o elegida con los selectores nativos de archivo o
carpeta y la traduce: primero al persist_root de un componente activo del profile,
después al workspace y después a home. Quitar una entrada nunca borra el archivo.
Guardar valida la lista completa bajo el lock y conserva el resto del profile.

Detectar… es una ayuda del diálogo, como los presets de «Abrir con»:
`profile_files.SUGGESTIONS` lista rutas habituales de herramientas de desarrollo
(Maven `.m2/settings.xml`, npm `.npmrc`, Yarn, Git, Gradle, pip, PyPI, Conda, NuGet,
Docker, Kubernetes, Cargo, Go, Composer, RubyGems, Bundler, AWS, SSH config) y las
ofrece con casilla si existen como archivo regular, sin enlaces, en home o en el
workspace del profile. No toca el motor, la exportación ni la activación de ningún
componente; ampliar la lista es añadir tuplas (herramienta, ruta). Nunca sugiere
claves privadas ni carpetas completas.

Credenciales: `sanitize` detecta por contenido, sin reglas por producto, valores de
claves cuyo nombre contiene user/username/login/password/passwd/pwd/passphrase/
token/auth/secret/credential/apikey (o key con api/access/private/secret/client),
en elementos XML, pares `key="…" value="…"`, JSON, líneas `clave=valor` y YAML
`clave: valor`, además de `usuario:clave@` en URLs. Omite vacíos, booleanos, XXX y
referencias (`${…}`, `$VAR`, `%VAR%`). Sólo texto UTF-8 (con o sin BOM); binarios
intactos. La tabla y Detectar muestran el número de credenciales y la casilla
Sanitizar (marcada al detectar credenciales).

### Formato y exportación

Por defecto el export nunca sobrescribe el destino. Con `overwrite` (botón
Sobrescribir tras un primer aviso en el diálogo, o `--overwrite`) escribe
`<destino>.mito-tmp` completo y lo sustituye con os.replace; un fallo borra el
temporal y conserva el archivo anterior. Se rechaza sobrescribir dentro de
`profiles/` o `core/`.

Sin archivos en la tabla, el export sigue siendo el JSON anterior, legible por
versiones previas de MITO. Con archivos, es un ZIP que nunca sobrescribe el destino:

- `mito-profile.json`: `{"format": 1, "apps": [...], "inactive": [...], "pinned": {...}, "env": {...}, "trust": [...], "files": [...]}`.
- `files/home/<path>`, `files/workspace/<path>` y
  `files/persist/<bucket>/<app>/<path>` con el contenido de cada entrada.

Las carpetas se recorren recursivamente y sólo se empaquetan archivos regulares; no
se conservan carpetas vacías, atributos, ACL ni fechas. No se siguen junctions ni
symlinks: una entrada que sea o atraviese un punto de reanálisis se rechaza, y los
que aparezcan dentro de una carpeta se omiten y se indican en el log. Así no entran
el AppData real del host («En host») ni payloads enlazados. Los hardlinks de
persist se leen como archivos normales. Las entradas inexistentes se omiten del
ZIP y de su `files`, y se indican en el log. Una entrada `persist` exige que su
componente siga activo.

Sólo se transportan archivos de configuración: el contenido total está limitado a
2 MiB y a 1000 archivos. Superarlo cancela la exportación indicando el tamaño; el
límite es la única barrera contra librerías, cachés o binarios, sin listas por
extensión. Los archivos viajan tal cual salvo las entradas con `sanitize`, cuyos
valores detectados se sustituyen por XXX sólo en la copia del ZIP; el archivo real
no cambia. La detección es heurística: lo no reconocido viaja tal cual y la
responsabilidad es de quien exporta, como indica el diálogo. `sanitize` viaja en
`files` y se conserva en el profile importado.

### Importación de archivos

Se aceptan el JSON antiguo y el ZIP, detectado por contenido. Antes de instalar se
valida el ZIP completo: `mito-profile.json` de hasta 1 MiB, campos conocidos,
`format` 1 y `files` con las reglas de la tabla; cada miembro debe estar dentro de
una entrada declarada, sin nombres no normalizados, duplicados sin distinguir
mayúsculas, carpetas, cifrado ni miembros fuera de `mito-profile.json` y `files/`.
Se aplican los mismos límites (2 MiB, 1000 archivos), también al descomprimir.
Una entrada `persist` cuyo `app` no esté en `apps` se rechaza.

La revisión del plan, antes de descargar, añade los archivos con su destino real en
esta instancia y su estado. Son destinos propios del profile nuevo su persist
aislado y su workspace si la importación lo crea: se escriben siempre, porque sólo
pueden contener los valores por defecto. Los demás (home, persist compartido y un
workspace preexistente) afectan a otros profiles:

- nuevo: se crea;
- idéntico: se omite;
- distinto: se omite por defecto; el usuario puede marcar sobrescribir archivo a
  archivo, nunca en bloque. La CLI pregunta por cada uno.

Tras instalar, y antes de publicar el profile, se escriben los archivos bajo el
lock. Para cada componente con entradas `persist` se ejecuta antes prepare_payload
del profile nuevo, como al activarlo, para que existan sus valores por defecto. Cada
destino compartido se recalcula: si un archivo revisado como nuevo existe ya, se
omite y se indica. Sobrescribir escribe sobre el mismo archivo para conservar los
hardlinks de persist; crear usa un temporal en la misma carpeta y renombrado. Si
una escritura falla, se eliminan los archivos creados, se restauran los
sobrescritos y no se crea el profile; los componentes, la copia por profile y su
persist preparado quedan, como en un fallo de creación.

### Sitios de confianza y certificados

El JSON del profile admite `trust`: lista de URL HTTPS (trust.normalize: sólo
esquema https, sin credenciales, normalizada a `https://host[:puerto]`, sin
duplicados, máximo 64). Viaja en el export (JSON o ZIP) y en la importación se
entrega a la revisión, que se muestra antes de descargar; el profile importado la
conserva. Engine.profile la valida si existe.

trust.check conecta por la misma ruta que las descargas (proxy de config.properties
con no_proxy, túnel CONNECT) y valida con ssl.create_default_context, que en Windows
carga los almacenes ROOT y CA del sistema. Estados: `trusted`; `untrusted` si OpenSSL
rechaza por CA desconocida (códigos 2, 18, 19, 20) y la cadena leída en una segunda
conexión sin verificar termina en una raíz autofirmada; `incomplete` si termina en un
certificado no autofirmado (el servidor no envía la raíz: no se ofrece nada); `error`
para el resto (nombre que no coincide, red, proxy). Sujeto, emisor, caducidad y
autofirma se leen con X509Certificate2 en PowerShell; las huellas, con hashlib.
No se comprueba revocación: schannel puede fallar con CRYPT_E_NO_REVOCATION_CHECK
aunque la cadena sea de confianza.

Instalar ejecuta `certutil -user -addstore Root` con la raíz en un .cer temporal de
core/staging; Windows muestra su aviso de seguridad y un rechazo no registra nada.
Las raíces instaladas se guardan en core/state/trust.json por SHA-1 (sujeto,
SHA-256, URL, fecha) y sólo esas se pueden quitar (`-delstore`). Es la única
escritura de MITO en el almacén de certificados, siempre explícita desde
Gestionar profile → Certificados, el botón de la revisión de importación o
`mito trust install`. No hay instalación automática ni AIA ni archivos .cer.

### Comandos de preparación (setup)

`setup` es una lista opcional del profile, `[{name, command}]` (profile_setup.py):
hasta 50 comandos de PowerShell; `command` no vacío (≤ 8000 caracteres) y `name`
opcional, que por defecto es su primera línea. Engine.profile y validate_shared lo
validan; viaja en exports JSON y ZIP (clave admitida en el manifiesto).

`run` ejecuta cada paso con `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy
Bypass -EncodedCommand`, con el entorno y la carpeta de `execution_context` (los de una
pestaña del profile). El script fija la salida en UTF-8 y termina con el
`$LASTEXITCODE` del último programa; no usa ErrorActionPreference=Stop, que en
PowerShell 5.1 convierte en error cualquier línea de stderr de un programa. stdout y
stderr van al log; un paso fallido se informa y se continúa con el siguiente.

Es código de confianza de quien creó el profile, no un sandbox, y nunca se ejecuta
sin una acción explícita. import_profile guarda siempre `setup` en el profile nuevo,
pero sólo llama a `run` si `confirm_setup(nombre, pasos)` devuelve True, después de
instalar, activar y guardar; sin callback no ejecuta nada. La interfaz muestra
SetupConfirmDialog con cada comando literal y el foco en «Ahora no»; la CLI pregunta
igual. Los profiles incluidos en `import/` y el repositorio de profiles pasan por la
misma confirmación. Se repiten desde Gestionar profile → Configuración → Preparación
(«Guardar y ejecutar ahora» devuelve `run-setup` y el gestor lo lanza como operación
con log) y con `mito profile setup <profile> [--yes]`. El diálogo de exportar los
lista. Es la única ejecución por profile: el aislamiento y la activación siguen sin
hooks, y no hay adaptadores por producto.

### Profiles incluidos en la instancia

bundled_imports.py busca `*.mito.zip` y `*.mito.json` en `import/` (no en `profiles/`,
donde cada `*.json` sería un profile). Al montar el gestor, los no ofrecidos (registro
core/state/bundled-imports.json por nombre de archivo y SHA-256) cuyo nombre
(`<nombre>.mito.*`, validado con identifier) no existe como profile se presentan en
BundledImportsDialog. Aceptar o rechazar los marca como ofrecidos; aceptar encola
`import-profile` de uno en uno (operation_done lanza el siguiente), con la revisión,
ensure_catalogs y confirmaciones de siempre. Otro archivo con el mismo nombre pero
distinto contenido se vuelve a ofrecer. `import/` está en .gitignore.

### Repositorio de profiles

`profiles.repository=<Git HTTP/HTTPS o carpeta local absoluta>` en config.properties
(opcional, vacío por defecto) declara un repositorio de sólo lectura
(profile_repository.py). Git se obtiene como las pocketools: clone superficial sin
checkout, hooks ni submódulos y `git archive` a `core/cache/profile-repository`,
sustituido en cada sincronización; una carpeta local se lee en su sitio. Se listan
los archivos exportados por MITO (`*.mito.json`, `*.mito.zip`, hasta 4 MiB, 500
entradas, sin `.git` ni enlaces), validados con read_export: componentes, retenidas
y archivos, o el error. Gestionar profile → Repositorio de profiles muestra la lista
con un nombre editable (el del archivo); Instalar ejecuta exactamente Importar, con
su revisión, versiones retenidas y confirmación de hashes. Sin vínculo con el
origen: una versión nueva del repositorio se instala como otro profile. Publicar en
el repositorio queda fuera: se hace con Exportar y Git del usuario.

## Conversión del almacenamiento anterior

`mito.cmd migrate-storage` convierte explícitamente las carpetas versión-huella a
rutas estables y las selecciones antiguas a bucket/app, sin descargar ni actualizar.
Requiere aplicaciones cerradas. Conserva datos, copias por profile y accesos registrados.
Valida todo antes de mover; si existen varias instalaciones de un mismo componente
o contenido adicional ambiguo, se detiene sin elegir ni borrar. Revierte movimientos,
metadatos, profiles y accesos ante errores normales. No ofrece recuperación automática
tras una terminación abrupta: staging conserva los árboles para diagnóstico.
Las rutas absolutas guardadas por IDEs externos deben corregirse una vez a la ruta
estable. La migración no edita configuraciones de terceros.


## MCP local optativo

`mcp_service.py` pertenece al gestor Textual. Arranca disabled en cada sesión;
leer su configuración no importa el SDK ni crea listeners, workers o procesos.
El botón MCP abre `mcp_ui.py`, con control e instrucciones copiables. Su encabezado
y cierre están fuera del contenido desplazable. Sólo identidad y puerto se guardan
en core/state/mcp/settings.json. La configuración global `mcp.jobs.monitor` admite
true/false, con false por defecto. En true muestra el botón independiente MCP · Jobs
y su propio diálogo; guardar la opción en Configuración actualiza su visibilidad.
Esta opción sólo controla la presentación: el registro, consultas MCP, cancelación
y confirmaciones humanas siguen funcionando siempre. El monitor consulta salida
únicamente por acción explícita; las actualizaciones de estado no descargan logs.

Activar usa `terminal.launch_mcp` para abrir el Python privado directamente en una
pestaña MITO MCP de la ventana nombrada de la instancia. `mcp_server.py` sirve
Streamable HTTP en 127.0.0.1, sin autenticación. Usa MCP Python SDK 1.30.0 (línea v1),
Starlette y Uvicorn con dependencias transitivas y SHA-256 fijados en bootstrap.lock.json.
Rechaza Host ajeno y cualquier Origin de navegador; no ofrece CORS ni escucha en LAN.
Cualquier proceso local que alcance el puerto puede ejecutar las herramientas.

El gestor mantiene mcp.lock durante toda la vida y limpieza del servidor. Un pipe
Windows aleatorio, limitado por ACL al propietario/SYSTEM, transmite JSON, nunca
pickle. Su PID cliente se obtiene del sistema antes de asignarlo a un Job Object
con kill-on-close; el handshake precede a la apertura HTTP. No es autenticación MCP.
El servidor observa el handle del gestor y su pipe. Cerrar la pestaña/ventana mata
el proceso de consola y cerrar o matar el gestor cierra su Job Object. No hay
supervisor permanente ni reinicio automático. Desactivar cancela comandos y esperas;
una publicación ya iniciada termina antes de la salida normal. Un cierre forzado
puede interrumpir escrituras y no garantiza rollback; los jobs no se reproducen.

`mcp_tools.py` expone 25 herramientas sobre Engine, Configuration, componentes y
pocketools. Las mutaciones devuelven trabajos; los conflictos requieren relectura
y reintento. `profile_configure` y `configuration_set` exigen revisión. Las lecturas
principales y las publicaciones usan el lock común con UI/CLI. Los eventos refrescan
Inicio conservando el profile seleccionado; no cambian consolas existentes.

`Engine.installation_plan` obtiene dependencias, descargas sin hash e instantánea de
instalaciones/profiles. Las confirmaciones ocurren fuera del lock de publicación;
al recuperarlo se recalcula y compara el plan antes de descargar/publicar. Sólo
el diálogo Textual permite aprobar descargas sin hash, incluidas dependencias.
No hay herramienta MCP de aprobación. Instalar y activar siguen separados.

`jobs.py` registra antes de ejecutar y deduplica request_id dentro de la sesión.
`command_start` obtiene entorno y workspace juntos bajo lock, ejecuta argv o un
script CMD/PowerShell y gestiona stdin, stdout/stderr, timeout y cancelación.
`processes.py` crea el comando suspendido, lo asigna a un Job Object y lo reanuda:
los descendientes terminan con él, incluso si el servidor muere. Los comandos tienen
los permisos del usuario Windows; la carpeta inicial confinada no es un sandbox.

Límites: cuatro workers, 32 trabajos pendientes y 128 totales por activación;
10 MiB de salida combinada por trabajo y 64 MiB por sesión. Se drenan ambos pipes
incluso al truncar. Salida UTF-8 con cursor de bytes y lecturas de 4..65536 bytes.
Se conservan como diagnóstico hasta dos sesiones anteriores de menos de siete días,
además de la actual; la limpieza sucede al activar. Trabajos antiguos incompletos
pasan a interrupted, sin reanudación; las herramientas sólo consultan la sesión actual.
HTTP admite cuerpos de hasta 1 MiB, 32 sesiones de cliente y 30 minutos de inactividad.
