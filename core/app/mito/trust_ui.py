"""Certificados: comprobar los sitios `trust` e instalar o quitar raíces.

TrustPane es la pestaña Certificados de la configuración del profile (editable) y el
contenido de TrustDialog, que la revisión de una importación abre en sólo lectura.
Instalar y quitar raíces actúan en el momento sobre el almacén de Windows; la lista de
sitios la guarda el diálogo que contiene el panel.
"""
from textual import work
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Input, Label, Static

from .i18n import tr
from .localized_ui import ModalScreen


class TrustPane(Vertical):
    DEFAULT_CSS = """
    TrustPane { height: auto; }
    TrustPane Static { height: auto; margin-bottom: 1; }
    TrustPane Horizontal { height: auto; margin-bottom: 1; }
    TrustPane Button { margin-left: 1; }
    #trust-table { height: 8; margin-bottom: 1; }
    #trust-installed { height: 5; margin-bottom: 1; }
    #trust-url { width: 1fr; }
    #trust-error { color: #ff9090; }
    """

    def __init__(self, root, urls=(), editable=True):
        super().__init__(id='trust-pane')
        self.root, self.editable = root, editable
        self.urls = list(urls)
        self.results = {}
        self.installed = []

    def compose(self):
        yield Static(tr('Sitios HTTPS que necesita este profile. MITO los comprueba con los certificados de Windows, por su misma ruta de red. Si falta la CA raíz, puede instalarla sólo para tu usuario, sin administrador; Windows pedirá confirmación.'))
        yield DataTable(id='trust-table', cursor_type='row', zebra_stripes=True)
        if self.editable:
            with Horizontal():
                yield Input(placeholder='https://…', id='trust-url')
                yield Button(tr('Añadir'), id='trust-add')
                yield Button(tr('Quitar'), id='trust-remove')
        yield Static('', id='trust-detail', markup=False)
        with Horizontal():
            yield Button(tr('Comprobar'), id='trust-check')
            yield Button(tr('Instalar raíz'), id='trust-install', variant='warning', disabled=True)
        yield Label(tr('Raíces instaladas por MITO'))
        yield DataTable(id='trust-installed', cursor_type='row', zebra_stripes=True)
        yield Button(tr('Quitar del almacén'), id='trust-uninstall')
        yield Static('', id='trust-error', markup=False)

    def on_mount(self):
        table = self.query_one('#trust-table', DataTable)
        table.add_column(tr('Sitio'), key='url')
        table.add_column(tr('Estado'), key='state')
        installed = self.query_one('#trust-installed', DataTable)
        installed.add_column(tr('Certificado'), key='subject')
        installed.add_column('SHA-256', key='sha256')
        self.refresh_tables()
        if self.urls:
            self.check(list(self.urls))

    # -- presentación ---------------------------------------------------------------
    def state_text(self, url):
        result = self.results.get(url)
        if result is None:
            return tr('Sin comprobar')
        if result == 'checking':
            return tr('Comprobando…')
        return {'trusted': tr('De confianza'),
                'untrusted': tr('CA desconocida: raíz instalable'),
                'incomplete': tr('CA desconocida: el servidor no envía la raíz'),
                'error': tr('No se pudo comprobar')}[result.state]

    def refresh_tables(self):
        from .trust import installed
        table = self.query_one('#trust-table', DataTable)
        row = table.cursor_row
        table.clear()
        for url in self.urls:
            table.add_row(url, self.state_text(url), key=url)
        if self.urls:
            table.move_cursor(row=min(max(row, 0), len(self.urls) - 1))
        roots = self.query_one('#trust-installed', DataTable)
        roots.clear()
        self.installed = list(installed(self.root).items())
        for sha1, item in self.installed:
            roots.add_row(item.get('subject', ''), str(item.get('sha256', ''))[:23] + '…', key=sha1)
        self.query_one('#trust-uninstall', Button).disabled = not self.installed
        self.show_detail()

    def selected_url(self):
        table = self.query_one('#trust-table', DataTable)
        if table.row_count and 0 <= table.cursor_row < len(self.urls):
            return self.urls[table.cursor_row]
        return None

    def show_detail(self):
        url = self.selected_url()
        result = self.results.get(url)
        install = self.query_one('#trust-install', Button)
        install.disabled = not (result not in (None, 'checking') and result.root is not None)
        if result in (None, 'checking'):
            self.query_one('#trust-detail', Static).update('')
            return
        lines = []
        if result.message:
            lines.append(result.message)
        root = result.chain[-1] if result.chain else None
        if root is not None:
            lines.append(tr('Raíz presentada: {p1}', p1=root.subject or '?'))
            if root.expires:
                lines.append(tr('Caduca: {p1}', p1=root.expires))
            lines.append('SHA-256: ' + root.sha256)
        self.query_one('#trust-detail', Static).update('\n'.join(lines))

    def error(self, message=''):
        self.query_one('#trust-error', Static).update(message)

    # -- trabajos en segundo plano ---------------------------------------------------
    @work(thread=True, group='trust-check', exit_on_error=False)
    def check(self, urls):
        from .trust import check
        app = self.app
        for url in urls:
            app.call_from_thread(self.checking, url)
            result = check(self.root, url)
            app.call_from_thread(self.checked, url, result)

    def checking(self, url):
        if self.is_mounted:
            self.results[url] = 'checking'
            self.refresh_tables()

    def checked(self, url, result):
        if self.is_mounted:
            self.results[url] = result
            self.refresh_tables()

    @work(thread=True, exclusive=True, group='trust-store', exit_on_error=False)
    def install(self, url, certificate):
        from .trust import install
        from .storage import YitoError
        app = self.app
        try:
            install(self.root, url, certificate)
            app.call_from_thread(self.store_changed, '', [url])
        except (OSError, YitoError) as exc:
            app.call_from_thread(self.store_changed, str(exc), [])

    @work(thread=True, exclusive=True, group='trust-store', exit_on_error=False)
    def uninstall(self, sha1):
        from .trust import remove
        from .storage import YitoError
        app = self.app
        try:
            remove(self.root, sha1)
            app.call_from_thread(self.store_changed, '', list(self.urls))
        except (OSError, YitoError) as exc:
            app.call_from_thread(self.store_changed, str(exc), [])

    def store_changed(self, message, recheck):
        if not self.is_mounted:
            return
        self.error(message)
        self.refresh_tables()
        if recheck:
            self.check(recheck)

    # -- acciones --------------------------------------------------------------------
    def add(self, text):
        from .trust import normalize
        from .storage import YitoError
        try:
            parsed = normalize([part for part in text.replace(',', ' ').split() if part])
        except YitoError as exc:
            self.error(str(exc))
            return False
        added = [url for url in parsed if url not in self.urls]
        self.urls.extend(added)
        self.error()
        self.refresh_tables()
        if added:
            self.check(added)
        return True

    def pending_text(self):
        """URL escrita sin pulsar Añadir (sólo en modo editable)."""
        return self.query_one('#trust-url', Input).value.strip() if self.editable else ''

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted):
        if event.data_table.id == 'trust-table':
            self.show_detail()

    def on_input_submitted(self, event: Input.Submitted):
        event.stop()
        if event.value.strip() and self.add(event.value):
            event.input.value = ''

    def on_button_pressed(self, event: Button.Pressed):
        event.stop()
        button = event.button.id
        if button == 'trust-add':
            field = self.query_one('#trust-url', Input)
            if self.add(field.value):
                field.value = ''
        elif button == 'trust-remove':
            url = self.selected_url()
            if url:
                self.urls.remove(url)
                self.results.pop(url, None)
                self.refresh_tables()
        elif button == 'trust-check':
            self.error()
            self.check(list(self.urls))
        elif button == 'trust-install':
            url = self.selected_url()
            result = self.results.get(url)
            if result not in (None, 'checking') and result.root is not None:
                self.error(tr('Confirma el aviso de seguridad de Windows para instalar la raíz.'))
                self.install(url, result.root)
        elif button == 'trust-uninstall':
            roots = self.query_one('#trust-installed', DataTable)
            if roots.row_count and 0 <= roots.cursor_row < len(self.installed):
                self.error(tr('Confirma el aviso de Windows para quitar la raíz.'))
                self.uninstall(self.installed[roots.cursor_row][0])


class TrustDialog(ModalScreen[object]):
    """Sólo lectura, para la revisión de una importación: comprueba e instala raíces;
    la lista de sitios no se edita. Siempre devuelve None."""
    BINDINGS = [('escape', 'cancel', 'Cancelar')]
    DEFAULT_CSS = """
    TrustDialog { align: center middle; background: $background 70%; }
    #trust-dialog { width: 96; height: auto; max-height: 100%; padding: 1 2; border: round $mito-accent; background: $mito-surface; }
    #trust-dialog > Static { height: auto; margin-bottom: 1; }
    #trust-actions { height: auto; align-horizontal: right; }
    """

    def __init__(self, root, urls=(), title=''):
        super().__init__()
        self.root, self.urls, self.title_text = root, list(urls), title

    def compose(self):
        with VerticalScroll(id='trust-dialog'):
            yield Label(tr('Certificados'), classes='title')
            if self.title_text:
                yield Static(self.title_text, markup=False)
            yield TrustPane(self.root, self.urls, editable=False)
            with Horizontal(id='trust-actions'):
                yield Button(tr('Continuar'), id='trust-continue', variant='primary')

    def action_cancel(self):
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed):
        event.stop()
        self.dismiss(None)
