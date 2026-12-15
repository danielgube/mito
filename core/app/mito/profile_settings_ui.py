"""Configuración del profile en un único diálogo con pestañas.

Variables, Archivos, Certificados y Preparación se editan juntos y un solo Guardar
escribe el profile con la validación de siempre. Cancelar o Esc descartan lo no guardado.
Instalar o quitar raíces (pestaña Certificados) actúa en el momento porque cambia el
almacén de Windows, no el profile.
"""
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Input, Static, TabbedContent, TabPane

from .dialog_header import DialogHeader
from .i18n import tr
from .localized_ui import ModalScreen
from .storage import YitoError

TABS = ('variables', 'files', 'trust', 'setup')


class VariablesPane(Vertical):
    """Pestaña Variables: las `env` del profile, que sobrescriben las globales."""
    DEFAULT_CSS = """
    VariablesPane { height: 1fr; }
    VariablesPane > Static { height: auto; margin-bottom: 1; }
    #configuration-rows { height: 1fr; min-height: 3; }
    .setting-row { height: 3; margin: 0; align-vertical: middle; }
    .setting-key { width: 1fr; height: 3; content-align: left middle; margin: 0 1 0 0; }
    .setting-value { width: 1fr; margin: 0 1 0 0; }
    .setting-remove { width: 10; min-width: 10; }
    #configuration-add-row { height: 3; margin-top: 1; }
    #configuration-name { width: 1fr; margin: 0 1 0 0; }
    #configuration-add { width: 10; min-width: 10; }
    #configuration-error { height: auto; color: #ff7070; margin-top: 1; }
    """

    def __init__(self, profile, values):
        super().__init__(id='variables-pane')
        self.profile, self.values = profile, dict(values)

    def compose(self):
        from .configuration_ui import SettingRow
        yield Static(tr('Profile: {p1} · Variables que sobrescriben las globales.', p1=(self.profile)), markup=False)
        yield Static(tr('Puedes usar %MITO_ROOT%, %MITO_WORKSPACE%, %HOME% y otras rutas de MITO: se sustituyen al abrir cada pestaña o aplicación.'), markup=False)
        with VerticalScroll(id='configuration-rows'):
            for key, value in self.values.items():
                yield SettingRow(key, value, True)
        with Horizontal(id='configuration-add-row'):
            yield Input(placeholder=tr('Nombre de la variable'), id='configuration-name')
            yield Button(tr('Añadir'), id='configuration-add')
        yield Static('', id='configuration-error', markup=False)

    def pairs(self):
        from .configuration_ui import SettingRow
        return [row.pair(True) for row in self.query(SettingRow)]

    async def on_button_pressed(self, event):
        from .configuration_ui import SettingRow
        event.stop()
        error = self.query_one('#configuration-error', Static)
        error.update('')
        if event.button.has_class('setting-remove'):
            await event.button.parent.remove()
        elif event.button.id == 'configuration-add':
            name = self.query_one('#configuration-name', Input).value.strip()
            if not name:
                error.update(tr('Introduce el nombre de la propiedad o variable.'))
                return
            if any(key.casefold() == name.casefold() for key, _ in self.pairs()):
                error.update(tr('Esta propiedad ya está añadida.'))
                return
            row = SettingRow(name, '', True)
            await self.query_one('#configuration-rows').mount(row)
            row.scroll_visible(immediate=True)
            self.query_one('#configuration-name', Input).value = ''


class ProfileSettingsDialog(ModalScreen[bool]):
    """Devuelve True al guardar, 'run-setup' al guardar para ejecutar los comandos de
    preparación (los lanza quien abrió el diálogo, como operación con log) y False al
    cancelar."""
    BINDINGS = [('escape', 'cancel', 'Cerrar')]
    DEFAULT_CSS = """
    ProfileSettingsDialog { align: center middle; background: #00000088; }
    #profile-settings-dialog { width: 95%; max-width: 136; height: 90%; padding: 1 2; border: round $mito-accent; background: $mito-surface; }
    #profile-settings-tabs { height: 1fr; }
    #profile-settings-tabs TabPane { height: 1fr; padding: 1 0 0 0; }
    /* Pestañas con aspecto de botón: el subrayado de Textual apenas se ve en el tema. */
    #profile-settings-tabs Tabs { height: 3; }
    #profile-settings-tabs Underline { display: none; }
    #profile-settings-tabs Tab { height: 3; padding: 0 3; margin: 0 1 0 0; content-align: center middle;
                                 background: #1f2f28; color: #c9d8c1; text-style: bold; }
    #profile-settings-tabs Tab:hover { background: $mito-row-alt; color: #ffffff; }
    #profile-settings-tabs Tab.-active { background: $mito-accent; color: $mito-background; }
    #profile-settings-tabs Tab.-active:hover { background: $mito-accent-hover; color: $mito-background; }
    #tab-trust { overflow-y: auto; }
    #profile-settings-error { height: auto; color: #ff7070; margin-top: 1; }
    #profile-settings-actions { height: auto; align-horizontal: right; margin-top: 1; }
    #profile-settings-actions Button { margin-left: 1; }
    """

    def __init__(self, engine, profile, tab='variables'):
        super().__init__()
        self.engine, self.profile = engine, profile
        self.path = engine.root / 'profiles' / f'{profile}.json'
        self.original = self.path.read_bytes() if self.path.exists() else None
        self.data = engine.profile(profile)
        self.tab = tab if tab in TABS else 'variables'

    def compose(self):
        from .profile_files_ui import FilesPane
        from .profile_setup_ui import SetupPane
        from .trust_ui import TrustPane
        data = self.data
        with Vertical(id='profile-settings-dialog'):
            yield DialogHeader(tr('CONFIGURACIÓN DEL PROFILE'), 'profile-settings-close')
            with TabbedContent(initial=f'tab-{self.tab}', id='profile-settings-tabs'):
                with TabPane(tr('Variables ({p1})', p1=len(data['env'])), id='tab-variables'):
                    yield VariablesPane(self.profile, data['env'])
                with TabPane(tr('Archivos ({p1})', p1=len(data.get('files', []))), id='tab-files'):
                    yield FilesPane(self.engine, self.profile, data)
                with TabPane(tr('Certificados ({p1})', p1=len(data.get('trust', []))), id='tab-trust'):
                    yield TrustPane(self.engine.root, data.get('trust', []), editable=True)
                with TabPane(tr('Preparación ({p1})', p1=len(data.get('setup', []))), id='tab-setup'):
                    yield SetupPane(self.profile, data.get('setup', []))
            yield Static('', id='profile-settings-error', markup=False)
            with Horizontal(id='profile-settings-actions'):
                yield Button(tr('Cancelar'), id='profile-settings-cancel')
                yield Button(tr('Guardar'), id='profile-settings-save', variant='primary')

    def action_cancel(self):
        self.dismiss(False)

    def show(self, tab, message):
        self.query_one('#profile-settings-tabs', TabbedContent).active = f'tab-{tab}'
        self.query_one('#profile-settings-error', Static).update(message)

    def save(self, run_setup=False):
        from .configuration import validated
        from .profile_files import entries
        from .profile_files_ui import FilesPane
        from .profile_setup import normalize as setup_steps
        from .profile_setup_ui import SetupPane
        from .storage import mutation
        from .trust import normalize
        from .trust_ui import TrustPane
        trust_pane = self.query_one(TrustPane)
        # Una URL escrita sin pulsar Añadir cuenta, para no perderla en silencio.
        if trust_pane.pending_text() and not trust_pane.add(trust_pane.pending_text()):
            self.show('trust', tr('Revisa la URL de confianza escrita.'))
            return
        try:
            env = validated(self.engine, self.query_one(VariablesPane).pairs(), True)
        except YitoError as exc:
            self.show('variables', str(exc))
            return
        try:
            files = entries(self.query_one(FilesPane).current())
        except YitoError as exc:
            self.show('files', str(exc))
            return
        try:
            trust = normalize(trust_pane.urls)
        except YitoError as exc:
            self.show('trust', str(exc))
            return
        try:
            setup = setup_steps(self.query_one(SetupPane).current())
        except YitoError as exc:
            self.show('setup', str(exc))
            return
        if run_setup and not setup:
            self.show('setup', tr('Añade al menos un comando para ejecutarlo.'))
            return
        try:
            with mutation(self.engine.root):
                current = self.path.read_bytes() if self.path.exists() else None
                if current != self.original:
                    raise YitoError(tr('La configuración cambió fuera del diálogo. Ciérralo y vuelve a abrirlo.'))
                data = self.engine.profile(self.profile)
                data['env'] = env
                for key, value in (('files', files), ('trust', trust), ('setup', setup)):
                    if value:
                        data[key] = value
                    else:
                        data.pop(key, None)
                self.engine.save_profile(self.profile, data)
        except (YitoError, OSError, ValueError) as exc:
            from .error_tracking import capture
            capture(self.engine.root, exc, operation='profile.settings.save')
            self.query_one('#profile-settings-error', Static).update(str(exc))
            return
        self.dismiss('run-setup' if run_setup else True)

    def on_button_pressed(self, event):
        event.stop()
        if event.button.id == 'profile-settings-save':
            self.save()
        elif event.button.id in ('profile-settings-cancel', 'profile-settings-close'):
            self.dismiss(False)
