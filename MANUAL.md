# Manual de MITO

MITO (**My Integrated Terminal Orchestrator**) crea entornos de desarrollo
portátiles para Windows x64 dentro de una sola carpeta, sin permisos de
administrador ni instalaciones globales. Java, Maven, Node.js, Git, VS Code o
cualquier componente de los catálogos Scoop se instalan dentro de MITO; los
**profiles** deciden qué recibe cada consola o aplicación que abras.

Este manual tiene dos partes:

- **Guía** (capítulos 1 a 4): conceptos y un recorrido paso a paso. Léela en orden
  si es la primera vez que usas MITO.
- **Referencia** (capítulos 5 en adelante): cada pantalla, opción y comando.

## Índice

**Guía**

1. [Qué es MITO](#1-qué-es-mito)
2. [Instalación y primer arranque](#2-instalación-y-primer-arranque)
3. [Conceptos básicos](#3-conceptos-básicos)
4. [Tu primer entorno en diez minutos](#4-tu-primer-entorno-en-diez-minutos)

**Referencia**

5. [La interfaz](#5-la-interfaz)
6. [Profiles](#6-profiles)
7. [Catálogo e instalación](#7-catálogo-e-instalación)
8. [Componentes instalados](#8-componentes-instalados)
9. [Terminales y aplicaciones](#9-terminales-y-aplicaciones)
10. [Integración con Windows](#10-integración-con-windows)
11. [Aplicaciones del host](#11-aplicaciones-del-host)
12. [Accesos directos](#12-accesos-directos)
13. [Compartir entornos con el equipo](#13-compartir-entornos-con-el-equipo)
14. [Configuración global](#14-configuración-global)
15. [Proxy y red](#15-proxy-y-red)
16. [Pocketools](#16-pocketools)
17. [Actualizaciones de MITO](#17-actualizaciones-de-mito)
18. [Agentes mediante MCP](#18-agentes-mediante-mcp)
19. [Línea de comandos](#19-línea-de-comandos)
20. [Datos, copias y traslado](#20-datos-copias-y-traslado)
21. [Compatibilidad del motor y seguridad](#21-compatibilidad-del-motor-y-seguridad)
22. [Diagnóstico, logs y envío de errores](#22-diagnóstico-logs-y-envío-de-errores)
23. [Preguntas frecuentes](#23-preguntas-frecuentes)

---

# Guía

## 1. Qué es MITO

MITO resuelve un problema concreto: trabajar con herramientas de desarrollo en un
equipo donde no puedes instalar nada, o donde no quieres ensuciar el sistema.

- **Todo vive en una carpeta.** Los programas, sus datos, el `HOME`, `APPDATA`,
  temporales y proyectos están dentro de MITO. Puedes copiarla a otro equipo o a
  un disco externo y seguir trabajando.
- **Sin administrador.** MITO no escribe en `Program Files`, no toca el `PATH` del
  sistema ni instala servicios. Su propio Python, 7-Zip y Windows Terminal son
  privados.
- **Varios entornos a la vez.** Un profile puede tener Java 11 y Maven, otro Java 25
  y Node.js. Cada pestaña o aplicación recibe exactamente lo que su profile activa.
- **Miles de herramientas.** Usa los catálogos de Scoop (Main, Extras, Java,
  Versions…) como fuente de manifiestos, con un motor de instalación propio que
  verifica hashes y extrae los paquetes sin ejecutar instaladores.
- **Reproducible.** Un profile se exporta a un archivo que otra persona importa para
  obtener el mismo conjunto de herramientas, con sus archivos de configuración.

Lo que MITO **no** es: un sandbox ni una máquina virtual. Las aplicaciones se
ejecutan con tus permisos de usuario; MITO les prepara el entorno, no las aísla.

## 2. Instalación y primer arranque

### Requisitos

- Windows 10/11 x64.
- Conexión a Internet en el primer arranque (directa o mediante proxy).
- Una carpeta con permiso de escritura y **ruta corta**.

> **Ruta corta.** Si Windows no tiene activadas las rutas largas, MITO no arranca en
> carpetas de más de 32 caracteres (por ejemplo Descargas o el Escritorio): muchos
> paquetes superan los 260 caracteres al extraerse. Usa algo como `C:\mito` o
> `D:\mito`. Si la ruta es demasiado larga, MITO te lo indica y se detiene.

### Pasos

1. Descarga el ZIP de la [última release](https://github.com/danielgube/mito/releases/latest).
2. Extráelo, por ejemplo, en `C:\mito`.
3. Ejecuta `mito.cmd` con doble clic.

La primera ejecución muestra una bienvenida con las herramientas privadas que
necesita descargar (Python, 7-Zip, Windows Terminal, innounp, Textual, Pillow, SDK
MCP y sus dependencias) y pregunta `¿Deseas continuar? [s/N]`. Escribe `s`; Intro
cancela sin descargar nada. Sus versiones y hashes están fijados en el bootstrap.

Si el equipo usa proxy y `config.properties` no lo declara, el bootstrap detecta el
de Windows (manual, PAC o WPAD), prueba la conexión y te propone guardarlo. Si hay un
portal de autenticación, pide usuario y contraseña en la consola sólo para esa
sesión. Detalles en [Proxy y red](#15-proxy-y-red).

Cuando termina, se abre el **gestor de MITO** dentro de su propio Windows Terminal,
maximizado. Las siguientes ejecuciones ya no muestran la bienvenida.

Para ver la bienvenida sin instalar nada:
`powershell.exe -NoProfile -ExecutionPolicy Bypass -File core\bootstrap.ps1 -PreviewWelcome`.

### Una carpeta, una instancia

Una carpeta de MITO es una instancia con **un único home**. Si necesitas otro home
completamente independiente, extrae MITO en otra ruta. Dentro de una instancia,
los profiles comparten home pero no entorno.

## 3. Conceptos básicos

| Concepto | Qué es |
| --- | --- |
| **Instancia** | La carpeta de MITO (`C:\mito`). Contiene programas, datos y configuración. |
| **Componente** | Un paquete `bucket/app` del catálogo, por ejemplo `main/maven` o `java/temurin21-jdk`. Tiene **una sola versión instalada** en una ruta estable. |
| **Bucket** | Un catálogo de manifiestos Scoop (`main`, `extras`, `java`, `versions`…). |
| **Profile** | Un entorno con nombre: qué componentes están activos, qué variables de entorno añade y cuál es su workspace. |
| **Workspace** | La carpeta de proyectos del profile, dentro de `workspaces/`. Es donde abren sus terminales. |
| **Home** | `home/`: el usuario portátil. `HOME`, `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `TEMP` apuntan aquí. |
| **Persistencia** | Datos de un componente que sobreviven a sus actualizaciones (configuración, extensiones…). |
| **App del host** | Un programa ya instalado en Windows que MITO lanza con el entorno de un profile. |
| **Pocketool** | Un paquete de scripts compartidos que se añade al `PATH` de todos los profiles. |

Tres reglas que conviene interiorizar:

1. **Instalar y activar son cosas distintas.** Instalar descarga el componente a la
   instancia; activar lo añade a un profile. Un componente instalado puede estar
   activo en varios profiles o en ninguno.
2. **El entorno se construye al abrir.** Cada pestaña o aplicación nueva recibe el
   estado actual del profile. Lo ya abierto no cambia: tras activar algo, abre otra
   pestaña.
3. **MITO no decide por ti.** Puedes activar dos Java a la vez; el último en el orden
   del profile gana en `PATH`. MITO no impide ni corrige colisiones.

## 4. Tu primer entorno en diez minutos

Este recorrido crea un profile `curso` con Git, JDK 21, Maven, Node.js y VS Code.

### Paso 1: crear el profile

1. En la barra lateral, pulsa **Gestionar profile → Crear profile**.
2. Nombre: `curso`. Workspace: `curso` (se creará `workspaces\curso`).
3. Selecciona `curso` en el selector de profiles.

### Paso 2: instalar componentes

1. Pulsa **Buscar e instalar nuevos componentes** (o `Ctrl+F`).
2. La primera vez, pulsa **Actualizar catálogos** para descargar los manifiestos.
3. Busca `git`, selecciona `main/git` y pulsa **Instalar**. Elige **Descargar e
   instalar ahora**.
4. Repite con `java/temurin21-jdk`, `main/maven`, `main/nodejs-lts` y
   `extras/vscode`.

Si una descarga no declara hash, MITO te lo pregunta antes de descargar. Las
dependencias (por ejemplo, 7-Zip o el redistribuible de alguna herramienta) se
resuelven solas y aparecen en el plan.

### Paso 3: activar en el profile

Pulsa **Volver a Inicio** (o `Esc`). Inicio lista todo lo instalado. Marca la
casilla de cada componente para activarlo en `curso`.

### Paso 4: abrir una consola

En el menú de pestañas de Windows Terminal (la flecha junto a **+**) elige
**PowerShell (curso)** o **CMD (curso)**. Comprueba:

```bat
java -version
mvn -v
node -v
git --version
echo %MITO_PROFILE% %MITO_WORKSPACE%
```

La pestaña abre en el workspace del profile. Los comandos funcionan también si
cambias de carpeta (`cd C:\otro\proyecto`): trabajan en el directorio actual.

### Paso 5: abrir VS Code

En la fila de `extras/vscode`, pulsa **▶ Abrir**. VS Code arranca con el entorno de
`curso`: su terminal integrado tiene Java, Maven y Node, y sus extensiones y
ajustes quedan guardados dentro de MITO. Pulsa **🔗 Acc. directo** para tener un
icono en el escritorio que lo abra siempre con este profile.

### Paso 6: configurar y compartir

- **Gestionar profile → Configuración**: añade variables como `MAVEN_OPTS=-Xmx2g`.
- Edita `home\.m2\settings.xml`, `home\.npmrc` o `home\.gitconfig` como harías en tu
  perfil de usuario: el `HOME` de MITO es `home\`.
- **Gestionar profile → Configuración → Archivos → Detectar…** añade esos archivos
  al profile; **Exportar** genera un `.mito.zip` que un compañero importa para
  obtener el mismo entorno.

---

# Referencia

## 5. La interfaz

### Barra lateral

**PROFILES**

- **Selector de profile:** profile sobre el que actúan Inicio, Abrir, accesos y el
  menú de pestañas de CMD/PowerShell. MITO recuerda el último elegido y vuelve a
  abrirse con él, salvo que lo abras con un acceso «MITO - profile», que fija el suyo.
- **Gestionar profile:** crear, exportar, importar, repositorio de profiles, acceso
  directo al gestor, variables, archivos de configuración y eliminar.

**ACCIONES**

- **Inicio · Instalados:** inventario de componentes y aplicaciones del host.
- **Buscar actualizaciones:** fuerza la comprobación de versiones nuevas de los
  componentes instalados (normalmente se hace sola una vez al día).
- **Actualizar MITO:** aparece cuando hay una release posterior.
- **Descargas:** aparece con descargas en segundo plano; muestra su progreso.
- **Home** y **Workspace** (en la misma fila): abren en el Explorador `home\` y el
  workspace del profile seleccionado (la carpeta donde arrancan sus pestañas); el
  workspace se crea si aún no existe.
- **Configuración:** edita `config.properties` (idioma, shell, variables globales,
  catálogos, Pocketools, proxy…).
- **Pocketools:** sincroniza, crea y edita paquetes de comandos.
- **MCP - disabled/enabled:** servidor local para agentes de IA.
- **MCP · Jobs:** monitor de trabajos MCP (opcional).
- **Estado de Internet:** verde si hay conexión. Pulsarlo muestra la información de
  red o, sin Internet, diagnostica y propone configurar el proxy.

### Inicio

Inicio agrupa los componentes en **Activados** (arriba, en el orden del profile, que
es el orden en que se construye `PATH`), **Desactivados** y **Aplicaciones del
host**. Al marcar o desmarcar una casilla, la fila cambia de grupo.

Cada fila de componente muestra:

| Elemento | Función |
| --- | --- |
| Casilla | Activa o desactiva el componente en el profile seleccionado. |
| Nombre | `bucket/app`. |
| Versión | Botón: **Retener versión** / **Liberar para actualizar**. 🔒 indica retenida. |
| **▶ Abrir** | Lanza la aplicación con el entorno del profile. |
| **🔗 Acc. directo** | Crea un acceso en el escritorio. |
| **Extensiones ✓/✗** | Registra el componente en «Abrir con» del Explorador. |
| **Protocolos** | Reclama temporalmente un esquema URL (`vscode://`, `claude://`…). |
| **Host · ✓/✗** | Hace que el AppData real de Windows apunte a los datos de MITO. |
| **ℹ️ Info** | Descripción, notas, binarios, rutas persistentes. |
| **Actualizar** | Aparece si hay versión nueva. |
| **🗑️ Eliminar** | Desinstala el componente. |

Abrir, Acc. directo, Extensiones y Protocolos sólo aparecen si el componente está
**activo** en el profile y declara un ejecutable disponible. Las herramientas de
consola (Maven, Node, Git) no tienen ejecutable lanzable y sólo muestran casilla,
Info, Actualizar y Eliminar: se usan desde las pestañas.

Bajo la lista: **Buscar e instalar nuevos componentes**, **Agregar aplicación del
host** y, con más de una actualización pendiente, **Actualizar todos (N)**.

La zona inferior muestra el log de la sesión. **Copiar log** copia el texto completo;
los errores aparecen en rojo.

A la izquierda de los atajos, la **barra de almacenamiento** muestra lo que ocupa
MITO, sus temporales y el espacio libre del disco. Se mide al abrir y tras instalar,
actualizar, eliminar o activar; no se recalcula continuamente. Púlsala para ver el
desglose y **Eliminar temporales**: restos de operaciones interrumpidas
(`core\staging`), el TEMP de los profiles (`home\tmp`) y descargas aún sin instalar
(`core\cache\downloads`, habrá que descargarlas de nuevo). Se conservan los archivos
en uso, los modificados en la última hora y cualquier copia que pueda contener datos
tuyos.

### Atajos

- `Ctrl+F`: catálogo con la búsqueda enfocada.
- `Esc`: volver a Inicio o cerrar un diálogo cancelable.
- `Ctrl+Q`: salir del gestor (pide confirmación si hay descargas pendientes).

## 6. Profiles

Un profile se guarda en `profiles/<nombre>.json` y contiene:

- un workspace relativo a `workspaces/`;
- una lista ordenada de componentes activos;
- variables de entorno propias;
- opcionalmente, una tabla de archivos de configuración.

Crear un profile no instala nada. Una instancia nueva tiene un profile `default`
vacío. Los nombres no pueden escapar de las carpetas administradas por MITO.

### Activar y desactivar

Marcar o desmarcar una casilla en Inicio sólo cambia la selección: no descarga ni
borra binarios. Puedes activar componentes de la misma familia (varios JDK, varios
Tomcat). MITO conserva el orden de activación al construir `PATH`; si dos
componentes declaran el mismo comando o variable, prevalece el último.

Lo ya abierto mantiene su entorno. Abre una pestaña o aplicación nueva para aplicar
activaciones, actualizaciones o cambios de variables.

### Configuración del profile

**Gestionar profile → Configuración** reúne en un solo diálogo, con pestañas, todo lo
que define el profile además de sus componentes:

- **Variables**: variables de entorno del profile.
- **Archivos**: archivos de configuración que viajan al exportar.
- **Certificados**: sitios HTTPS que el profile necesita.
- **Preparación**: comandos que preparan el entorno tras importar el profile.

Cada pestaña indica entre paréntesis cuántos elementos tiene. **Guardar** escribe
todas a la vez; la cruz, **Cancelar** y `Esc` descartan lo no guardado. Instalar o
quitar una raíz en **Certificados** actúa en el momento, porque cambia el almacén de
Windows, no el profile.

### Variables de entorno

La pestaña **Variables** edita las variables del profile.

Los valores son texto, con una excepción: pueden usar las rutas que calcula MITO,
que se sustituyen al abrir cada pestaña o aplicación:

`%MITO_ROOT%`, `%MITO_WORKSPACE%`, `%MITO_PROFILE%`, `%HOME%`, `%USERPROFILE%`,
`%APPDATA%`, `%LOCALAPPDATA%`, `%TEMP%` y `%TMP%`.

```properties
KAFKA_HOME=%MITO_ROOT%\core\apps\main\kafka
```

Así el valor sigue siendo válido si mueves MITO o compartes el profile. Cualquier
otra referencia (`%PATH%`, `%USERNAME%`, `$env:X`) se deja tal cual.

Prioridad de menor a mayor:

1. variables declaradas por los componentes (`JAVA_HOME`, `M2_HOME`…);
2. variables globales `env.*` de `config.properties`;
3. variables del profile.

Están reservadas y no se pueden redefinir: `PATH`, `MITO_*`, `HOME`, `USERPROFILE`,
`APPDATA`, `LOCALAPPDATA`, `TEMP`, `TMP`, `HOMEDRIVE` y `HOMEPATH`.

MITO añade siempre:

| Variable | Valor |
| --- | --- |
| `MITO_PROFILE` | Nombre del profile activo. |
| `MITO_ROOT` | Carpeta de la instancia. |
| `MITO_WORKSPACE` | Ruta absoluta del workspace del profile. |

Úsalas en CMD como `%MITO_WORKSPACE%` y en PowerShell como `$env:MITO_WORKSPACE`.

### Java dentro de MITO

Java en Windows ignora `USERPROFILE` y, sin ayuda, Maven, Gradle o un IDE guardarían
su repositorio y configuración en tu carpeta de usuario real (`C:\Users\...\.m2`).
Por eso MITO añade a `JAVA_TOOL_OPTIONS`, en todos los profiles:

- `-Duser.home=<MITO>\home`: `.m2`, `.gradle` y similares quedan dentro de MITO.
- `-Djavax.net.ssl.trustStoreType=Windows-ROOT`: Java confía en los mismos
  certificados que Windows. En redes con proxy que inspecciona TLS, Maven descarga
  sin errores `PKIX` y sin desactivar la verificación SSL.

Tus valores de `JAVA_TOOL_OPTIONS` (globales o del profile) se añaden detrás y
prevalecen si repiten una propiedad. Para que un profile use el `cacerts` del JDK:
`JAVA_TOOL_OPTIONS=-Djavax.net.ssl.trustStoreType=PKCS12`. Cada `java` mostrará
`Picked up JAVA_TOOL_OPTIONS: …`; es normal.

### Archivos de configuración

La pestaña **Archivos** de **Gestionar profile → Configuración** es la lista de
archivos y carpetas que viajan con el profile al exportarlo: por ejemplo `.m2/settings.xml`,
`.npmrc`, `.gitconfig` o el `.vscode` del workspace.

- **Archivo…** / **Carpeta…** eligen una ruta; también puedes escribirla.
- **Detectar…** propone los habituales (Maven, npm, Git, Gradle, pip, NuGet,
  Docker…) que existan en home o en el workspace.
- Las rutas deben estar en home, en el workspace del profile o en el persist de un
  componente activo.
- Si un archivo parece contener usuarios, contraseñas o tokens, la fila lo indica
  y marca **Sanitizar**: al exportar, esos valores se sustituyen por `XXX` en el
  ZIP, sin tocar tu archivo. La detección es heurística por nombre de clave y URL:
  revisa lo que compartes.

Cada fila tiene además:

- **Componente**: a qué componente pertenece esa configuración (por ejemplo,
  `.m2/settings.xml` → `main/maven`). **Detectar…** lo propone solo, buscando qué
  componente activo pone en el `PATH` el comando de la herramienta (`mvn`, `npm`,
  `git`…). Es opcional y viaja al exportar. Así, **Info** del componente muestra arriba
  **Gestionado por el profile** con esos archivos, un botón **Abrir** y **Editar en
  Configuración**.
- **Abrir**: abre el archivo con su aplicación o la carpeta en el Explorador.

La asociación sólo da visibilidad: no mueve ni copia nada, y la herramienta sigue
leyendo su archivo donde siempre.

Límite: 2 MiB y 1000 archivos. No sirve para librerías, cachés ni binarios. No se
siguen junctions ni symlinks. Quitar una fila nunca borra el archivo.

### Certificados

En redes corporativas es habitual que un proxy inspeccione el tráfico HTTPS con una
CA propia. Si tu Windows no la conoce, Maven, npm, Git y las descargas de MITO
fallan con errores de certificado.

La pestaña **Certificados** de **Gestionar profile → Configuración** guarda los sitios
HTTPS que necesita el profile (por ejemplo `https://repo1.maven.org` o el Nexus de tu equipo) y los
comprueba con los certificados de Windows, por la misma ruta de red que usa MITO:

| Estado | Qué significa |
| --- | --- |
| De confianza | No hay que hacer nada. |
| CA desconocida: raíz instalable | **Instalar raíz** la añade sólo para tu usuario, sin administrador. Antes ves su nombre, caducidad y huella SHA-256, y Windows pide confirmación. |
| CA desconocida: el servidor no envía la raíz | Pide el certificado de la CA a sistemas. |
| No se pudo comprobar | Error de red, de proxy o un nombre que no coincide. |

**Raíces instaladas por MITO** lista lo que MITO ha añadido; **Quitar del almacén**
retira sólo esas. Los sitios viajan al exportar el profile y, al importarlo, la
revisión ofrece **Comprobar certificados…** antes de descargar nada.

Desde la consola: `mito.cmd trust check --profile curso` y
`mito.cmd trust install --profile curso`.

### Preparación

Algunos pasos no son instalar un componente ni copiar un archivo: instalar en VS Code
una extensión que viaja como archivo del profile, configurar Git, crear una carpeta…
La pestaña **Preparación** de **Gestionar profile → Configuración** guarda esos pasos
como comandos de PowerShell:

- **Añadir comando** crea una fila con una descripción opcional y el comando, que
  puede ocupar varias líneas. **↑** y **↓** cambian el orden; **Quitar** la elimina.
- Se ejecutan en orden, con el mismo entorno que una pestaña del profile (`PATH`,
  `JAVA_HOME`, variables…) y su workspace como carpeta de trabajo. Admiten las
  variables de entorno de PowerShell, por ejemplo `$env:MITO_WORKSPACE`, y `%…%`
  cuando el comando las expande (como `cmd /c`).
- **Guardar y ejecutar ahora** guarda la configuración y los lanza; la salida de cada
  uno aparece en el log. Si uno falla, se indica y se sigue con el siguiente.
- Deben poder repetirse sin romper nada: se ejecutan otra vez cada vez que se piden.

Ejemplo para instalar una extensión que viaja en `workspaces\<profile>\extensiones`
(añádela también en **Archivos**, asociada a VS Code):

```powershell
code --install-extension "$env:MITO_WORKSPACE\extensiones\mi-extension.vsix"
```

Los comandos viajan al exportar y el diálogo de exportar los lista. **Al importar
nunca se ejecutan solos**: cuando el profile está importado y sus componentes
instalados, MITO muestra cada comando tal cual y pregunta; por defecto, **Ahora no**.
Son código de quien creó el profile y se ejecutan con tus permisos: ejecútalos sólo
si confías en su origen. Siempre puedes revisarlos y lanzarlos después desde la
pestaña Preparación o con `mito.cmd profile setup <profile>`.

### Duplicar un profile

Para empezar un profile parecido a otro (por ejemplo, la misma pila con otra versión
de Java), selecciona el profile de origen, abre **Gestionar profile**, escribe el
nombre nuevo y pulsa **Duplicar**. Equivale a `mito.cmd profile duplicate <origen> <nuevo>`.

La copia tiene los mismos componentes activos, variables, tabla de **Archivos**,
sitios de **Certificados** y comandos de **Preparación** (sin ejecutarlos), y un
workspace propio en el que sólo se copian las entradas de workspace de **Archivos**
(no tus proyectos). Los datos persistentes propios del profile, como la
configuración y extensiones de VS Code, también se copian. El home es común a todos
los profiles, así que `.m2\settings.xml` o `.gitconfig` ya son los mismos. Después
activa, desactiva o instala lo que cambie. No se copian «Abrir con», «En host»,
aplicaciones del host ni accesos directos. Cierra las aplicaciones del profile de
origen antes de duplicar para que no haya archivos bloqueados.

### Eliminar un profile

**Eliminar profile** pide confirmación. Conserva su workspace, componentes y datos,
y archiva una copia del JSON en `core/state/deleted-profiles`. El último profile no
se puede eliminar. Las pestañas abiertas conservan el entorno hasta cerrarse; los
accesos directos de ese profile dejan de funcionar.

## 7. Catálogo e instalación

**Buscar e instalar nuevos componentes** abre los catálogos configurados:

- búsqueda por nombre, bucket, descripción, palabras y números (`java 21 lts`
  prioriza los que contienen los tres términos);
- casillas para incluir o excluir buckets (la selección se recuerda);
- estado **Disponible**, **Instalado** o **Todavía no soportado**;
- descripción, notas y pasos relevantes del manifiesto; **Manifiesto** muestra el JSON;
- **Instalar**, **Versiones…** y **Actualizar catálogos**.

### Instalar

Selecciona una fila y pulsa **Instalar**. MITO resuelve todas las dependencias,
valida el plan, descarga, verifica hashes, extrae en staging y sólo entonces publica.
Si algo falla, no queda nada a medias.

MITO pregunta:

- **Descargar e instalar ahora**: espera a que termine.
- **Descargar en segundo plano**: puedes seguir trabajando; el botón **Descargas**
  muestra el progreso y, al terminar, instalas desde esa lista o desde Inicio sin
  esperar a la red. Si cierras MITO, las descargas se reanudan al volver.

Si alguna descarga no tiene hash (incluidas dependencias), un diálogo enumera los
componentes y pide confirmación antes de acceder a la red.

Después de instalar, vuelve a Inicio y activa el componente en los profiles que
quieras.

### Instalar otra versión

**Versiones…** instala una versión concreta, por ejemplo una anterior compatible
con tu servidor:

- **Histórico Git del bucket** (sólo buckets en GitHub): versiones que el bucket
  publicó, con su manifiesto, URL y hash reales.
- **Otra versión** escrita a mano: se genera desde `autoupdate`, como
  `scoop install app@versión`. Se verifica el hash si el manifiesto sabe obtenerlo.

La versión elegida sustituye a la instalada en la misma ruta y queda **retenida**.
No todas las versiones antiguas siguen disponibles en sus servidores.

### Catálogos

**Actualizar catálogos** reemplaza los snapshots de manifiestos; no actualiza
instalaciones ni cambia activaciones. Las fuentes se configuran con `bucket.<nombre>`
(ver [Configuración global](#14-configuración-global)).

## 8. Componentes instalados

Cada `bucket/app` tiene una sola versión y una ruta estable:

```text
core/apps/<bucket>/<app>
```

Así puedes configurar, por ejemplo, `C:\mito\core\apps\versions\tomcat9` en tu IDE
y seguirá siendo válida tras actualizar.

### Info

Muestra descripción, notas, binarios base, binarios del profile (si tiene copia
propia) y destinos persistentes. **Abrir** junto a una ruta la muestra en el
Explorador. Consultar Info no crea datos ni activa nada. Si la versión está
retenida, Info lo indica y ofrece **Liberar**.

### Actualizar

Al abrir el gestor, MITO consulta como máximo una vez al día los manifiestos de los
componentes instalados (o al pulsar **Buscar actualizaciones**). El botón
**Actualizar** de cada fila es:

- **verde**: hay versión nueva;
- **amarillo** (*En cola* / *Descargando…*): se está descargando en segundo plano;
- **azul**: ya está descargada; actualizar no esperará a la red.

La actualización sustituye los binarios en la misma ruta, reconstruye las copias por
profile y conserva activación y persistencia. **Cierra la aplicación antes** y abre
pestañas nuevas después. **Actualizar todos (N)** las aplica una a una y se detiene
en el primer fallo; las retenidas no se incluyen.

### Retener versión

Pulsa la versión de un componente en Inicio:

- **Retener versión**: Actualizar no la sustituye, y un profile exportado instalará
  exactamente esa versión.
- **Liberar para actualizar**: vuelve a proponer la del catálogo.

### Eliminar

Informa de la versión y de los profiles afectados. Retira el componente de esos
profiles y borra sus binarios y copias, pero conserva home, persistencia y
workspaces. Si la aplicación está en uso, pide cerrarla. No elimina dependientes ni
accesos directos que hagan referencia al componente.

## 9. Terminales y aplicaciones

### Pestañas

MITO usa una ventana maximizada de su Windows Terminal privado por instancia. El
menú de pestañas ofrece, por cada profile, **MITO**, **PowerShell (profile)** y
**CMD (profile)**. Cada pestaña nueva reconstruye el entorno desde el estado actual;
no hay sincronización en caliente.

El botón **+** y `Ctrl+Shift+1` abren el shell configurado en
`terminal.defaultShell` (`cmd` por defecto; también `powershell` o `mito`) con el
profile seleccionado en el gestor. Cambiar de pestaña no cambia ese profile.

Las pestañas abren en el workspace, pero los comandos (`git`, `mvn`, `node`…)
trabajan en el directorio desde el que los invocas.

### Abrir aplicaciones

**▶ Abrir** muestra un diálogo con:

- **Entrada:** si el componente declara varios ejecutables (por ejemplo, la
  aplicación y su ayuda `.chm`), elige cuál abrir. Los CHM se abren con `hh.exe` de
  Windows y el entorno del profile.
- **Argumentos:** se añaden tras los argumentos fijos del manifiesto. Las comillas
  agrupan valores con espacios.
- **Proceso:**
  - *detached* (independiente): el programa sigue por su cuenta.
  - *attached* (acoplado): se abre una pestaña dedicada que posee el árbol de
    procesos. Cerrarla termina forzosamente la aplicación y sus descendientes. Al
    terminar, la pestaña conserva la salida, muestra el código y espera `Intro`.

Procesos que reutilicen una instancia previa o deleguen en un servicio externo
pueden quedar fuera del árbol acoplado.

### Copias por profile

Regla genérica: si un manifiesto declara **`persist` y `shortcuts`** (típico de
aplicaciones de escritorio como VS Code), cada profile recibe su propia copia de
binarios en `core/profile-apps/<profile>/<bucket>/<app>` y sus propios datos en
`home/profiles/<profile>/persist`. Así, el VS Code de `curso` tiene extensiones y
ajustes distintos del de otro profile. El resto de componentes comparte binarios y
persistencia.

## 10. Integración con Windows

Estas tres acciones son opcionales y explícitas: MITO no las hace por su cuenta.

### Extensiones («Abrir con»)

**Extensiones ✓/✗** registra el componente en el menú **Abrir con** del Explorador
para las extensiones que elijas. Al usarlo, el archivo se abre con el entorno y la
copia del profile.

- Tabla de extensiones con presets (Word, Excel, PowerPoint, PDF / eBook, 7-Zip,
  VLC, IrfanView, Notepad++), un desplegable de habituales y texto libre.
- Escribe en `HKCU` un ProgID `MITO.<hash>` por profile y componente que lanza
  `mito run`. **No cambia la aplicación predeterminada** ni toca ProgIDs ajenos; si
  quieres que sea la predeterminada, elígela en el diálogo de Windows con
  «Usar siempre».
- Guardar sin extensiones retira la entrada. También se retira al eliminar el
  componente o el profile.

### Protocolos

Algunos inicios de sesión vuelven del navegador por un esquema propio
(`vscode://`, `claude://`…). Windows lo envía a la aplicación registrada en el
sistema, que puede no ser la de MITO.

**Protocolos** abre un diálogo con los esquemas candidatos y su estado actual.
**Reclamar** apunta el esquema a `mito run` con el profile; **sólo mientras el
diálogo está abierto**: lo comprueba cada 5 s y lo recupera si otra aplicación lo
sobrescribe. Al cerrar el diálogo se restaura lo anterior.

Uso típico: abre la app desde MITO, abre **Protocolos**, reclama el esquema, completa
el inicio de sesión en el navegador y cierra el diálogo.

### Host (datos en el host)

**Host · ✓/✗** crea junctions desde el `AppData` real de Windows hacia los datos de
la app en MITO. Sirve cuando el sistema arranca la aplicación por su cuenta (inicio
automático, asociaciones) y quieres que use los mismos datos.

- Sólo comparte datos, **no el entorno**: lo arrancado por Windows no tiene el
  `PATH`, variables ni workspace del profile.
- Candidatos por nombre del ejecutable declarado. Si ya existe una carpeta en el
  host, con confirmación se aparta como `<nombre>.mito-backup-<fecha>` y se restaura
  al desenlazar. Nunca se borra.
- Cierra la aplicación antes de enlazar o desenlazar.

## 11. Aplicaciones del host

**Agregar aplicación del host** muestra los programas encontrados en los accesos del
menú Inicio y del escritorio, con un filtro. Elige uno o pulsa **Examinar…** para un
`.exe`, `.bat`, `.cmd` o `.ps1` cualquiera. MITO guarda una referencia: no copia ni
instala el programa.

Al abrirlas, reciben `PATH`, variables, workspace y `APPDATA` del profile
seleccionado, con los mismos modos, argumentos y accesos directos que los
componentes. **Info** muestra el ejecutable; **Eliminar** retira la referencia sin
borrar el programa ni sus datos. No se incluyen al exportar un profile.

### Cache y Data

**Data** corresponde a `AppData\Roaming` y **Cache** a `AppData\Local`. Al
enlazarlos, el home de MITO apunta (junction) a la carpeta existente de la app en
el host, para que use su configuración de siempre. Es la dirección inversa a
**Host** de los componentes.

Al agregar la aplicación, MITO busca candidatos por nombre y te pregunta por cada
uno. Cierra la aplicación antes de enlazar o desenlazar. Desenlazar y eliminar la
referencia conservan los datos del host; no los copian al home portátil.

## 12. Accesos directos

### Acceso al gestor

Hay dos tipos:

- **MITO** (sin profile fijo): abre el gestor con el último profile que elegiste, igual
  que `mito.cmd`. Se crea automáticamente una sola vez, en la primera ejecución tras
  extraer MITO; si lo borras, no vuelve a aparecer. Para crearlo de nuevo:
  **Configuración → Crear acceso directo a MITO** (o `mito.cmd shortcut`).
- **MITO - profile**: **Gestionar profile → Acceso directo** crea un acceso que abre
  siempre ese profile, con su etiqueta en el icono.

Las consolas se abren desde las pestañas; no se generan lanzadores de terminal ni
enlaces en la raíz de la instancia.

### Acceso a una aplicación

**🔗 Acc. directo** (componentes activos y aplicaciones del host) guarda:

- profile y componente `bucket/app` (o la referencia del host);
- entrada elegida, si hay varias;
- etiqueta del icono (hasta 4 letras o números) y color de fondo;
- modo independiente o acoplado;
- argumentos.

Se llama `<profile> - <bucket>-<app>.lnk`, por ejemplo `curso - extras-vscode.lnk`, y
ejecuta `mito run --profile curso --app extras/vscode`. No fija versión: sigue
funcionando tras actualizar. El icono se extrae del ejecutable y se le superpone la
etiqueta; si no se puede, se usa el de MITO.

Si desactivas el componente en ese profile, el acceso no lo abre: muestra un aviso
para que lo actives en Inicio. Cualquier otro error al lanzar desde el escritorio,
«Abrir con» o un protocolo también aparece en una ventana.

Antes de lanzar, el acceso comprueba la red y, si hay un portal de autenticación,
muestra una ventana de Windows para iniciar sesión (cancelar abre igualmente la
aplicación).

Windows guarda rutas absolutas en los `.lnk`. Si **mueves** la instancia, MITO los
reescribe al arrancar; si la **copias**, crea accesos nuevos desde la copia.

## 13. Compartir entornos con el equipo

### Exportar

**Gestionar profile → Exportar** genera:

- un **JSON** (`.mito.json`) con los componentes activos, las versiones retenidas y
  las variables del profile, si no tiene archivos de configuración;
- un **ZIP** (`.mito.zip`) que añade los archivos de configuración, si los tiene.

Si el archivo de destino ya existe, **Exportar** avisa y el botón pasa a
**Sobrescribir**: sólo al pulsarlo se sustituye, escribiendo antes el nuevo archivo
completo para no dejar nunca uno a medias. Desde la consola: `--overwrite`. Los
archivos de la propia instancia (`profiles\`, `core\`) no se pueden sobrescribir.

La pantalla de exportar lista los componentes: los **activos** van siempre (marcados
y sin poder quitarlos) y los **desactivados** se pueden marcar para incluirlos.
Debajo muestra, a modo informativo y tal como viajarán, las variables (con `XXX` y
`%MITO_ROOT%` ya aplicados), los sitios de confianza y los archivos de configuración,
indicando cuáles van sanitizados. Estos
viajan aparte y, al importar, se instalan **sin activar**, igual que estaban en tu
profile. Sus dependencias sí quedan activas. Desde la consola:
`mito.cmd profile export curso curso.mito.zip --include extras/dbeaver`.

Las variables cuyo nombre parece una credencial (`*PASSWORD*`, `*TOKEN*`,
`*SECRET*`…) viajan como `XXX`, y la ruta de tu instancia se escribe como
`%MITO_ROOT%` para que funcione en la de otra persona. No incluye binarios,
variables globales, proxy, workspace ni aplicaciones del host. Revisa los archivos:
viajan tal cual, salvo los valores sanitizados.

### Importar

**Importar** pide el archivo y un nombre nuevo. Antes de hacer nada muestra el plan:
componentes y dependencias, qué está instalado, qué se sustituirá, las variables
del profile y, para cada archivo, su destino y estado (nuevo, idéntico o distinto).
Las variables que llegan como `XXX` se marcan para que pongas tu valor en
**Gestionar profile → Configuración**; las que contienen una ruta de otro equipo se
marcan para que las revises.

- Los archivos que ya existen con otro contenido en home se conservan salvo que
  marques **Sobrescribir** en cada uno.
- El workspace y el persist aislado del profile nuevo se escriben siempre.
- Usa las versiones disponibles en los catálogos del destinatario (salvo las
  retenidas). Si a la instalación le falta algún catálogo que el profile necesita
  (por ejemplo, un MITO recién extraído), lo descarga antes de mostrar el plan. Los
  catálogos que ya tienes no se actualizan. Los buckets deben estar configurados.
- Si algo falla, el profile no se crea y los archivos escritos se revierten.
- Si el profile trae comandos de **Preparación**, al terminar se muestran y sólo se
  ejecutan si pulsas **Ejecutar comandos** (ver [Preparación](#preparación)).

```bat
mito.cmd profile export curso curso.mito.zip
mito.cmd profile import curso.mito.zip --name curso
```

### Distribuir MITO con un profile incluido

Para repartir un entorno listo para usar, añade el export a una carpeta `import\` del
ZIP de MITO:

```text
mito\
  mito.cmd
  import\equipo.mito.zip
  core\…
```

Al abrir el gestor, MITO ofrece **PROFILES INCLUIDOS → Importar**, que sigue la
importación normal (catálogos, revisión, certificados). El nombre del profile sale del
archivo (`equipo.mito.zip` → `equipo`). Cada archivo se ofrece una sola vez y no se
ofrece si ya existe un profile con ese nombre; con **Ahora no** puedes importarlo
después desde **Gestionar profile → Importar**. No hace falta tocar `config.properties`.
`import\` está fuera de Git.

### Repositorio de profiles

Configura `profiles.repository` con una URL Git HTTP/HTTPS o una carpeta (local o
compartida) que contenga exports `*.mito.json` / `*.mito.zip`.
**Gestionar profile → Repositorio de profiles** los lista; **Instalar** sigue la
importación normal. MITO no publica en el repositorio: copia allí tus exports.

```properties
profiles.repository=https://git.organizacion.example/equipo/mito-profiles.git
```

## 14. Configuración global

**Configuración** edita `config.properties` sin perder comentarios ni claves
desconocidas. El selector añade opciones conocidas, variables `env.*`, fuentes
`bucket.*`, `pocketool.*` y campos del proxy. Sólo **Guardar** escribe.

El archivo separa clave y valor por el primer `=`, recorta espacios y no interpreta
comillas ni escapes.

### Opciones principales

| Clave | Uso |
| --- | --- |
| `mito.language` | `system` (detecta Windows) o uno de los 24 idiomas oficiales de la UE. Reabre el gestor. |
| `mito.theme` | Tema del gestor: `mito` (por defecto) o uno de los de Textual (`nord`, `dracula`, `textual-light`…). También se elige con `^p` → Theme y se guarda aquí; se aplica al momento. |
| `terminal.defaultShell` | `cmd`, `powershell` o `mito` para el botón **+**. |
| `env.<NOMBRE>` | Variable global para todos los profiles. |
| `bucket.<nombre>` | Fuente de catálogo: Git HTTP/HTTPS o carpeta local. |
| `pocketool.<nombre>` | Paquete de Pocketools. |
| `profiles.repository` | Repositorio de profiles compartidos. |
| `shortcut.badgeText` | Etiqueta por defecto de los accesos creados por CLI. |
| `http_proxy`, `https_proxy`, `no_proxy` | Proxy (ver capítulo 15). |
| `network.check_url`, `network.poll_seconds` | Comprobación de Internet. |
| `mito.update_url` | Origen de actualizaciones de MITO. |
| `mcp.jobs.monitor` | Muestra **MCP · Jobs**. |
| `posthog.enabled` | Envío de errores (ver capítulo 22). |

### Variables globales

```properties
env.MAVEN_OPTS=-Xmx2g
env.MI_VARIABLE=desarrollo
```

Se aplican a todos los profiles, por debajo de sus variables propias.
`env.VARIABLE=` establece una cadena vacía.

### Fuentes de catálogo

```properties
bucket.main=https://github.com/ScoopInstaller/Main
bucket.extras=https://github.com/ScoopInstaller/Extras
bucket.versions=https://github.com/ScoopInstaller/Versions
bucket.java=https://github.com/ScoopInstaller/Java
```

Sin Git también puedes importar una carpeta:
`mito.cmd bucket import main C:\catalogos\Main-master`.

## 15. Proxy y red

### Configuración

```properties
http_proxy=http://proxy.organizacion.example:8080
https_proxy=http://proxy.organizacion.example:8080
no_proxy=localhost,127.0.0.1,.organizacion.example
enable_proxy_authentication=true
proxy_authentication_url=https://portal.organizacion.example/login
proxy_authentication_username_field=username
proxy_authentication_password_field=password
```

Nunca escribas usuario ni contraseña en `config.properties`. Una clave de proxy vacía
fuerza conexión directa.

### Botón de Internet

- **Con Internet**, abre la información de red: ruta (directa o proxy), tiempo de
  respuesta y adaptadores activos (IP, puerta de enlace, DNS…).
- **Sin Internet**, diagnostica: prueba la ruta de `config.properties`, el proxy de
  Windows (manual, PAC o WPAD) y, si había proxy, la conexión directa. Si encuentra
  una ruta o un portal, muestra lo que guardaría y pide **Guardar y conectar**.

Con un portal de autenticación, pide usuario y contraseña en un diálogo. Sólo se
mantienen en memoria durante el intento y se vuelven a pedir en cada sesión. El POST
se queda en el mismo origen, valida TLS y no reenvía credenciales en redirecciones.

Con el gestor abierto, el estado se comprueba cada `network.poll_seconds` segundos
(20 por defecto; 0 lo desactiva).

### Límites

El flujo sirve para portales que autorizan la conexión del equipo. No implementa
HTTP 407 Basic/NTLM, SSO interactivo ni CAPTCHA. Los procesos reciben
`HTTP_PROXY`, `HTTPS_PROXY` y `NO_PROXY`, pero cada aplicación decide si los
respeta (Maven, npm y Git suelen necesitar su propia configuración de proxy en
`settings.xml`, `.npmrc` o `.gitconfig`). MITO no modifica el proxy de Windows.

Para ver el proxy que resuelve Windows, incluido el de un PAC:

```powershell
[Net.WebRequest]::GetSystemWebProxy().GetProxy([Uri]'https://github.com/')
```

## 16. Pocketools

Pocketools publica paquetes de scripts en el `PATH` de todos los profiles. Son la
forma de compartir los comandos de utilidad del equipo.

### Consumir un paquete

```properties
pocketool.equipo=https://servidor.example/herramientas.git
pocketool.local=C:/herramientas-locales
```

Cada origen debe tener en su raíz un `pocketool.json`:

```json
{"info": "Herramientas y alias compartidos del equipo"}
```

Abre **Pocketools** y pulsa **Actualizar**. MITO valida el contenido, lo publica en
`pocketools/<nombre>` y su raíz entra en el `PATH` de las pestañas nuevas. Si la
obtención falla, conserva la copia anterior. Quitar la propiedad lo retira de los
entornos nuevos sin borrar archivos.

MITO no ejecuta scripts al sincronizar, no instala dependencias ni admite submódulos
o Git LFS. Los repositorios privados necesitan credenciales ya configuradas en Git.

### Crear y editar comandos

**Pocketools → Crear paquete** pide un nombre y una descripción y crea
`pocketools/<nombre>` con su `pocketool.json`, registrado como
`pocketool.<nombre>=pocketools/<nombre>` (relativo, para poder mover MITO).

En **Comandos → Nuevo comando** escribe el nombre (letras ASCII, números, `-`, `_`)
y el contenido. CMD es el tipo por defecto; también PowerShell. La plantilla
incluye como comentarios las variables disponibles (`MITO_PROFILE`, `MITO_ROOT`,
`MITO_WORKSPACE`, `HOME`…). PowerShell se guarda con BOM. CMD se guarda con
finales CRLF y la plantilla pasa la consola a UTF-8 sólo mientras dura el comando:
el cuerpo va debajo de `:main` y, al salir (también con `exit /b` o un error),
restaura la página de códigos anterior y conserva el código de salida.
Para cada `.ps1` se genera un `.cmd` homónimo para poder llamarlo desde CMD.

CMD lee mal los `.cmd`/`.bat` con finales sólo LF, sobre todo con la consola en
UTF-8: se come caracteres («"em" no se reconoce…»). Los scripts que llame un
comando deben tener CRLF; en un repositorio Git, fíjalo con `.gitattributes`
(`*.cmd text eol=crlf`). **Actualizar** avisa de los `.cmd`/`.bat` del paquete con
finales LF, pero no los modifica.

**Abrir carpeta** permite añadir scripts auxiliares de cualquier lenguaje; usa
`%~dp0` (CMD) o `$PSScriptRoot` (PowerShell) para localizarlos. **Guardar** escribe
directamente en el paquete. Abre una pestaña nueva para usar un paquete recién
registrado.

Para un paquete consumido por URL, **Comandos → Editar copia local** descarga su
historial Git y te permite editarlo en `pocketools/<nombre>`.

### Git

- **Gestionar con Git** inicializa el repositorio del paquete.
- **Guardar y revisar Git** guarda y abre la selección de archivos del commit.
- **Crear commit**, **Commit y subir** y **Subir commits** registran y suben los
  cambios de la rama actual, sin forzar ni ejecutar hooks.

Git debe tener identidad y credenciales configuradas. No hay pull automático,
selección de ramas, LFS ni submódulos.

### Acceso directo a un comando

**Comandos → Acceso directo** crea un icono que abre una pestaña con el profile
elegido y ejecuta el comando, con argumentos opcionales. La pestaña espera `Intro`
al terminar.

## 17. Actualizaciones de MITO

MITO comprueba una vez al día `mito.update_url` (API de releases compatible con
GitHub o Gitea). Si hay una versión estable posterior, aparece **Actualizar MITO**.

Tras confirmar, se abre un CMD separado que espera a que cierres las aplicaciones y
ventanas de MITO. Si un proceso de la instancia sigue vivo (por ejemplo, un agente
que Windows arranca al iniciar sesión), lo muestra y permite cerrarlo con `C`. Se
sustituyen programa, arranque e identidad; se conservan configuración, profiles,
componentes, home y workspaces.

### Actualización offline

Copia en `update/`:

```text
mito-<versión>-windows-x64.zip
mito-<versión>-windows-x64.zip.sha256
```

El `.sha256` es opcional; sin él se pide confirmación. Como las releases no incluyen
runtimes, el modo offline exige que no cambie el bootstrap.

### Servidor de releases propio

```properties
mito.update_url=https://git.organizacion.example/api/v1/repos/herramientas/mito/releases/latest
```

La URL debe devolver JSON de release, no una página HTML.

## 18. Agentes mediante MCP

MITO puede exponer un servidor MCP local para que un agente de IA (Claude Code,
Codex, VS Code…) gestione profiles, componentes y comandos.

1. Pulsa **MCP - disabled**. El diálogo muestra el puerto y la configuración para
   cada cliente.
2. Pulsa **enabled**: aparece la pestaña **MITO MCP**.
3. Copia la configuración del cliente que uses. MITO no modifica esos clientes.

El servidor usa Streamable HTTP en `127.0.0.1`, sin autenticación ni exposición a
otros equipos. Cada apertura del gestor empieza desactivada. Cerrar la pestaña MCP,
la ventana o el gestor lo apaga y cancela los trabajos pendientes.

Las herramientas permiten consultar, crear, configurar y eliminar profiles; buscar y
refrescar catálogos; planificar, instalar, actualizar y retirar componentes;
activarlos; editar configuración y Pocketools; y ejecutar comandos con un profile.

Las descargas sin hash esperan confirmación humana en la interfaz. Los comandos no
están aislados: usan tus permisos y pueden acceder fuera del workspace.

`mcp.jobs.monitor=true` muestra **MCP · Jobs** para ver estado y salida de los
trabajos y cancelarlos.

## 19. Línea de comandos

```bat
:: Arranque
mito.cmd
mito.cmd start --profile curso
mito.cmd ui

:: Catálogos
mito.cmd bucket refresh
mito.cmd bucket refresh java
mito.cmd bucket import equipo C:\catalogos\equipo
mito.cmd search "java 21 lts"
mito.cmd search --compatible python

:: Profiles
mito.cmd profile list
mito.cmd profile show curso
mito.cmd profile create curso --workspace curso
mito.cmd profile duplicate curso curso2
mito.cmd profile delete curso
mito.cmd profile export curso curso.mito.zip
mito.cmd profile import curso.mito.zip --name curso
mito.cmd profile setup curso          :: comandos de preparación (pregunta antes)
mito.cmd profile setup curso --yes    :: sin preguntar

:: Componentes
mito.cmd installed
mito.cmd install java/temurin21-jdk
mito.cmd install main/maven --profile curso
mito.cmd activate main/maven --profile curso
mito.cmd deactivate main/maven --profile curso

:: Consolas y aplicaciones
mito.cmd terminal --profile curso --type powershell
mito.cmd terminal --profile curso --type cmd --new
mito.cmd shell --profile curso --type cmd
mito.cmd run --profile curso --app extras/vscode
mito.cmd run --profile curso --app versions/tomcat9 -- run

:: Accesos
mito.cmd shortcut --profile curso --badge CUR
mito.cmd app-shortcut extras/vscode --profile curso --badge CODE

:: Mantenimiento
mito.cmd doctor
mito.cmd logs
mito.cmd migrate-storage
```

`install --profile` instala y activa en una sola orden. Añade `--help` a cualquier
comando para ver su ayuda completa.

## 20. Datos, copias y traslado

| Ruta | Contenido |
| --- | --- |
| `home/` | Home, AppData, temporales y datos portátiles |
| `home/persist/<bucket>/<app>/` | Persistencia compartida |
| `home/profiles/<profile>/persist/` | Persistencia aislada por profile |
| `core/apps/<bucket>/<app>/` | Instalación base estable |
| `core/profile-apps/<profile>/<bucket>/<app>/` | Copias aisladas por profile |
| `core/buckets/` | Snapshots de catálogos |
| `profiles/` | Definición de cada profile |
| `workspaces/` | Proyectos |
| `pocketools/` | Paquetes de comandos |
| `logs/` | Diagnóstico |
| `config.properties` | Configuración global |

Desactivar un componente o eliminar un profile conserva sus datos. Eliminar una
instalación retira binarios y copias, no la persistencia.

### Copia de seguridad

Para conservar tu trabajo basta con `config.properties`, `profiles/`, `workspaces/`,
`home/` y `pocketools/`. Los componentes se pueden reinstalar; también puedes copiar
la carpeta entera con MITO cerrado.

### Mover o copiar la instancia

MITO puede moverse o copiarse como carpeta. Cierra antes sus aplicaciones. Al
arrancar en otra ruta, lo indica en el log y repara lo que guarda rutas absolutas:

- **Movida** (la ruta anterior ya no existe): reescribe los accesos del escritorio
  creados por MITO.
- **Copiada** (la anterior sigue existiendo): los accesos siguen abriendo el original;
  crea accesos nuevos desde la copia.
- Los copiadores convierten los enlaces de persistencia en carpetas normales. MITO
  aparta esas copias a `core/staging/relocated-persist-*`, sin borrarlas, y vuelve a
  enlazar los datos.
- Los enlaces **Host**, **Data/Cache** y las rutas absolutas guardadas por las
  propias aplicaciones pueden requerir volver a enlazar o corregirse a mano.

Para convertir una instancia antigua a rutas estables, con las aplicaciones
cerradas: `mito.cmd migrate-storage`. Si detecta contenido ambiguo, se detiene sin
borrar nada.

## 21. Compatibilidad del motor y seguridad

El motor admite:

- arquitectura Windows x64;
- descargas y redirecciones HTTP/HTTPS, reanudables cuando hay hash;
- hash MD5, SHA-1, SHA-256, SHA-512; hash ausente, vacío, `null` o `skip` con
  confirmación previa;
- ZIP/nupkg, 7z, RAR, TAR comprimido, MSI (CAB internos), instaladores Inno Setup
  (`innosetup: true`, extraídos con innounp sin ejecutarlos), bundles WiX Burn y
  archivos sueltos;
- `extract_dir`, `extract_to`, `persist`, `env_add_path`, `env_set`, `bin`,
  `shortcuts`, dependencias, `pre_install` e `installer.script` / `installer.file`.

Los archivos se extraen en staging con validación contra traversal, rutas
reservadas, ADS, enlaces y duplicados. El log distingue descarga, extracción,
preparación y publicación.

`pre_install` e `installer.script`/`installer.file` se ejecutan con PowerShell sin
perfil después de extraer y antes de publicar, con helpers equivalentes a los de
Scoop. Es código de confianza del catálogo con tus permisos: **no es un sandbox**.
`post_install` se omite y se indica en Info y en el log. Cualquier otro paso sin
soporte bloquea la instalación y el componente aparece como **Todavía no soportado**.

Los MSI e Inno se extraen como archivos: no se ejecutan sus asistentes, servicios ni
cambios de registro. Por eso algunas herramientas pueden necesitar dependencias del
host (por ejemplo, la cadena MSVC de Rust necesita C++ Build Tools).

**Compatible** significa que el motor entiende el manifiesto, no que MITO haya
auditado o probado cada aplicación. Usa fuentes de confianza y revisa las notas.

MITO sólo escribe fuera de su carpeta cuando tú lo pides: accesos del escritorio,
**Extensiones**, **Protocolos**, **Host** y **Certificados**. Un `pre_install` o la propia aplicación
pueden escribir donde quieran con tus permisos.

## 22. Diagnóstico, logs y envío de errores

### Doctor

```bat
mito.cmd doctor
```

Comprueba runtime, herramientas privadas, profiles, Terminal y dependencias del
servidor MCP sin activarlo. Si una operación falla en la interfaz, pulsa
**Copiar log**.

### Logs locales

MITO registra desde el bootstrap de PowerShell, antes de tener Python, en
`logs\mito.log`, con tres copias rotadas (`.1`, `.2`, `.3`) de hasta 1 MiB. Incluyen
fecha, fase, error, traza y versiones. Si la carpeta no permite escribir, se usa
`%TEMP%\MITO-logs`. `mito.cmd logs` muestra ambas ubicaciones.

Si alguien no puede arrancar MITO, pídele esos archivos.

### Envío de errores a PostHog

Las distribuciones llevan activado el envío de errores al proyecto PostHog de MITO.
Para desactivarlo, `posthog.enabled=false`; el log local sigue funcionando. Para
usar tu propio proyecto:

```properties
posthog.enabled=true
posthog.host=https://eu.i.posthog.com
posthog.api_key=phc_TU_CLAVE_PUBLICA
```

Usa la Project API key, nunca una clave personal.

Se envían tipo, mensaje depurado, funciones/líneas, versión, sistema, operación y,
si existen, componente y fase. Se filtran credenciales, claves, parámetros de URL y
rutas conocidas, pero el filtrado no garantiza detectar cualquier dato sensible.
No se recopilan variables locales ni archivos de usuario.

Si falla la red, el informe espera en `logs\pending` (máximo 100 informes de
128 KiB durante siete días) y se reintenta al arrancar. No hay servicio residente
ni garantía de entrega. `mito.cmd posthog-check` envía una excepción de
diagnóstico y muestra la respuesta HTTP.

## 23. Preguntas frecuentes

**Activé un componente y la consola no lo encuentra.**
Las pestañas abiertas no cambian. Abre una pestaña nueva del profile.

**¿Por qué Maven no tiene botón Abrir?**
Es una herramienta de consola: se usa desde las pestañas. **Abrir** sólo aparece
para componentes con ejecutable lanzable declarado.

**Tengo dos JDK activos, ¿cuál se usa?**
El último en el orden del profile. Para cambiarlo, desactiva y vuelve a activar el
que quieras que gane, o deja activo sólo uno.

**Maven/npm no salen a Internet.**
Esas herramientas no siempre leen `HTTP_PROXY`. Configura el proxy en
`home\.m2\settings.xml` y `home\.npmrc` (y añádelos en la pestaña **Archivos** de la configuración del profile
para compartirlos).

**El componente aparece como «Todavía no soportado».**
Su manifiesto usa un paso que el motor no implementa. Busca otra variante en el
catálogo o agrega la aplicación del host.

**Quiero el mismo entorno que mi compañero.**
Pídele un export (`.mito.zip`) o usa el repositorio de profiles del equipo, e
**Importar**.

**¿Puedo tener MITO en un USB?**
Sí, si la ruta es corta. Los accesos del escritorio y los enlaces Host apuntan a
rutas absolutas: regenera los que necesites en cada equipo.

---

Para detalles internos y límites verificados consulta la
[arquitectura](spec/ARCHITECTURE.md), el [estado de continuidad](spec/CONTINUITY.md)
y la [referencia técnica de uso](spec/USAGE.md).
