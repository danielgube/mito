from pathlib import Path
import tempfile
import unittest

from mito.bundled_imports import mark_offered, pending, profile_name
from mito.engine import Engine
from mito.storage import write_json


class BundledImportsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.engine = Engine(self.root)
        self.engine.initialize()
        self.folder = self.root / 'import'

    def test_names_come_from_export_files(self):
        self.assertEqual(profile_name('equipo.mito.zip'), 'equipo')
        self.assertEqual(profile_name('Curso.MITO.json'), 'curso')
        self.assertIsNone(profile_name('notas.txt'))
        self.assertIsNone(profile_name('a b.mito.zip'))

    def test_offered_once_and_skipped_when_profile_exists(self):
        self.assertEqual(pending(self.engine), [])  # Sin carpeta import/.
        self.folder.mkdir()
        write_json(self.folder / 'equipo.mito.json', {'apps': []})
        write_json(self.folder / 'default.mito.json', {'apps': []})
        (self.folder / 'leeme.txt').write_text('x', encoding='utf-8')
        self.engine.create_profile('default')
        found = pending(self.engine)
        # default ya existe; el .txt no es un export.
        self.assertEqual([name for _, name in found], ['equipo'])
        mark_offered(self.root, [path for path, _ in found])
        self.assertEqual(pending(self.engine), [])
        # Un archivo nuevo con el mismo nombre (otra versión del export) se vuelve a ofrecer.
        write_json(self.folder / 'equipo.mito.json', {'apps': ['main/git']})
        self.assertEqual([name for _, name in pending(self.engine)], ['equipo'])


if __name__ == '__main__':
    unittest.main()
