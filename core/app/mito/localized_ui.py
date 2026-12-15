"""Translate per-instance bindings without changing Textual's class definitions."""
from dataclasses import replace
from functools import partial
from textual.app import App as TextualApp
from textual.theme import ThemeProvider
from textual.screen import ModalScreen as TextualModalScreen
from .i18n import tr


def theme_label(name):
    """Name shown for a theme; the default one says so (the stored value stays the name)."""
    from .themes import DEFAULT_THEME
    return tr('{p1} (por defecto)', p1=name) if name == DEFAULT_THEME else name


class DefaultFirstThemes(ThemeProvider):
    @property
    def commands(self):
        from .themes import DEFAULT_THEME

        def choose(name):
            self.app.theme = name
        names = sorted(self.app.available_themes, key=lambda name: (name != DEFAULT_THEME, name))
        return [(theme_label(name), partial(choose, name)) for name in names]


class App(TextualApp):
    """Base of any app that shows MITO widgets: the mito theme and the $mito-* variables.

    MITO dialogs color themselves with $mito-*; a plain Textual App would fail to
    parse their CSS. Starts on the mito theme; YitoApp then applies the saved one."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .themes import DEFAULT_THEME, mito_theme
        self.register_theme(mito_theme())
        self.theme = DEFAULT_THEME

    def search_themes(self):
        """Textual's theme picker, with MITO's default first and marked as such."""
        from textual.command import CommandPalette
        self.push_screen(CommandPalette(providers=[DefaultFirstThemes], placeholder=tr('Buscar temas…')))

    def get_css_variables(self):
        from .themes import complete
        variables = complete(super().get_css_variables())
        self.theme_variables = variables
        return variables


def translate_bindings(node, translate=tr):
    for key, bindings in node._bindings.key_to_bindings.items():
        node._bindings.key_to_bindings[key] = [
            replace(binding, description=translate(binding.description)) for binding in bindings
        ]


class ModalScreen[Result](TextualModalScreen[Result]):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        translate_bindings(self)
