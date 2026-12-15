from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from async_support import AsyncTestCase, until
from mito.engine import Engine


class ProfileSettingsDialogTests(AsyncTestCase):
    def engine(self, tmp):
        root = Path(tmp).resolve()
        engine = Engine(root)
        engine.initialize()
        (root / 'home/.m2').mkdir(parents=True)
        (root / 'home/.m2/settings.xml').write_text('<password>secret</password>', encoding='utf-8')
        engine.save_profile('p', {'workspace': 'p', 'apps': [], 'env': {'A': '1'},
                                  'files': [{'root': 'home', 'path': '.m2/settings.xml', 'sanitize': True},
                                            {'root': 'home', 'path': '.npmrc'}],
                                  'trust': ['https://repo.example']})
        return engine

    async def run_dialog(self, engine, tab, body):
        from mito.localized_ui import App
        from mito.profile_settings_ui import ProfileSettingsDialog
        results = []

        class Host(App):
            def on_mount(self):
                self.push_screen(ProfileSettingsDialog(engine, 'p', tab), results.append)

        app = Host()
        # La pestaña Certificados comprueba los sitios al montarse: sin red en la prueba.
        with patch('mito.trust.check', side_effect=lambda root, url, **_: __import__('mito.trust', fromlist=['Result']).Result(url, 'trusted')):
            async with app.run_test(size=(140, 50)) as pilot:
                self.assertTrue(await until(pilot, lambda: app.screen.query('#profile-settings-save')))
                await body(app, pilot)
                await pilot.pause()
        return results

    async def test_files_tab_opens_with_rows(self):
        # Regresión: FileRow asignaba `size`, propiedad de sólo lectura de Textual, y el
        # diálogo cerraba MITO en cuanto el profile tenía archivos en la tabla.
        from mito.profile_files_ui import FileRow
        with tempfile.TemporaryDirectory() as tmp:
            engine = self.engine(tmp)

            async def body(app, pilot):
                self.assertTrue(await until(pilot, lambda: len(app.screen.query(FileRow)) == 2))
                rows = list(app.screen.query(FileRow))
                self.assertEqual([row.found for row in rows], [1, 0])
                self.assertTrue(all(isinstance(row.size_text, str) for row in rows))
            await self.run_dialog(engine, 'files', body)

    async def test_settings_open_with_active_component_not_installed(self):
        # Regresión: un profile con un componente activo sin instalar (editado a mano o
        # pendiente de instalar) cerraba MITO al abrir Configuración.
        import json
        from mito.profile_files_ui import FileRow
        with tempfile.TemporaryDirectory() as tmp:
            engine = self.engine(tmp)
            path = engine.root / 'profiles/p.json'
            data = json.loads(path.read_text(encoding='utf-8'))
            data['apps'] = ['java/missing-jdk']
            data['files'].append({'root': 'persist', 'app': 'java/missing-jdk', 'path': 'conf'})
            path.write_text(json.dumps(data), encoding='utf-8')

            async def body(app, pilot):
                self.assertTrue(await until(pilot, lambda: len(app.screen.query(FileRow)) == 3))
                self.assertEqual(list(app.screen.query(FileRow))[2].size_text, '?')
            await self.run_dialog(engine, 'files', body)

    async def test_one_save_writes_variables_files_and_sites_and_cancel_discards(self):
        from textual.widgets import Input
        from mito.configuration_ui import SettingRow
        from mito.profile_files_ui import FileRow
        from mito.trust_ui import TrustPane
        with tempfile.TemporaryDirectory() as tmp:
            engine = self.engine(tmp)
            before = engine.profile('p')

            async def edit(app, pilot):
                screen = app.screen
                screen.query_one(SettingRow).query_one('.setting-value', Input).value = '2'
                rows = list(screen.query(FileRow))
                await rows[1].remove()
                pane = screen.query_one(TrustPane)
                pane.query_one('#trust-url', Input).value = 'otro.example'  # Sin pulsar Añadir.

            async def cancel(app, pilot):
                await edit(app, pilot)
                app.screen.query_one('#profile-settings-cancel').press()
            self.assertEqual(await self.run_dialog(engine, 'variables', cancel), [False])
            self.assertEqual(engine.profile('p'), before)

            async def save(app, pilot):
                await edit(app, pilot)
                app.screen.query_one('#profile-settings-save').press()
            self.assertEqual(await self.run_dialog(engine, 'variables', save), [True])
            data = engine.profile('p')
            self.assertEqual(data['env'], {'A': '2'})
            self.assertEqual(data['files'], [{'root': 'home', 'path': '.m2/settings.xml', 'sanitize': True}])
            self.assertEqual(data['trust'], ['https://repo.example', 'https://otro.example'])

    async def test_setup_tab_adds_reorders_saves_and_requests_run(self):
        from textual.widgets import Input, TextArea
        from mito.profile_setup_ui import SetupRow
        with tempfile.TemporaryDirectory() as tmp:
            engine = self.engine(tmp)
            data = engine.profile('p')
            data['setup'] = [{'name': 'uno', 'command': 'one'}]
            engine.save_profile('p', data)

            async def add_and_move(app, pilot):
                app.screen.query_one('#setup-add').press()
                self.assertTrue(await until(pilot, lambda: len(app.screen.query(SetupRow)) == 2))
                rows = list(app.screen.query(SetupRow))
                rows[1].query_one('.setup-name', Input).value = 'dos'
                rows[1].query_one('.setup-command', TextArea).text = 'two'
                rows[1].query_one('.setup-up').press()
                await pilot.pause()
                app.screen.query_one('#profile-settings-save').press()
            self.assertEqual(await self.run_dialog(engine, 'setup', add_and_move), [True])
            self.assertEqual(engine.profile('p')['setup'], [{'name': 'dos', 'command': 'two'}, {'name': 'uno', 'command': 'one'}])

            async def run_now(app, pilot):
                app.screen.query_one('#setup-run').press()
            # Guardar y ejecutar: guarda y devuelve la petición; la ejecución es una operación aparte.
            self.assertEqual(await self.run_dialog(engine, 'setup', run_now), ['run-setup'])

            async def remove_all(app, pilot):
                for row in list(app.screen.query(SetupRow)):
                    row.query_one('.setup-remove').press()
                    await pilot.pause()
                app.screen.query_one('#profile-settings-save').press()
            self.assertEqual(await self.run_dialog(engine, 'setup', remove_all), [True])
            self.assertNotIn('setup', engine.profile('p'))

    async def test_invalid_variable_keeps_dialog_and_profile(self):
        from textual.widgets import Input, Static
        from mito.profile_settings_ui import ProfileSettingsDialog
        with tempfile.TemporaryDirectory() as tmp:
            engine = self.engine(tmp)

            async def body(app, pilot):
                app.screen.query_one('#configuration-name', Input).value = 'PATH'
                app.screen.query_one('#configuration-add').press()
                await pilot.pause()
                app.screen.query_one('#profile-settings-save').press()
                await pilot.pause()
                self.assertIsInstance(app.screen, ProfileSettingsDialog)
                self.assertIn('reservada', str(app.screen.query_one('#profile-settings-error', Static).content))
            self.assertEqual(await self.run_dialog(engine, 'trust', body), [])
            self.assertEqual(engine.profile('p')['env'], {'A': '1'})


if __name__ == '__main__':
    unittest.main()
