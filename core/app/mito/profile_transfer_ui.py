from .i18n import tr
import json
import subprocess
from textual import work
from .localized_ui import ModalScreen
from textual.containers import VerticalScroll
from textual.widgets import Button, Checkbox, Input, Static


def choose_export_file(initial_directory):
    script = r"""
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Title = 'MITO - Importar profile'
$dialog.Filter = 'Profiles MITO (*.mito.json;*.json;*.zip)|*.mito.json;*.json;*.zip|Todos los archivos (*.*)|*.*'
$dialog.InitialDirectory = [Console]::In.ReadToEnd()
$dialog.CheckFileExists = $true
$dialog.Multiselect = $false
try {
    if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        ConvertTo-Json -InputObject $dialog.FileName -Compress
    }
} finally { $dialog.Dispose() }
"""
    from .native_ui import localize_script
    script = localize_script(script, 'MITO - Importar profile',
        'Profiles MITO (*.mito.json;*.json;*.zip)|*.mito.json;*.json;*.zip|Todos los archivos (*.*)|*.*')
    result = subprocess.run(['powershell.exe', '-NoLogo', '-NoProfile', '-STA', '-Command', script],
                            input=str(initial_directory), capture_output=True, text=True, encoding='utf-8',
                            check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return json.loads(result.stdout) if result.stdout.strip() else None


class TransferPathDialog(ModalScreen):
    BINDINGS = [('escape', 'cancel', 'Cancelar')]
    DEFAULT_CSS = """
    TransferPathDialog { align: center middle; background: #00000088; }
    #transfer-path { width: 86; height: auto; max-height: 85%; padding: 1 2; border: round $mito-accent; background: $mito-surface; }
    #transfer-path Input, #transfer-path Button { margin-top: 1; width: 100%; }
    #transfer-path .export-component { height: 1; border: none; padding: 0; margin: 0; background: transparent; }
    """

    def __init__(self, root, profile=None, archive=False, components=(), summary=None):
        """components: [(instalación, bucket/app, activo)] del inventario al exportar.
        Los activos viajan siempre; los inactivos se pueden marcar para incluirlos.
        summary (informativo): {'env': {nombre: valor exportado}, 'trust': [url],
        'files': [(etiqueta, sanitizar)], 'setup': [{'name', 'command'}]}."""
        super().__init__()
        self.root, self.profile, self.archive = root, profile, archive
        self.summary = summary or {}
        self.components = list(components)
        self.inactive = [(installation, key) for installation, key, active in self.components if not active]

    def compose(self):
        with VerticalScroll(id='transfer-path'):
            yield Static(tr('EXPORTAR PROFILE') if self.profile else tr('IMPORTAR PROFILE'))
            if self.archive:
                yield Static(tr('Componentes activos, variables del profile y archivos de la tabla. Las variables con nombre de credencial viajan como XXX; en los archivos, sólo los marcados «Sanitizar». Sin sesiones.'))
            elif self.profile:
                yield Static(tr('Componentes activos y variables del profile; las de nombre de credencial viajan como XXX. Sin sesiones ni datos de aplicaciones.'))
            else:
                yield Static(tr('Componentes, variables y archivos que incluya el profile; los revisarás antes de instalar.'))
            if self.profile and self.components:
                yield Static(tr('Componentes que se exportarán:'))
                for installation, key, active in self.components:
                    if active:
                        yield Checkbox(key, value=True, disabled=True, classes='export-component')
                for index, (installation, key) in enumerate(self.inactive):
                    yield Checkbox(key, value=False, id=f'export-inactive-{index}', classes='export-component')
                if self.inactive:
                    yield Static(tr('Los desactivados que marques se instalarán sin activar en el profile importado.'))
            if self.profile:
                # Informativo: tal como viajará en el archivo.
                env = self.summary.get('env') or {}
                trust = self.summary.get('trust') or []
                files = self.summary.get('files') or []
                setup = self.summary.get('setup') or []
                if env:
                    yield Static(tr('Variables que se exportarán:'))
                    yield Static('\n'.join(f'  {key}={value}' for key, value in env.items()), markup=False)
                if trust:
                    yield Static(tr('Sitios de confianza que se exportarán:'))
                    yield Static('\n'.join(f'  {url}' for url in trust), markup=False)
                if files:
                    yield Static(tr('Archivos de configuración que se exportarán:'))
                    yield Static('\n'.join(f'  {label}' + (f' · {tr("sanitizado")}' if sanitize else '')
                                           for label, sanitize in files), markup=False)
                if setup:
                    yield Static(tr('Comandos de preparación que se exportarán (al importar se preguntará antes de ejecutarlos):'))
                    yield Static('\n'.join(f'  {index}. {step["name"]}' for index, step in enumerate(setup, 1)), markup=False)
                if not (env or trust or files or setup):
                    yield Static(tr('Sin variables, sitios de confianza ni archivos de configuración.'))
                yield Static(tr('Las variables globales de config.properties no se exportan.'))
            extension = '.mito.zip' if self.archive else '.mito.json'
            value = str(self.root/'exports'/f'{self.profile}{extension}') if self.profile else ''
            yield Input(value=value, placeholder=tr('Ruta del archivo'), id='transfer-file')
            if not self.profile:
                yield Button(tr('Examinar…'), id='transfer-browse')
                yield Input(placeholder=tr('Nombre del nuevo profile'), id='transfer-name')
                yield Static(tr('Se revisarán las versiones disponibles en tus catálogos antes de instalar.'))
            yield Static('', id='transfer-error', markup=False)
            yield Button(tr('Exportar') if self.profile else tr('Revisar importación'), id='transfer-accept', variant='primary')
            yield Button(tr('Cancelar'), id='transfer-cancel')

    def on_mount(self):
        if not self.profile:
            self.browse()

    def browse(self):
        self.query_one('#transfer-browse', Button).disabled = True
        self.choose_file()

    @work(thread=True, exclusive=True, group='file-picker', exit_on_error=False)
    def choose_file(self):
        app = self.app
        try:
            path = choose_export_file(self.root)
            error = ''
        except (OSError, ValueError, subprocess.SubprocessError):
            path, error = None, tr('No se pudo abrir el selector. Puedes escribir la ruta o reintentar.')
        app.call_from_thread(self.file_selected, path, error)

    def file_selected(self, path, error):
        if not self.is_mounted:
            return
        self.query_one('#transfer-browse', Button).disabled = False
        self.query_one('#transfer-error', Static).update(error)
        if path:
            self.query_one('#transfer-file', Input).value = path
            self.query_one('#transfer-name', Input).focus()

    def action_cancel(self):
        self.dismiss(None)

    def on_button_pressed(self, event):
        event.stop()
        if event.button.id == 'transfer-browse':
            self.browse()
            return
        if event.button.id == 'transfer-cancel':
            self.action_cancel()
            return
        path = self.query_one('#transfer-file', Input).value.strip().strip('"')
        if not path:
            self.query_one('#transfer-error', Static).update(tr('Indica una ruta de archivo.'))
            return
        name = self.query_one('#transfer-name', Input).value.strip() if not self.profile else self.profile
        if not name:
            self.query_one('#transfer-error', Static).update(tr('Indica el nombre del nuevo profile.'))
            return
        if self.profile:
            from pathlib import Path
            overwrite = Path(path).expanduser().exists()
            if overwrite and getattr(self, 'confirmed_overwrite', None) != path:
                # Primera pulsación: avisar y pedir una segunda, explícita, para sustituirlo.
                self.confirmed_overwrite = path
                self.query_one('#transfer-error', Static).update(
                    tr('Ya existe {p1}. Pulsa Sobrescribir para reemplazarlo.', p1=path))
                accept = self.query_one('#transfer-accept', Button)
                accept.label, accept.variant = tr('Sobrescribir'), 'warning'
                return
            included = [installation for index, (installation, _) in enumerate(self.inactive)
                        if self.query_one(f'#export-inactive-{index}', Checkbox).value]
            self.dismiss((path, name, included, overwrite))
            return
        self.dismiss((path, name))

    def on_input_changed(self, event):
        # Otra ruta: la confirmación de sobrescribir ya no vale.
        if event.input.id == 'transfer-file' and self.profile and getattr(self, 'confirmed_overwrite', None):
            self.confirmed_overwrite = None
            self.query_one('#transfer-error', Static).update('')
            accept = self.query_one('#transfer-accept', Button)
            accept.label, accept.variant = tr('Exportar'), 'primary'


class BundledImportsDialog(ModalScreen[bool]):
    """Profiles incluidos en import/: True importa (con la revisión habitual), False no."""
    BINDINGS = [('escape', 'cancel', 'Cancelar')]
    DEFAULT_CSS = """
    BundledImportsDialog { align: center middle; background: #00000088; }
    #bundled-imports { width: 76; height: auto; max-height: 85%; padding: 1 2; border: round $mito-accent; background: $mito-surface; }
    #bundled-imports Static { height: auto; margin-bottom: 1; }
    #bundled-imports Button { width: 100%; margin-top: 1; }
    """

    def __init__(self, names):
        super().__init__()
        self.names = list(names)

    def compose(self):
        with VerticalScroll(id='bundled-imports'):
            yield Static(tr('PROFILES INCLUIDOS'))
            yield Static(tr('Este MITO incluye profiles para instalar: {p1}.', p1=', '.join(self.names)), markup=False)
            yield Static(tr('Antes de descargar nada verás sus componentes, variables, archivos y sitios de confianza.'))
            yield Button(tr('Importar'), id='bundled-import', variant='primary')
            yield Button(tr('Ahora no'), id='bundled-later')

    def on_mount(self):
        self.query_one('#bundled-import', Button).focus()

    def action_cancel(self):
        self.dismiss(False)

    def on_button_pressed(self, event):
        event.stop()
        self.dismiss(event.button.id == 'bundled-import')


class ImportReviewDialog(ModalScreen):
    """Dismiss: False cancela; True sin archivos; con archivos, destinos a sobrescribir."""
    BINDINGS = [('escape', 'cancel', 'Cancelar')]
    DEFAULT_CSS = """
    ImportReviewDialog { align: center middle; background: #00000088; }
    #import-review { width: 90; height: auto; max-height: 85%; padding: 1 2; border: round $mito-accent; background: $mito-surface; }
    #import-review Static { height: auto; margin-bottom: 1; }
    #import-review Checkbox { margin-bottom: 1; }
    #import-review Button { width: 100%; margin-top: 1; }
    """

    def __init__(self, name, records, installed, items=(), env=(), trust=(), root=None, inactive=()):
        super().__init__()
        self.profile_name, self.records, self.installed = name, records, installed
        self.items = list(items)
        self.env = list(env)
        self.trust, self.root = list(trust), root
        self.inactive = set(inactive)

    def compose(self):
        with VerticalScroll(id='import-review'):
            yield Static(tr('IMPORTAR EN {p1}', p1=(self.profile_name)), markup=False)
            yield Static(tr('Componentes y dependencias que quedarán activos:') if not self.inactive
                         else tr('Componentes y dependencias; los marcados «sin activar» se instalan pero no se activan:'))
            for key, record in self.records.items():
                previous = self.installed.get(key)
                state = tr('Instalar') if previous is None else tr('Ya instalado')
                if previous and previous['manifest_sha256'] != record['manifest_sha256']:
                    state = tr('Sustituir {p1} en todos los profiles que lo usan', p1=(previous['version']))
                version = record['version'] + (f' ({tr("retenida")})' if record.get('pinned') else '')
                if record['key'] in self.inactive:
                    state += ' · ' + tr('sin activar')
                yield Static(f'{record["key"]} · {version} · {state}', markup=False)
            if not self.records:
                yield Static(tr('Se creará un profile vacío.'))
            if self.items:
                yield Static(tr('Archivos de configuración:'))
                states = {'new': tr('Nuevo'), 'same': tr('Idéntico, se omite'),
                          'different': tr('Ya existe con otro contenido; se conserva salvo que marques Sobrescribir')}
                for index, item in enumerate(self.items):
                    state = tr('Propio del nuevo profile') if item['own'] else states[item['state']]
                    yield Static(f'{item["target"]} · {state}', markup=False)
                    if not item['own'] and item['state'] == 'different':
                        yield Checkbox(tr('Sobrescribir'), id=f'import-overwrite-{index}')
            if self.env:
                yield Static(tr('Variables del profile (tus variables globales se aplican por debajo):'))
                notes = {'secret': tr('credencial: pon tu valor en Gestionar profile → Configuración'),
                         'local': tr('ruta local del equipo de origen: revísala')}
                for key, value, state in self.env:
                    yield Static(f'{key}={value}' + (f' · {notes[state]}' if state else ''), markup=False)
            elif self.items:
                yield Static(tr('Sin variables del origen. Se aplicarán tus variables globales locales.'))
            else:
                yield Static(tr('Sin datos ni variables del origen. Se aplicarán tus variables globales locales.'))
            if self.trust:
                yield Static(tr('Sitios de confianza ({p1}). Compruébalos antes de instalar: si tu equipo no reconoce su CA, las descargas fallarán.', p1=len(self.trust)))
                yield Static('\n'.join(self.trust), markup=False)
                yield Button(tr('Comprobar certificados…'), id='import-trust', variant='warning', disabled=self.root is None)
            yield Button(tr('Cancelar'), id='import-cancel')
            yield Button(tr('Instalar y crear profile'), id='import-confirm', variant='primary')

    def on_mount(self):
        self.query_one('#import-cancel', Button).focus()

    def action_cancel(self):
        self.dismiss(False)

    def on_button_pressed(self, event):
        event.stop()
        if event.button.id == 'import-trust':
            from .trust_ui import TrustDialog
            self.app.push_screen(TrustDialog(self.root, self.trust, title=self.profile_name))
        elif event.button.id != 'import-confirm':
            self.dismiss(False)
        elif not self.items:
            self.dismiss(True)
        else:
            # Archivo a archivo: sólo los marcados se sobrescriben.
            self.dismiss([str(item['target']) for index, item in enumerate(self.items)
                          if self.query(f'#import-overwrite-{index}') and self.query_one(f'#import-overwrite-{index}', Checkbox).value])
