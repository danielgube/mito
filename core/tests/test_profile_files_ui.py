from pathlib import Path
import tempfile
import unittest

from async_support import AsyncTestCase, until
from mito.engine import Engine


class ProfileFilesDialogTests(AsyncTestCase):
    async def test_dialog_opens_with_rows(self):
        # Regresión: FileRow asignaba `size`, propiedad de sólo lectura de Textual, y el
        # diálogo cerraba MITO en cuanto el profile tenía archivos en la tabla.
        from textual.app import App
        from mito.profile_files_ui import FileRow, ProfileFilesDialog
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            engine = Engine(root)
            engine.initialize()
            (root / 'home/.m2').mkdir(parents=True)
            (root / 'home/.m2/settings.xml').write_text('<password>secret</password>', encoding='utf-8')
            engine.save_profile('p', {'workspace': 'p', 'apps': [], 'env': {},
                                      'files': [{'root': 'home', 'path': '.m2/settings.xml', 'sanitize': True},
                                                {'root': 'home', 'path': '.npmrc'}]})

            class Host(App):
                def on_mount(self):
                    self.push_screen(ProfileFilesDialog(engine, 'p'))

            app = Host()
            async with app.run_test(size=(140, 50)) as pilot:
                self.assertTrue(await until(pilot, lambda: len(app.screen.query(FileRow)) == 2))
                rows = list(app.screen.query(FileRow))
                self.assertEqual([row.found for row in rows], [1, 0])
                self.assertTrue(all(isinstance(row.size_text, str) for row in rows))


if __name__ == '__main__':
    unittest.main()
