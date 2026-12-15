from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from async_support import AsyncTestCase


class ThemeTests(unittest.TestCase):
    def test_builtin_list_matches_textual(self):
        # themes.py avoids importing textual for the CLI; this keeps its copy current.
        from textual.theme import BUILTIN_THEMES
        from mito.themes import BUILTIN
        self.assertEqual(set(BUILTIN), set(BUILTIN_THEMES))

    def test_every_theme_defines_the_mito_variables(self):
        # A missing $mito-* variable would make every MITO dialog fail to parse its CSS.
        from mito.localized_ui import App
        from mito.themes import CHOICES, PALETTE
        app = App()
        for name in CHOICES:
            with self.subTest(theme=name):
                app.theme = name
                variables = app.get_css_variables()
                self.assertTrue(set(PALETTE) <= set(variables))

    def test_mito_theme_keeps_the_forest_palette(self):
        from mito.localized_ui import App
        app = App()
        self.assertEqual(app.theme, 'mito')
        variables = app.get_css_variables()
        self.assertEqual(variables['mito-surface'], '#153429')
        self.assertEqual(variables['mito-accent'], '#b5dc64')

    def test_palette_lists_the_default_theme_first_and_marked(self):
        from mito.localized_ui import App, DefaultFirstThemes
        app = App()
        provider = DefaultFirstThemes.__new__(DefaultFirstThemes)
        with patch.object(DefaultFirstThemes, 'app', app, create=True):
            commands = provider.commands
            self.assertEqual(commands[0][0], 'mito (por defecto)')
            self.assertIn('nord', [label for label, _ in commands])
            dict(commands)['nord']()
        self.assertEqual(app.theme, 'nord')

    def test_unknown_saved_theme_falls_back_to_mito(self):
        from mito.themes import configured
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(configured(root), 'mito')
            (root/'config.properties').write_text('mito.theme=nord\n')
            self.assertEqual(configured(root), 'nord')
            (root/'config.properties').write_text('mito.theme=missing\n')
            self.assertEqual(configured(root), 'mito')


class ThemePersistenceTests(AsyncTestCase):
    async def test_palette_choice_is_saved_and_restored(self):
        from mito.configuration import parse
        from mito.engine import Engine
        from mito.ui import YitoApp
        with tempfile.TemporaryDirectory() as tmp, patch('mito.network.Network.check', return_value=True):
            root = Path(tmp)
            engine = Engine(root)
            engine.create_profile('one')
            path = root/'config.properties'
            path.write_text('# keep\nenv.CUSTOM=1\n', encoding='utf-8')
            app = YitoApp(engine)
            async with app.run_test(size=(150, 45)) as pilot:
                await pilot.pause()
                # Opening MITO never writes the configuration.
                self.assertEqual(path.read_text(encoding='utf-8'), '# keep\nenv.CUSTOM=1\n')
                self.assertEqual(app.theme, 'mito')
                app.theme = 'nord'  # what choosing it in the command palette does
                await pilot.pause()
                await pilot.pause()
            text = path.read_text(encoding='utf-8')
            self.assertEqual(parse(text), {'env.CUSTOM': '1', 'mito.theme': 'nord'})
            self.assertIn('# keep', text)
            reopened = YitoApp(engine)
            async with reopened.run_test(size=(150, 45)) as pilot:
                await pilot.pause()
                self.assertEqual(reopened.theme, 'nord')


if __name__ == '__main__':
    unittest.main()
