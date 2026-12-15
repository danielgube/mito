from .i18n import tr
import json
import subprocess
from textual import work
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Checkbox, Input, Static
from .dialog_header import DialogHeader
from .localized_ui import ModalScreen
from .storage import YitoError


def choose_path(initial_directory, folder):
    if folder:
        script = r"""
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = 'MITO - Carpeta de configuración'
$dialog.ShowNewFolderButton = $false
$dialog.SelectedPath = [Console]::In.ReadToEnd()
try {
    if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        ConvertTo-Json -InputObject $dialog.SelectedPath -Compress
    }
} finally { $dialog.Dispose() }
"""
        labels = ('MITO - Carpeta de configuración',)
    else:
        script = r"""
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Title = 'MITO - Archivo de configuración'
$dialog.InitialDirectory = [Console]::In.ReadToEnd()
$dialog.CheckFileExists = $true
$dialog.Multiselect = $false
try {
    if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        ConvertTo-Json -InputObject $dialog.FileName -Compress
    }
} finally { $dialog.Dispose() }
"""
        labels = ('MITO - Archivo de configuración',)
    from .native_ui import localize_script
    script = localize_script(script, *labels)
    result = subprocess.run(['powershell.exe', '-NoLogo', '-NoProfile', '-STA', '-Command', script],
                            input=str(initial_directory), capture_output=True, text=True, encoding='utf-8',
                            check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return json.loads(result.stdout) if result.stdout.strip() else None


def human_size(value):
    if value is None:
        return tr('no existe')
    if value < 1024:
        return f'{value} B'
    if value < 1024 * 1024:
        return f'{value / 1024:.1f} KiB'
    return f'{value / 1024 / 1024:.1f} MiB'


def credentials_text(count):
    return tr('{p1} credenciales', p1=count) if count else ''


def open_path(path):
    """Abre un archivo con su aplicación predeterminada o una carpeta en el Explorador."""
    import os
    os.startfile(str(path))


class FileRow(Horizontal):
    def __init__(self, entry, size, found=0, components=(), target=None):
        super().__init__(classes='file-row')
        # `size` es una propiedad de sólo lectura de todo Widget de Textual: asignarla
        # cerraba MITO al abrir el diálogo con filas.
        self.entry, self.size_text, self.found = entry, size, found
        self.target = target
        # Componentes a los que se puede asociar; el actual se conserva aunque no esté activo.
        self.components = list(dict.fromkeys([*components, *([entry['app']] if entry.get('app') else [])]))

    def compose(self):
        from textual.widgets import Select
        from .profile_files import label
        yield Static(label(self.entry), classes='file-label', markup=False)
        yield Static(credentials_text(self.found), classes='file-credentials', markup=False)
        yield Static(self.size_text, classes='file-size', markup=False)
        persist = self.entry['root'] == 'persist'
        select = Select([(key, key) for key in self.components], prompt=tr('Componente'), allow_blank=not persist,
                        classes='file-component', disabled=persist)
        if self.entry.get('app'):
            select.value = self.entry['app']
        select.tooltip = (tr('Su ruta está en el persist de este componente.') if persist else
                          tr('Componente al que pertenece esta configuración: aparece en su Info.'))
        yield select
        checkbox = Checkbox(tr('Sanitizar'), value=bool(self.entry.get('sanitize')), classes='file-sanitize')
        checkbox.tooltip = tr('Al exportar, sustituye usuarios, contraseñas y tokens por XXX. El archivo del profile no cambia.')
        yield checkbox
        opener = Button(tr('Abrir'), classes='file-open', disabled=self.target is None or not self.target.exists())
        opener.tooltip = tr('Abre el archivo con su aplicación o la carpeta en el Explorador.')
        yield opener
        yield Button(tr('Quitar'), classes='file-remove', variant='error')

    def current(self):
        from textual.widgets import Select
        entry = {key: value for key, value in self.entry.items() if key not in ('sanitize', 'app')}
        if self.entry['root'] == 'persist':
            entry['app'] = self.entry['app']
        else:
            value = self.query_one('.file-component', Select).value
            if isinstance(value, str) and value:
                entry['app'] = value
        if self.query_one('.file-sanitize', Checkbox).value:
            entry['sanitize'] = True
        return entry


class DetectFilesDialog(ModalScreen):
    """Configuraciones habituales encontradas; dismiss con las entradas marcadas o None."""
    BINDINGS = [('escape', 'cancel', 'Cerrar')]
    DEFAULT_CSS = """
    DetectFilesDialog { align: center middle; background: #00000088; }
    #detect-files-dialog { width: 95%; max-width: 130; height: auto; max-height: 90%; padding: 1 2; border: round $mito-accent; background: $mito-surface; }
    #detect-files-dialog > Static { height: auto; margin-bottom: 1; }
    #detect-files-rows { height: auto; max-height: 24; }
    .detect-row { height: 3; align-vertical: middle; }
    .detect-row Checkbox { width: 1fr; }
    .detect-row .detect-sanitize { width: 18; }
    #detect-files-actions { height: auto; align-horizontal: right; margin-top: 1; }
    #detect-files-actions Button { margin-left: 1; }
    """

    def __init__(self, found):
        super().__init__()
        self.found = list(found)

    def compose(self):
        from .profile_files import label
        with Vertical(id='detect-files-dialog'):
            yield DialogHeader(tr('DETECTAR CONFIGURACIONES'), 'detect-files-close')
            if self.found:
                yield Static(tr('Archivos habituales de herramientas de desarrollo encontrados en home y en el workspace. Marca los que deben viajar con el profile.'))
            else:
                yield Static(tr('No se ha encontrado ninguna configuración habitual nueva en home ni en el workspace.'))
            with VerticalScroll(id='detect-files-rows'):
                for index, (tool, entry, length, found) in enumerate(self.found):
                    text = f'{tool} · {label(entry)} · {human_size(length)}'
                    if found:
                        text += ' · ' + credentials_text(found)
                    if entry.get('app') and entry['root'] != 'persist':
                        text += ' · ' + entry['app']
                    with Horizontal(classes='detect-row'):
                        yield Checkbox(text, value=True, id=f'detect-add-{index}')
                        yield Checkbox(tr('Sanitizar'), value=bool(entry.get('sanitize')), id=f'detect-sanitize-{index}', classes='detect-sanitize')
            with Horizontal(id='detect-files-actions'):
                yield Button(tr('Cancelar'), id='detect-files-cancel')
                yield Button(tr('Añadir'), id='detect-files-add', variant='primary', disabled=not self.found)

    def action_cancel(self):
        self.dismiss(None)

    def on_button_pressed(self, event):
        event.stop()
        if event.button.id != 'detect-files-add':
            self.dismiss(None)
            return
        chosen = []
        for index, (_, entry, _, _) in enumerate(self.found):
            if not self.query_one(f'#detect-add-{index}', Checkbox).value:
                continue
            entry = {key: value for key, value in entry.items() if key != 'sanitize'}
            if self.query_one(f'#detect-sanitize-{index}', Checkbox).value:
                entry['sanitize'] = True
            chosen.append(entry)
        self.dismiss(chosen)


class FilesPane(Vertical):
    """Pestaña Archivos de la configuración del profile: tabla manual de archivos de
    configuración que viajan al exportar. Quitar una fila nunca borra el archivo.
    current() devuelve la tabla; guardar lo hace el diálogo que la contiene."""
    DEFAULT_CSS = """
    FilesPane { height: 1fr; }
    #profile-files-context { height: auto; margin-bottom: 1; }
    #profile-files-rows { height: 1fr; min-height: 3; }
    .file-row { height: 3; align-vertical: middle; }
    .file-label { width: 1fr; height: 3; content-align: left middle; }
    .file-size { width: 14; height: 3; content-align: right middle; margin: 0 1; }
    .file-credentials { width: 18; height: 3; content-align: right middle; color: #FFD166; }
    .file-sanitize { width: 16; }
    .file-component { width: 28; }
    .file-open { width: 9; min-width: 9; }
    .file-remove { width: 10; min-width: 10; }
    #profile-files-add-row { height: 3; margin-top: 1; }
    #profile-files-path { width: 1fr; margin: 0 1 0 0; }
    #profile-files-add-row Button { width: auto; min-width: 10; margin: 0 1 0 0; }
    #profile-files-add-row #profile-files-detect { margin: 0 2 0 0; }
    #profile-files-error { height: auto; color: #ff7070; margin-top: 1; }
    """

    def __init__(self, engine, profile, data=None):
        super().__init__(id='profile-files-pane')
        from .profile_files import entries
        self.engine, self.profile = engine, profile
        self.data = data if data is not None else engine.profile(profile)
        # Un componente activo aún sin instalar no debe impedir abrir la configuración:
        # sus archivos de persist mostrarán «?» hasta que se instale.
        installed = engine.installed()
        self.locks = {app: installed[app] for app in self.data['apps'] if app in installed}
        self.initial = entries(self.data.get('files', []))

    def size_text(self, entry):
        from .profile_files import size
        try:
            return human_size(size(self.engine, self.profile, self.data, self.locks, entry))
        except (OSError, YitoError):
            return '?'

    def found(self, entry):
        from .profile_files import credentials
        try:
            return credentials(self.engine, self.profile, self.data, self.locks, entry)
        except (OSError, YitoError):
            return 0

    def target(self, entry):
        from .profile_files import base_of, join
        try:
            return join(base_of(self.engine, self.profile, self.data, self.locks, entry), entry['path'])
        except (OSError, YitoError):
            return None

    def row(self, entry):
        components = [lock['key'] for lock in self.locks.values()]
        return FileRow(entry, self.size_text(entry), self.found(entry), components, self.target(entry))

    def compose(self):
        yield Static(tr('Profile: {p1} · Archivos y carpetas que viajan tal cual al exportar. Sólo configuración: máximo 2 MiB y 1000 archivos.', p1=(self.profile)),
                     id='profile-files-context', markup=False)
        with VerticalScroll(id='profile-files-rows'):
            for entry in self.initial:
                yield self.row(entry)
        with Horizontal(id='profile-files-add-row'):
            yield Button(tr('Detectar…'), id='profile-files-detect', variant='primary')
            yield Input(placeholder=tr('Ruta de un archivo o carpeta'), id='profile-files-path')
            yield Button(tr('Archivo…'), id='profile-files-browse-file')
            yield Button(tr('Carpeta…'), id='profile-files-browse-folder')
            yield Button(tr('Añadir'), id='profile-files-add')
        yield Static('', id='profile-files-error', markup=False)

    def current(self):
        return [row.current() for row in self.query(FileRow)]

    def detect(self):
        from .profile_files import detect
        error = self.query_one('#profile-files-error', Static)
        try:
            found = detect(self.engine, self.profile)
        except (OSError, ValueError, YitoError) as exc:
            error.update(str(exc))
            return
        from .profile_files import owner
        present = {(entry['root'], owner(entry), entry['path'].casefold()) for entry in self.current()}
        found = [item for item in found if (item[1]['root'], None, item[1]['path'].casefold()) not in present]
        self.app.push_screen(DetectFilesDialog(found), self.detected)

    async def detected(self, chosen):
        from .profile_files import entries
        if not chosen or not self.is_mounted:
            return
        error = self.query_one('#profile-files-error', Static)
        rows = self.query_one('#profile-files-rows')
        for entry in chosen:
            try:
                entries(self.current() + [entry])
            except YitoError as exc:
                # Contenida en una carpeta ya añadida: se omite y se indica.
                error.update(str(exc))
                continue
            await rows.mount(self.row(entry))

    @work(thread=True, exclusive=True, group='file-picker', exit_on_error=False)
    def choose(self, folder):
        app = self.app
        try:
            path, error = choose_path(self.engine.root / 'home', folder), ''
        except (OSError, ValueError, subprocess.SubprocessError):
            path, error = None, tr('No se pudo abrir el selector. Puedes escribir la ruta o reintentar.')
        app.call_from_thread(self.chosen, path, error)

    def chosen(self, path, error):
        if not self.is_mounted:
            return
        for button in self.query('#profile-files-add-row Button'):
            button.disabled = False
        self.query_one('#profile-files-error', Static).update(error)
        if path:
            self.query_one('#profile-files-path', Input).value = path

    async def on_button_pressed(self, event):
        event.stop()
        action = event.button.id
        error = self.query_one('#profile-files-error', Static)
        error.update('')
        if action == 'profile-files-detect':
            self.detect()
        elif action in ('profile-files-browse-file', 'profile-files-browse-folder'):
            for button in self.query('#profile-files-add-row Button'):
                button.disabled = True
            self.choose(action == 'profile-files-browse-folder')
        elif event.button.has_class('file-remove'):
            await event.button.parent.remove()
        elif event.button.has_class('file-open'):
            row = event.button.parent
            try:
                open_path(row.target)
            except OSError as exc:
                error.update(str(exc))
        elif action == 'profile-files-add':
            from .profile_files import entries, translate
            field = self.query_one('#profile-files-path', Input)
            if not field.value.strip():
                error.update(tr('Indica una ruta de archivo.'))
                return
            try:
                entry = translate(self.engine, self.profile, field.value)
                entries(self.current() + [entry])
            except (OSError, ValueError, YitoError) as exc:
                error.update(str(exc))
                return
            row = self.row(entry)
            await self.query_one('#profile-files-rows').mount(row)
            row.scroll_visible(immediate=True)
            field.value = ''

    def pending_text(self):
        """Ruta escrita sin pulsar Añadir: el diálogo avisa en lugar de perderla."""
        return self.query_one('#profile-files-path', Input).value.strip()
