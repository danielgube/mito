"""MITO theme for the manager and the colors other Textual themes lend to it.

The manager's own CSS uses the $mito-* variables below. The «mito» theme keeps the
textual-dark base (built-in widgets look as before) and defines them with MITO's
forest palette; any other theme fills them from its own colors, so choosing a theme
in the command palette or in Configuración recolors backgrounds, dialogs and titles.
The choice is stored in config.properties as mito.theme.

No textual import here: the CLI reads PROPERTIES without loading the UI.
"""

DEFAULT_THEME = 'mito'

# Textual's built-in themes (textual.theme.BUILTIN_THEMES); test_themes keeps them in sync.
BUILTIN = ('ansi-dark', 'ansi-light', 'atom-one-dark', 'atom-one-light', 'catppuccin-frappe',
           'catppuccin-latte', 'catppuccin-macchiato', 'catppuccin-mocha', 'dracula', 'flexoki',
           'gruvbox', 'monokai', 'nord', 'rose-pine', 'rose-pine-dawn', 'rose-pine-moon',
           'solarized-dark', 'solarized-light', 'textual-dark', 'textual-light', 'tokyo-night')
CHOICES = (DEFAULT_THEME,) + BUILTIN

# MITO variable -> (value in the mito theme, variable of other themes that replaces it).
PALETTE = {
    'mito-background': ('#102820', 'background'),
    'mito-surface': ('#153429', 'surface'),
    'mito-row': ('#1b3b2e', 'panel'),
    'mito-row-alt': ('#29513d', 'panel-lighten-1'),
    'mito-header': ('#215139', 'panel'),
    'mito-accent': ('#b5dc64', 'primary'),
    'mito-accent-hover': ('#c8e884', 'primary-lighten-1'),
    'mito-text': ('#e7efdf', 'foreground'),
}


def mito_theme():
    from textual.theme import BUILTIN_THEMES, Theme
    base = BUILTIN_THEMES['textual-dark']
    return Theme(name=DEFAULT_THEME, primary=base.primary, secondary=base.secondary,
                 accent=base.accent, warning=base.warning, error=base.error,
                 success=base.success, foreground=base.foreground, dark=True,
                 variables={**base.variables, **{name: value for name, (value, _) in PALETTE.items()}})


def complete(variables):
    """Fill the $mito-* variables a non-MITO theme does not define, from its own colors."""
    for name, (value, source) in PALETTE.items():
        variables.setdefault(name, variables.get(source, value))
    return variables


def configured(root):
    """Theme saved in config.properties; unknown or missing values fall back to mito."""
    from pathlib import Path
    from .configuration import parse
    path = Path(root) / 'config.properties'
    try:
        value = parse(path.read_text(encoding='utf-8-sig')).get('mito.theme', DEFAULT_THEME) if path.exists() else DEFAULT_THEME
    except (OSError, UnicodeDecodeError):
        return DEFAULT_THEME
    return value if value in CHOICES else DEFAULT_THEME
