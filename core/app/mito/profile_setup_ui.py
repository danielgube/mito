"""Interfaz de los comandos de preparación (`setup`) del profile.

SetupPane es la pestaña Preparación de la configuración del profile: añadir, editar,
reordenar y quitar comandos, y guardarlos y ejecutarlos. SetupConfirmDialog pregunta
al importar un profile que los trae, con cada comando a la vista; por defecto, no.
"""
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Input, Static, TextArea

from .dialog_header import DialogHeader
from .i18n import tr
from .localized_ui import ModalScreen


class SetupRow(Vertical):
    DEFAULT_CSS = """
    SetupRow { height: auto; border: round #3f6b55; padding: 0 1; margin: 0 0 1 0; }
    SetupRow .setup-head { height: 3; }
    SetupRow .setup-name { width: 1fr; margin: 0 1 0 0; }
    SetupRow .setup-head Button { width: 6; min-width: 6; margin: 0 0 0 1; }
    SetupRow .setup-head .setup-remove { width: 10; min-width: 10; }
    SetupRow .setup-command { height: 5; margin: 0 0 1 0; }
    """

    def __init__(self, name='', command=''):
        super().__init__(classes='setup-row')
        self.initial = (name, command)

    def compose(self):
        with Horizontal(classes='setup-head'):
            yield Input(self.initial[0], placeholder=tr('Descripción (opcional)'), classes='setup-name')
            yield Button('↑', classes='setup-up', tooltip=tr('Subir'))
            yield Button('↓', classes='setup-down', tooltip=tr('Bajar'))
            yield Button(tr('Quitar'), classes='setup-remove')
        yield TextArea(self.initial[1], classes='setup-command', soft_wrap=True, show_line_numbers=False)

    def step(self):
        return {'name': self.query_one('.setup-name', Input).value.strip(),
                'command': self.query_one('.setup-command', TextArea).text.strip('\r\n')}


class SetupPane(Vertical):
    """Pestaña Preparación: comandos de PowerShell del profile."""
    DEFAULT_CSS = """
    SetupPane { height: 1fr; }
    SetupPane > Static { height: auto; margin-bottom: 1; }
    SetupPane > .setup-example { color: #95a9bd; }
    #setup-rows { height: 1fr; min-height: 5; }
    #setup-actions { height: 3; margin-top: 1; }
    #setup-actions Button { margin: 0 1 0 0; }
    #setup-error { height: auto; color: #ff7070; margin-top: 1; }
    """

    def __init__(self, profile, steps):
        super().__init__(id='setup-pane')
        self.profile, self.steps = profile, list(steps)

    def compose(self):
        yield Static(tr('Comandos de PowerShell que preparan el entorno: se ejecutan en orden, con el entorno del profile y su workspace como carpeta. Viajan al exportar; al importar sólo se ejecutan si se confirma. Deben poder repetirse sin romper nada. Ejemplo:'), markup=False)
        yield Static('  code --install-extension "$env:MITO_WORKSPACE\\extensiones\\mi-extension.vsix"', markup=False, classes='setup-example')
        with VerticalScroll(id='setup-rows'):
            for step in self.steps:
                yield SetupRow(step['name'], step['command'])
        with Horizontal(id='setup-actions'):
            yield Button(tr('Añadir comando'), id='setup-add')
            yield Button(tr('Guardar y ejecutar ahora'), id='setup-run', variant='warning')
        yield Static('', id='setup-error', markup=False)

    def current(self):
        """Pasos escritos; las filas vacías se ignoran."""
        steps = []
        for row in self.query(SetupRow):
            step = row.step()
            if step['name'] or step['command'].strip():
                steps.append(step)
        return steps

    async def on_button_pressed(self, event):
        button = event.button
        row = next((node for node in button.ancestors if isinstance(node, SetupRow)), None)
        if button.id == 'setup-add':
            event.stop()
            new = SetupRow()
            await self.query_one('#setup-rows').mount(new)
            new.scroll_visible(immediate=True)
            new.query_one('.setup-name', Input).focus()
        elif button.id == 'setup-run':
            event.stop()
            self.screen.save(run_setup=True)
        elif row is not None and button.has_class('setup-remove'):
            event.stop()
            await row.remove()
        elif row is not None and (button.has_class('setup-up') or button.has_class('setup-down')):
            event.stop()
            rows = list(self.query(SetupRow))
            index = rows.index(row)
            container = self.query_one('#setup-rows')
            if button.has_class('setup-up') and index > 0:
                container.move_child(row, before=rows[index - 1])
            elif button.has_class('setup-down') and index < len(rows) - 1:
                container.move_child(row, after=rows[index + 1])


class SetupConfirmDialog(ModalScreen[bool]):
    """Al importar: ¿ejecutar los comandos de preparación? Devuelve True sólo al confirmar."""
    BINDINGS = [('escape', 'skip', 'Ahora no')]
    DEFAULT_CSS = """
    SetupConfirmDialog { align: center middle; background: #00000088; }
    #setup-confirm { width: 95%; max-width: 120; height: auto; max-height: 90%; padding: 1 2; border: round #ffd166; background: $mito-surface; }
    #setup-confirm > Static { height: auto; margin-bottom: 1; }
    #setup-confirm-steps { height: auto; max-height: 24; margin-bottom: 1; }
    .setup-confirm-name { height: auto; text-style: bold; }
    .setup-confirm-command { height: auto; padding: 0 1; margin: 0 0 1 0; background: #0d2219; color: #e6efe0; }
    #setup-confirm-warning { color: #ffd166; }
    #setup-confirm-actions { height: auto; align-horizontal: right; }
    #setup-confirm-actions Button { margin-left: 1; }
    """

    def __init__(self, profile, steps):
        super().__init__()
        self.profile, self.steps = profile, list(steps)

    def compose(self):
        with Vertical(id='setup-confirm'):
            yield DialogHeader(tr('COMANDOS DE PREPARACIÓN'), 'setup-confirm-close')
            yield Static(tr('El profile {p1} trae {p3} comandos de preparación. Se ejecutarían ahora, en este orden, con el entorno del profile:', p1=self.profile, p3=len(self.steps)), markup=False)
            with VerticalScroll(id='setup-confirm-steps'):
                for index, step in enumerate(self.steps, 1):
                    yield Static(f'{index}. {step["name"]}', classes='setup-confirm-name', markup=False)
                    yield Static(step['command'], classes='setup-confirm-command', markup=False)
            yield Static(tr('Son comandos de quien creó el profile y se ejecutan con tus permisos. Ejecútalos sólo si confías en su origen. Si no, podrás revisarlos y lanzarlos después desde Configuración del profile → Preparación.'), id='setup-confirm-warning', markup=False)
            with Horizontal(id='setup-confirm-actions'):
                yield Button(tr('Ahora no'), id='setup-confirm-skip', variant='primary')
                yield Button(tr('Ejecutar comandos'), id='setup-confirm-run', variant='warning')

    def on_mount(self):
        self.query_one('#setup-confirm-skip', Button).focus()

    def action_skip(self):
        self.dismiss(False)

    def on_button_pressed(self, event):
        event.stop()
        self.dismiss(event.button.id == 'setup-confirm-run')
