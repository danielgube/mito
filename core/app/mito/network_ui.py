from .i18n import tr
from textual import work
from .localized_ui import ModalScreen
from textual.containers import Vertical
from textual.widgets import Button, Input, Static


def source_label(source):
    return {
        'config.properties': 'config.properties',
        'manual': tr('configuración manual de Windows'),
        'pac': tr('script PAC'),
        'wpad': tr('autodetección WPAD'),
    }.get(source, source)


class NetworkSetupDialog(ModalScreen):
    """Shows the detected route and the keys to save; credentials are never among them."""
    BINDINGS = [('escape', 'cancel', 'Cancelar')]
    DEFAULT_CSS = """
    NetworkSetupDialog { align: center middle; background: #00000088; }
    #network-setup { width: 80; height: auto; padding: 1 2; border: round $mito-accent; background: $mito-surface; }
    #network-setup-keys { margin: 1 0; color: $mito-accent; }
    #network-setup Button { margin-top: 1; width: 100%; }
    """

    def __init__(self, diagnosis):
        super().__init__()
        self.diagnosis = diagnosis

    def compose(self):
        diagnosis = self.diagnosis
        route = tr('Proxy: {p0} ({p1})', p0=diagnosis.proxy, p1=source_label(diagnosis.source)) if diagnosis.proxy else tr('Conexión directa, sin proxy')
        state = tr('El proxy da acceso a Internet.') if diagnosis.kind == 'ok' else tr('La red redirige a un portal de autenticación.')
        with Vertical(id='network-setup'):
            yield Static(tr('CONFIGURACIÓN DE RED'))
            yield Static(route)
            yield Static(state)
            yield Static(tr('Se guardarán estas claves en config.properties:'))
            yield Static('\n'.join(f'{key}={value}' for key, value in diagnosis.changes.items()), id='network-setup-keys', markup=False)
            if diagnosis.kind == 'portal':
                yield Static(tr('Tu usuario y contraseña nunca se guardan: MITO los pedirá en cada sesión que el portal lo requiera.'))
            yield Button(tr('Guardar y conectar'), id='network-setup-save', variant='primary')
            yield Button(tr('Cancelar'), id='network-setup-cancel')

    def action_cancel(self):
        self.dismiss(False)

    def on_button_pressed(self, event):
        event.stop()
        self.dismiss(event.button.id == 'network-setup-save')


def summary_text(info):
    """Plain text for NetworkInfoDialog; empty fields are omitted."""
    lines = [tr('Equipo: {p0}', p0=info['host'])]
    lines.append(tr('Ruta: proxy {p0}', p0=info['proxy']) if info['proxy'] else tr('Ruta: conexión directa, sin proxy'))
    if info.get('configured'):
        lines.append(tr('La ruta de MITO está fijada en config.properties.'))
    system = info.get('system')
    lines.append(tr('Windows usaría: proxy {p0} ({p1})', p0=system['url'], p1=source_label(system['source']))
                 if system else tr('Windows usaría: conexión directa'))
    times = info['latency']
    if times:
        lines.append(tr('Respuesta de {p0}: {p1} ms (mín. {p2}, máx. {p3}; {p4} intentos)',
                        p0=info['url'], p1=round(sum(times) / len(times)), p2=min(times), p3=max(times), p4=len(times)))
    else:
        lines.append(tr('Respuesta de {p0}: sin respuesta', p0=info['url']))
    if not info['adapters']:
        lines += ['', tr('No se pudo leer la información de los adaptadores de red.')]
    for adapter in info['adapters']:
        lines += ['', f"{adapter.get('alias', '')} · {adapter.get('description', '')}"]
        for label, key in (('IPv4', 'ipv4'), ('IPv6', 'ipv6'), (tr('Puerta de enlace'), 'gateway'), ('DNS', 'dns')):
            if adapter.get(key):
                lines.append(f'  {label}: ' + ', '.join(adapter[key]))
        for label, key in (('MAC', 'mac'), (tr('Velocidad'), 'speed')):
            if adapter.get(key):
                lines.append(f'  {label}: {adapter[key]}')
    return '\n'.join(lines)


class NetworkInfoDialog(ModalScreen):
    """Read-only summary of the working connection: adapters, route and response time."""
    BINDINGS = [('escape', 'close', 'Cerrar')]
    DEFAULT_CSS = """
    NetworkInfoDialog { align: center middle; background: #00000088; }
    #network-info { width: 90%; max-width: 100; height: auto; max-height: 90%; padding: 1 2; border: round $mito-accent; background: $mito-surface; }
    #network-info-body { height: auto; max-height: 30; overflow-y: auto; }
    #network-info Button.network-info-refresh { margin-top: 1; width: 100%; }
    """

    def __init__(self, root):
        super().__init__()
        self.root = root

    def compose(self):
        from .dialog_header import DialogHeader
        from textual.containers import VerticalScroll
        with Vertical(id='network-info'):
            yield DialogHeader(tr('INTERNET ACCESIBLE'), 'network-info-close')
            with VerticalScroll(id='network-info-body'):
                yield Static(tr('Recopilando información de red…'), id='network-info-text', markup=False)
            yield Button(tr('Volver a medir'), id='network-info-refresh', classes='network-info-refresh', disabled=True)

    def on_mount(self):
        self.collect()

    @work(thread=True, exclusive=True, exit_on_error=False)
    def collect(self):
        from .network import summary
        try:
            text = summary_text(summary(self.root))
        except Exception as exc:
            from .error_tracking import capture
            capture(self.root, exc, operation='network.summary')
            text = tr('No se pudo obtener la información de red: {p0}', p0=exc)
        self.app.call_from_thread(self.show, text)

    def show(self, text):
        if not self.is_mounted:
            return
        self.query_one('#network-info-text', Static).update(text)
        self.query_one('#network-info-refresh', Button).disabled = False

    def action_close(self):
        self.dismiss()

    def on_button_pressed(self, event):
        event.stop()
        if event.button.id == 'network-info-close':
            self.action_close()
        elif event.button.id == 'network-info-refresh':
            event.button.disabled = True
            self.query_one('#network-info-text', Static).update(tr('Recopilando información de red…'))
            self.collect()


class ProxyDialog(ModalScreen):
    BINDINGS = [('escape', 'cancel', 'Cancelar')]
    DEFAULT_CSS = """
    ProxyDialog { align: center middle; background: #00000088; }
    #proxy-dialog { width: 66; height: auto; padding: 1 2; border: round $mito-accent; background: $mito-surface; }
    #proxy-dialog Input { margin-top: 1; }
    #proxy-dialog Button { margin-top: 1; width: 100%; }
    """

    def __init__(self, network):
        super().__init__()
        self.network = network
        self.credentials = None

    def compose(self):
        with Vertical(id='proxy-dialog'):
            yield Static(tr('AUTENTICACIÓN DE RED'))
            yield Static(tr('Las credenciales no se guardan. Escape cancela.'))
            yield Input(placeholder=tr('Usuario'), id='proxy-user')
            yield Input(placeholder=tr('Contraseña'), password=True, id='proxy-password')
            yield Static('', id='proxy-result')
            yield Button(tr('Conectar'), id='proxy-submit', variant='primary')
            yield Button(tr('Cancelar'), id='proxy-cancel')

    def action_cancel(self):
        self.query_one('#proxy-password', Input).value = ''
        self.credentials = None
        self.dismiss(False)

    def on_button_pressed(self, event):
        event.stop()
        if event.button.id == 'proxy-cancel':
            self.action_cancel()
        elif event.button.id == 'proxy-submit':
            username = self.query_one('#proxy-user', Input).value
            password = self.query_one('#proxy-password', Input).value
            self.query_one('#proxy-password', Input).value = ''
            self.query_one('#proxy-submit', Button).disabled = True
            self.query_one('#proxy-result', Static).update(tr('Conectando…'))
            self.credentials = (username, password)
            self.authenticate()

    @work(thread=True, exit_on_error=False)
    def authenticate(self):
        app = self.app
        credentials, self.credentials = self.credentials, None
        if credentials is None:
            return
        username, password = credentials
        credentials = None
        try:
            success = self.network.authenticate(username, password)
        except Exception as exc:
            # Do not include username/password or the credential-bearing request.
            from .diagnostics import write
            write(self.network.root, 'error', 'network.authenticate', type(exc).__name__)
            success = False
        finally:
            username = password = None
        app.call_from_thread(self.completed, success)

    def completed(self, success):
        if not self.is_mounted:
            return
        if success:
            self.dismiss(True)
        else:
            self.query_one('#proxy-result', Static).update(tr('No se pudo verificar Internet. Puedes reintentar o cancelar.'))
            self.query_one('#proxy-submit', Button).disabled = False
