import base64
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from mito.engine import Engine
from mito.profile_setup import encoded, normalize, run
from mito.profile_transfer import export_profile, import_profile
from mito.storage import YitoError, write_json


class SetupNormalizeTests(unittest.TestCase):
    def test_steps_are_validated_and_named(self):
        self.assertEqual(normalize(None), [])
        self.assertEqual(normalize([{'command': 'git config --global core.autocrlf false\nsecond'}]),
                         [{'name': 'git config --global core.autocrlf false', 'command': 'git config --global core.autocrlf false\nsecond'}])
        self.assertEqual(normalize([{'name': ' VS Code ', 'command': 'code -v'}]), [{'name': 'VS Code', 'command': 'code -v'}])
        for bad in ({'command': 'x'}, [{'command': ''}], [{'command': '  '}], [{'command': 'x', 'extra': 1}],
                    [{'command': 1}], [{'name': 2, 'command': 'x'}], [{'command': 'a\0b'}],
                    [{'command': 'x'}] * 51, ['x']):
            with self.subTest(bad=bad), self.assertRaises(YitoError):
                normalize(bad)

    def test_command_is_encoded_with_prelude_and_exit_code(self):
        script = base64.b64decode(encoded('code --install-extension "a b.vsix"')).decode('utf-16-le')
        self.assertIn('code --install-extension "a b.vsix"', script)
        self.assertIn('OutputEncoding', script)
        self.assertTrue(script.rstrip().endswith('if ($LASTEXITCODE) { exit $LASTEXITCODE }'))
        # Stop convertiría en error cualquier línea de stderr de un programa.
        self.assertNotIn("ErrorActionPreference = 'Stop'", script)


class SetupRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = Engine(Path(self.tmp.name))
        self.engine.initialize()
        self.engine.create_profile('p')

    def save_setup(self, steps):
        data = self.engine.profile('p')
        data['setup'] = steps
        self.engine.save_profile('p', data)

    def test_engine_rejects_invalid_setup(self):
        self.save_setup([{'command': ''}])
        with self.assertRaises(YitoError):
            self.engine.profile('p')

    def test_runs_in_order_with_profile_environment_and_continues_after_failure(self):
        self.save_setup([{'name': 'uno', 'command': 'one'}, {'name': 'dos', 'command': 'two'}, {'name': 'tres', 'command': 'three'}])
        calls, logs = [], []

        def fake(args, **kwargs):
            calls.append((args, kwargs))
            code = 3 if len(calls) == 2 else 0
            return subprocess.CompletedProcess(args, code, stdout=f'salida {len(calls)}\n', stderr='')
        with patch('mito.profile_setup.subprocess.run', side_effect=fake), patch('mito.terminal.prepare'):
            results = run(self.engine, 'p', logs.append)
        self.assertEqual(results, [('uno', 0), ('dos', 3), ('tres', 0)])
        args, kwargs = calls[0]
        self.assertEqual(args[:6], ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-EncodedCommand'])
        self.assertIn('one', base64.b64decode(args[6]).decode('utf-16-le'))
        self.assertEqual(Path(kwargs['cwd']), self.engine.root / 'workspaces' / 'p')
        self.assertEqual(kwargs['env']['MITO_PROFILE'], 'p')
        self.assertTrue(any('salida 3' in line for line in logs))
        self.assertTrue(any('dos' in line and '3' in line for line in logs))

    def test_nothing_to_run_without_steps(self):
        with patch('mito.profile_setup.subprocess.run') as runner:
            self.assertEqual(run(self.engine, 'p', lambda *_: None), [])
            runner.assert_not_called()


class SetupTransferTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.manifest = {'version': '1', 'url': 'https://example.org/app.zip', 'hash': '0' * 64, 'bin': 'app.exe'}
        self.source = self.instance('source')
        self.source.create_profile('origin')
        data = self.source.profile('origin')
        data['setup'] = [{'name': 'Extensión', 'command': 'code --install-extension "$env:MITO_WORKSPACE\\x.vsix"'}]
        self.source.save_profile('origin', data)

    def instance(self, name):
        engine = Engine(self.root / name)
        engine.initialize()
        write_json(engine.root / 'core/buckets/main.json', {'apps': {'tool': self.manifest}})
        return engine

    def fetch(self, url, path, expected, **kwargs):
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('app.exe', b'fixture')

    def test_setup_travels_and_runs_only_when_confirmed(self):
        with patch('mito.engine.download', self.fetch):
            self.source.install('main/tool', 'origin', log=lambda _: None)
        path = export_profile(self.source, 'origin', self.root / 'origin.mito.json', log=lambda _: None)
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['setup'], self.source.profile('origin')['setup'])
        for answer, expected in ((None, 0), (False, 0), (True, 1)):
            with self.subTest(answer=answer):
                target = self.instance(f'target-{answer}')
                asked = []

                def confirm(name, steps):
                    asked.append((name, steps))
                    return answer
                with patch('mito.engine.download', self.fetch), patch('mito.terminal.prepare'), \
                        patch('mito.profile_setup.run', return_value=[]) as runner:
                    import_profile(target, path, 'copy', lambda *args: True, log=lambda *_: None,
                                   confirm_setup=None if answer is None else confirm)
                self.assertEqual(runner.call_count, expected)
                # Los comandos quedan guardados aunque no se ejecuten.
                self.assertEqual(target.profile('copy')['setup'], self.source.profile('origin')['setup'])
                if answer is not None:
                    self.assertEqual(asked, [('copy', self.source.profile('origin')['setup'])])

    def test_invalid_setup_in_shared_file_is_rejected(self):
        bad = self.root / 'bad.mito.json'
        write_json(bad, {'apps': [], 'setup': [{'command': ''}]})
        target = self.instance('target')
        with self.assertRaises(YitoError):
            import_profile(target, bad, 'copy', lambda *args: True, log=lambda *_: None)
