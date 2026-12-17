# MITO para IAs: resumen de contexto

Documento de arranque para un agente (o persona) que necesita entender MITO
rápidamente: qué es, cómo está organizado, qué contratos no se pueden romper y
dónde mirar. Es un resumen; la fuente de verdad son [README](../README.md),
[MANUAL](../MANUAL.md), [ARCHITECTURE](ARCHITECTURE.md), [CONTINUITY](CONTINUITY.md)
y las reglas de desarrollo de [AGENTS.md](../AGENTS.md). Si algo aquí contradice
esos documentos, mandan ellos.

## 1. Qué es

**MITO = My Integrated Terminal Orchestrator.** Un entorno de desarrollo Windows x64
completo y portátil dentro de una carpeta:

- Instala herramientas, runtimes y aplicaciones a partir de **manifiestos Scoop**,
  pero con **motor Python propio** (nunca usa ni instala Scoop).
- Agrupa componentes en **profiles** (p. ej. Java 11 + Maven para un proyecto,
  Java 25 + Node para otro). Cada pestaña de terminal o app lanzada carga
  exactamente el entorno del profile.
- Todo es privado: CPython, Pillow, Textual, 7-Zip, innounp y Windows Terminal vienen
  del bootstrap con hashes fijados. HOME, USERPROFILE, APPDATA, LOCALAPPDATA, TEMP…
  apuntan a `home/` dentro de la instancia.
- Gestor TUI (Textual) dentro de Windows Terminal privado, CLI equivalente y servidor
  MCP local opcional para que un agente lo maneje.

Una instancia = una carpeta = un home. Otro home significa extraer MITO en otra ruta.
La raíz debe tener ≤ 32 caracteres si Windows no tiene rutas largas activadas.

## 2. Estructura de la instancia

```
mito.cmd                 Entrada de consola (bootstrap PowerShell → Python privado)
config.properties        Configuración global de la instancia (NO versionada)
profiles/<name>.json     Un archivo por profile
workspaces/<ws>/         Directorio de trabajo de cada profile (ignorado en Git)
home/                    Home portátil único (AppData, .m2, .gitconfig, persist…)
  persist/<bucket>/<app>/              Datos persistentes compartidos
  profiles/<profile>/persist/...       Datos persistentes aislados por profile
pocketools/<nombre>/     Paquetes de comandos compartidos (en PATH de todos los profiles)
import/                  *.mito.zip / *.mito.json que se ofrecen al abrir el gestor
update/                  ZIP de release para actualización offline
logs/mito.log(.1-.3)     Log JSON por línea, rotado a 1 MiB
core/
  app/mito/              Código Python (paquete `mito`)
  tests/                 Suite unittest
  assets/branding/       Logo, ICO multirresolución, originales
  bootstrap.ps1/.py      Preparación del runtime privado
  bootstrap.lock.json    URLs + SHA-256 fijados de Python, wheels y herramientas
  tools/                 Runtimes privados (python, 7zip, innounp, terminal…)
  buckets/               Snapshots de catálogos Scoop (manifiestos)
  apps/<bucket>/<app>/   Payload instalado (ruta estable) + .mito.json
  profile-apps/<profile>/<bucket>/<app>/  Copias aisladas por profile
  cache/downloads/       Caché persistente de descargas
  staging/               Zona temporal de publicación/rollback
  state/                 Registros JSON de la instancia (accesos, trust, host apps…)
  commands/              Shims de `bin` añadidos al PATH de los hijos
```

Nada de `home/`, `workspaces/`, `profiles/`, `core/apps`, `core/state`, runtimes,
descargas ni `config.properties` entra en Git ni en las releases.

## 3. Modelo de datos

**Componente** = `bucket/app`. Tiene **una sola versión instalada**, en ruta estable
`core/apps/<bucket>/<app>`. Versión y huella del manifiesto viven sólo en
`.mito.json` (que guarda el manifiesto efectivo completo). Actualizar sustituye en
la misma ruta. No hay versiones paralelas del mismo componente; componentes
distintos (p. ej. `java/temurin11-jdk` y `java/temurin21-jdk`) sí coexisten.

**Profile** (`profiles/<name>.json`, nombre = nombre del archivo):

```json
{
  "workspace": "proyecto",
  "apps": ["main/git", "java/temurin21-jdk", "main/maven"],
  "env": {"MAVEN_OPTS": "-Xmx1g"},
  "files": [{"root": "home", "path": ".m2/settings.xml", "sanitize": true}],
  "trust": ["https://repo.organizacion.example"]
}
```

- `apps` es la lista ordenada de componentes activos (activar ≠ instalar).
- `env` son literales; sólo se expanden `%MITO_ROOT%`, `%MITO_WORKSPACE%`,
  `%MITO_PROFILE%`, `%HOME%`, `%USERPROFILE%`, `%APPDATA%`, `%LOCALAPPDATA%`,
  `%TEMP%`, `%TMP%`.
- No hay campo schema; los formatos antiguos sólo se convierten con `migrate-storage`.

**Construcción del entorno** (en cada pestaña/lanzamiento, nunca en caliente):
variables de home → `env_set` de componentes en orden de activación → `env.*`
globales de `config.properties` → `env` del profile. PATH conserva el orden de
activación; no se detectan conflictos entre runtimes. PATH, MITO_* y las variables
de home están reservadas. Las JVM reciben `JAVA_TOOL_OPTIONS` con
`-Duser.home=<home>` y `-Djavax.net.ssl.trustStoreType=Windows-ROOT` delante.

**Aislamiento** (regla genérica, sin excepciones por nombre): si el manifiesto
declara `persist` **y** `shortcuts`, cada profile usa una copia de binarios en
`core/profile-apps/...` y persistencia en `home/profiles/<profile>/persist/...`.
Si no, binarios y datos se comparten. Persist usa junctions (directorios) y
hardlinks (archivos), reconstruidos antes de activar.

## 4. Flujo de instalación

1. Resolver el manifiesto desde el snapshot del bucket y sus dependencias.
2. Clasificar compatibilidad sólo con campos del manifiesto; pasos no soportados
   bloquean la instalación (no se inventan adaptadores).
3. Confirmar en un solo paso las descargas sin hash (incluidas dependencias).
4. Descargar fuera del lock a la caché (reanudable con Range, verificación MD5,
   SHA-1, SHA-256, SHA-512; hash ausente/vacío/null/`skip` = sin verificación).
   HTTP y HTTPS admitidos; si TLS falla se reintenta sin verificar y se registra.
5. Bajo lock: extraer en staging (ZIP/7z/RAR/TAR, MSI por API read-only,
   `innosetup: true` con innounp sólo `{app}`, bundles WiX Burn), aplicar
   `extract_dir/extract_to`.
6. Ejecutar `pre_install`, después `installer.script` o `installer.file`
   (PowerShell sin perfil, con helpers genéricos). `post_install` se omite y se avisa.
7. Validar `bin`/`shortcuts`, publicar en ruta estable, regenerar shims, copias
   por profile y menú del Terminal. Rollback si falla antes de la limpieza.

Nunca se ejecutan instaladores EXE/MSI, ni código Python de los catálogos.
Los scripts del catálogo son código de confianza, no un sandbox.

## 5. Interfaz

- **Inicio**: inventario instalado con checkbox de activación por profile, botones
  Abrir / Acceso directo / Info / Extensiones / Protocolos / En host, versión
  (retener/liberar) y actualización.
- **Catálogo**: búsqueda con ranking y filtros por bucket; instalar no activa.
- **Gestionar profile**: crear, eliminar (nunca el último; conserva home y
  workspace), configuración (`env`), Archivos, Certificados, Exportar/Importar,
  Repositorio de profiles.
- **Configuración global**: edita `config.properties` (proxy, idioma, buckets,
  `terminal.defaultShell`, `mcp.jobs.monitor`, `posthog.enabled`, `env.*`…).
- Windows Terminal privado: una ventana por instancia, maximizada; menú con
  MITO, PowerShell(profile) y CMD(profile). Las consolas se abren como pestañas.
- 24 idiomas oficiales de la UE (claves = plantillas en español).

## 6. Integraciones con el host (siempre explícitas)

| Función | Qué hace | Dónde queda |
| --- | --- | --- |
| Acceso directo de app | `.lnk` en el escritorio «profile - bucket-app» que lanza `mito run` | `core/state/application-shortcuts` |
| Acceso a MITO | Único acceso automático, en la primera ejecución | `core/state/mito-shortcuts` |
| Apps del host | Referencia a un .exe externo que se abre con el entorno MITO | `core/state/host-applications.json` |
| Host data/cache | Junctions de home/AppData de MITO → AppData real | `core/state/host-data-links.json` |
| En host | Junctions inversas AppData real → home de MITO (sólo datos) | `core/state/host-exposed-links.json` |
| Abrir con | ProgID `MITO.<hash>` en HKCU, nunca cambia el predeterminado | `core/state/open-with.json` |
| Protocolos | Reclama un esquema URL en HKCU sólo mientras el diálogo está abierto | temporal |
| Certificados | `certutil -user` raíces autofirmadas de sitios declarados, tras confirmar | `core/state/trust.json` |

No se modifica el PATH global ni se registran programas.

## 7. CLI (`mito.cmd <comando>`)

`ui`, `start`, `bootstrap`, `doctor`, `installed`, `logs`, `search [q] [--compatible]`,
`bucket import <nombre> <origen>`, `bucket refresh [nombre]`,
`install <bucket/app> [--profile]`, `activate|deactivate <id> --profile P`,
`profile create|duplicate|delete|list|show|export|import`, `trust check|install --profile P`,
`shell|terminal --profile P --type cmd|powershell`,
`run --profile P --app bucket/app [--bin X|--shortcut X] [--coupled] -- args`,
`host-run`, `pocketool-run`, `app-shortcut`, `shortcut`, `migrate-storage`,
`release [mayor|minor|hotfix] [--local] [--output]`.

## 8. MCP local

Se activa desde el botón MCP del gestor (arranca desactivado en cada sesión).
Streamable HTTP en 127.0.0.1 sin autenticación ni CORS; vive en una pestaña MITO
MCP y muere con el gestor (Job Object). Herramientas principales: `profile_get/
create/configure/delete/activate/deactivate`, `catalog_search/get/refresh`,
`component_plan/install/update/remove`, `configuration_get/set`, `pocketool_update`,
`command_start`, `job_get/output/cancel`. Las mutaciones devuelven trabajos;
aprobar descargas sin hash sólo es posible en la UI, nunca por MCP.

## 9. Módulos clave (`core/app/mito`)

| Área | Módulos |
| --- | --- |
| Arranque | `bootstrap.ps1/.py`, `startup.py`, `path_limit.py`, `diagnostics.py`, `error_tracking.py` |
| Almacenamiento | `storage.py` (rutas confinadas, JSON atómico, lock), `relocation.py`, `storage_migration.py` |
| Red y descargas | `network.py`, `transfer.py`, `download_cache.py`, `download_queue.py`, `trust.py` |
| Catálogo | `catalog.py`, `search.py`, `versions.py`, `bucket_resources.py` |
| Extracción | `archives.py`, `msi.py`, `inno.py`, `burn.py`, `hooks.py` |
| Motor | `engine.py` (plan, instalación, entorno, lanzamiento), `components.py`, `isolation.py`, `persistence.py`, `processes.py` |
| Profiles | `profile_transfer.py`, `profile_files.py`, `profile_repository.py`, `bundled_imports.py` |
| Host | `shortcuts.py`, `icons.py`, `host_apps.py`, `host_data.py`, `host_exposure.py`, `open_with.py`, `protocols.py` |
| Terminal | `terminal.py`, `terminal_branding.py`, `terminal_identity.py` |
| Pocketools | `pocketools.py`, `pocketool_authoring.py`, `pocketool_execution.py`, `pocketool_git.py` |
| UI | `ui.py` y `*_ui.py`, `i18n.py`, `locales/*.json` |
| MCP | `mcp_service.py`, `mcp_server.py`, `mcp_tools.py`, `jobs.py` |
| Releases | `release.py`, `publish.py`, `self_update.py`, `update_checks.py` |

## 10. Reglas para quien desarrolla (resumen de AGENTS.md)

- **Sin excepciones por producto**: nada de adaptadores, listas o políticas por
  bucket/app. Se mejoran capacidades genéricas del manifiesto; lo que falte se marca
  no soportado.
- No añadir sincronización en caliente, watchers, servicios ni procesos auxiliares
  sin necesidad. El entorno se reconstruye al abrir pestañas.
- Instalar y activar son operaciones distintas; profiles activan componentes, nunca
  versiones; no hay radio buttons ni exclusiones por familia.
- No generar accesos ni enlaces salvo por acción explícita (única excepción: el
  acceso «MITO» de la primera ejecución).
- Nunca borrar datos del host; eliminar un profile conserva home, workspace y
  componentes.
- Código y documentación públicos no nombran organizaciones, hosts ni URLs internas:
  usar `organizacion.example`. Lo interno va en rutas ignoradas.
- No hacer commit, push ni releases sin petición explícita.
- **Validación interactiva**: no lanzar tests ni `doctor` automáticamente; indicar
  el comando al usuario y esperar su resultado. Referencias:
  `core\tools\python\python.exe -B -I -m unittest discover -s core\tests -v` y
  `mito.cmd doctor`. Preferir la prueba concreta del cambio.
- Antes de cambiar contratos, leer README, ARCHITECTURE y CONTINUITY; documentar
  límites reales en CONTINUITY.

## 11. Límites conocidos

- No es un sandbox: hooks y apps corren con permisos del usuario y pueden escribir
  fuera del home.
- `Compatible` significa que el motor entiende la instalación, no que la app
  funcione sin dependencias del host.
- MSI/Inno/Burn se extraen sin ejecutar registro, servicios ni acciones
  personalizadas.
- El proxy configurado se pasa como `http_proxy`/`https_proxy` a los hijos; las apps
  que no leen esas variables usan su propia configuración (normalmente la de Windows).
- Sin autenticación HTTP 407 propia; NTLM/Negotiate sólo en el bootstrap PowerShell.
