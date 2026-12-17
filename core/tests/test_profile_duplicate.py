from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from mito.engine import Engine
from mito.isolation import persist_root
from mito.profile_duplicate import duplicate_profile
from mito.storage import YitoError, write_json


class ProfileDuplicateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = Engine(Path(self.tmp.name)/'instance')
        self.engine.initialize()
        manifest = {'version':'1','url':'https://example.org/app.zip','hash':'0'*64,'bin':'app.exe',
                    'persist':'data','shortcuts':[['app.exe','App']]}
        write_json(self.engine.root/'core/buckets/main.json', {'apps':{'tool':manifest}})
        self.engine.create_profile('source')
        with patch('mito.engine.download', self.fetch):
            self.engine.install('main/tool', 'source', log=lambda _:None)
        data = self.engine.profile('source')
        data.update(env={'TOKEN':'secret-value'}, files=[{'root':'workspace','path':'config'}],
                    setup=[{'name':'Paso','command':'Write-Output hola'}])
        self.engine.save_profile('source', data)
        workspace = self.engine.root/'workspaces/source'
        (workspace/'config').mkdir()
        (workspace/'config/settings.json').write_text('{"a": 1}')
        (workspace/'project').mkdir()
        (workspace/'project/pom.xml').write_text('<project/>')
        self.lock = self.engine.installed()['main/tool']
        self.persist = persist_root(self.engine.root, self.lock, 'source')
        self.persist.mkdir(parents=True, exist_ok=True)
        (self.persist/'user.json').write_text('original')

    def fetch(self, url, path, expected, **kwargs):
        with zipfile.ZipFile(path,'w') as z:
            z.writestr('app.exe', b'fixture')

    def test_copies_definition_configuration_and_own_persist_only(self):
        source = self.engine.profile('source')
        duplicate_profile(self.engine, 'source', 'copy', log=lambda _:None)
        # Misma definición sin enmascarar ni ejecutar nada; workspace propio.
        self.assertEqual(self.engine.profile('copy'), dict(source, workspace='copy'))
        workspace = self.engine.root/'workspaces/copy'
        self.assertEqual((workspace/'config/settings.json').read_text(), '{"a": 1}')
        self.assertFalse((workspace/'project').exists())
        target = persist_root(self.engine.root, self.lock, 'copy')
        self.assertEqual((target/'user.json').read_text(), 'original')
        # Copia independiente: el origen no cambia al editar la copia.
        (target/'user.json').write_text('changed')
        self.assertEqual((self.persist/'user.json').read_text(), 'original')
        self.assertEqual(self.engine.profile('source'), source)

    def test_existing_name_and_existing_destination_are_never_replaced(self):
        self.engine.create_profile('other')
        before = self.engine.profile('other')
        with self.assertRaises(YitoError):
            duplicate_profile(self.engine, 'source', 'other', log=lambda _:None)
        self.assertEqual(self.engine.profile('other'), before)
        # Datos de un profile eliminado con el mismo nombre: se conservan.
        target = persist_root(self.engine.root, self.lock, 'again')
        target.mkdir(parents=True)
        (target/'user.json').write_text('kept')
        messages = []
        duplicate_profile(self.engine, 'source', 'again', log=messages.append)
        self.assertEqual((target/'user.json').read_text(), 'kept')
        self.assertTrue(any('Se conserva' in message for message in messages))

    def test_failed_copy_leaves_no_profile_nor_partial_data(self):
        with patch('mito.profile_duplicate.shutil.copy2', side_effect=PermissionError('locked')):
            with self.assertRaises(YitoError):
                duplicate_profile(self.engine, 'source', 'broken', log=lambda _:None)
        self.assertNotIn('broken', self.engine.profiles())
        self.assertFalse((self.engine.root/'workspaces/broken/config').exists())
        self.assertFalse(persist_root(self.engine.root, self.lock, 'broken').exists())


if __name__ == '__main__':
    unittest.main()
