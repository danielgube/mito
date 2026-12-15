import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from async_support import AsyncTestCase
from mito.space import bar, clean, human, measure, temporary_entries, tree_size


def old(path):
    stamp = time.time() - 7200
    os.utime(path, (stamp, stamp))


class SpaceTests(unittest.TestCase):
    def instance(self, tmp):
        root = Path(tmp)
        (root/'core/apps/main/a').mkdir(parents=True)
        (root/'core/apps/main/a/a.exe').write_bytes(b'x'*100)
        (root/'core/staging/install-1').mkdir(parents=True)
        (root/'core/staging/install-1/part').write_bytes(b'x'*30)
        (root/'core/staging/relocated-persist-1').mkdir()
        (root/'core/staging/relocated-persist-1/user').write_bytes(b'x'*40)
        (root/'home/tmp').mkdir(parents=True)
        (root/'home/tmp/t.log').write_bytes(b'x'*20)
        (root/'core/cache/downloads/main/a/fp').mkdir(parents=True)
        (root/'core/cache/downloads/main/a/fp/download-0').write_bytes(b'x'*10)
        return root

    def test_measure_counts_instance_and_temporary_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.instance(tmp)
            usage = measure(root)
            self.assertEqual(usage['mito'], 200)
            self.assertEqual(usage['temporary'], 60)
            self.assertEqual(usage['temporary_kinds'], {'staging': 30, 'tmp': 20, 'downloads': 10})
            self.assertGreater(usage['total'], 0)
            self.assertIsNone(measure(root, cancelled=lambda: True))

    def test_user_data_in_staging_is_never_temporary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.instance(tmp)
            (root/'core/staging/host-data-1').mkdir()
            names = [path.name for path in temporary_entries(root)['staging']]
            self.assertEqual(names, ['install-1'])

    def test_clean_keeps_recent_entries_and_user_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.instance(tmp)
            freed, kept = clean(root)
            # Everything was just created: only downloads (own lock, no age rule) go.
            self.assertEqual((freed, kept), (10, 2))
            self.assertTrue((root/'core/staging/install-1/part').exists())
            for path in (root/'core/staging/install-1', root/'home/tmp/t.log', root/'core/staging/relocated-persist-1'):
                old(path)
            freed, kept = clean(root)
            self.assertEqual((freed, kept), (50, 0))
            self.assertFalse((root/'core/staging/install-1').exists())
            self.assertFalse((root/'home/tmp/t.log').exists())
            self.assertTrue((root/'core/staging/relocated-persist-1/user').exists())
            self.assertTrue((root/'core/apps/main/a/a.exe').exists())

    def test_clean_reports_byte_progress_and_read_only_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.instance(tmp)
            (root/'core/staging/install-1/ro').write_bytes(b'x'*5)
            os.chmod(root/'core/staging/install-1/ro', 0o444)
            old(root/'core/staging/install-1')
            calls = []
            freed, kept = clean(root, lambda done, total: calls.append((done, total)))
            self.assertEqual(freed, 45)
            self.assertEqual(kept, 1)  # home/tmp/t.log is recent
            self.assertEqual(calls[0], (0, 45))
            self.assertEqual(calls[-1], (45, 45))
            self.assertEqual([done for done, _ in calls], sorted(done for done, _ in calls))
            self.assertFalse((root/'core/staging/install-1').exists())

    def test_junctions_outside_the_instance_are_not_followed_or_emptied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, outside = Path(tmp)/'mito', Path(tmp)/'host'
            root.mkdir()
            outside.mkdir()
            (outside/'big').write_bytes(b'x'*1000)
            (root/'small').write_bytes(b'x'*10)
            subprocess.run(['cmd', '/c', 'mklink', '/J', str(root/'link'), str(outside)], check=True, capture_output=True)
            self.assertEqual(tree_size(root), 10)
            (root/'home/tmp').mkdir(parents=True)
            subprocess.run(['cmd', '/c', 'mklink', '/J', str(root/'home/tmp/link'), str(outside)], check=True, capture_output=True)
            clean(root)
            self.assertTrue((outside/'big').exists())

    def test_bar_keeps_width_and_shows_small_shares(self):
        usage = {'total': 1000, 'used': 500, 'free': 500, 'mito': 2, 'temporary': 1}
        cells = bar(usage, 20)
        self.assertEqual(sum(cells), 20)
        self.assertGreaterEqual(cells[0], 1)
        self.assertGreaterEqual(cells[1], 1)
        self.assertEqual(sum(bar({'total': 1000, 'used': 500, 'free': 500}, 20)), 20)
        self.assertEqual(sum(bar({'total': 10, 'used': 10, 'free': 0, 'mito': 10, 'temporary': 10}, 20)), 20)

    def test_human_sizes(self):
        self.assertEqual(human(512), '512 B')
        self.assertEqual(human(1536), '1.5 KB')
        self.assertEqual(human(250*1024**3), '250 GB')


class StorageDialogTests(AsyncTestCase):
    async def test_clean_button_does_not_reach_the_app_handler(self):
        from unittest.mock import patch
        from mito.engine import Engine
        from mito.ui import StorageDialog, YitoApp
        with tempfile.TemporaryDirectory() as tmp, patch('mito.network.Network.check', return_value=True):
            root = Path(tmp)
            engine = Engine(root)
            engine.create_profile('one')
            (root/'core/staging/install-1').mkdir(parents=True, exist_ok=True)
            (root/'core/staging/install-1/part').write_bytes(b'x'*30)
            old(root/'core/staging/install-1')
            app = YitoApp(engine)
            async with app.run_test(size=(150, 45)) as pilot:
                await app.workers.wait_for_complete()
                app.open_storage()
                await app.workers.wait_for_complete()
                await pilot.pause()
                self.assertIsInstance(app.screen, StorageDialog)
                with patch.object(app, 'begin') as begin:
                    app.screen.query_one('#storage-clean').press()
                    await pilot.pause()
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    begin.assert_not_called()
                self.assertFalse(app.busy)
                self.assertFalse((root/'core/staging/install-1').exists())

    async def test_new_measurements_wait_instead_of_cancelling(self):
        # A cancelled worker makes workers.wait_for_complete() raise in every UI test
        # that finishes an operation while the startup measurement is running.
        import threading
        from unittest.mock import patch
        from mito.engine import Engine
        from mito.space import measure
        from mito.ui import YitoApp
        release, calls = threading.Event(), []

        def slow(root, cancelled):
            calls.append(root)
            release.wait(5)
            return measure(root, cancelled)

        with tempfile.TemporaryDirectory() as tmp, patch('mito.network.Network.check', return_value=True), \
             patch('mito.space.measure', side_effect=slow):
            engine = Engine(Path(tmp))
            engine.create_profile('one')
            app = YitoApp(engine)
            async with app.run_test(size=(150, 45)) as pilot:
                await pilot.pause()
                for _ in range(3):
                    app.measure_storage()
                release.set()
                for _ in range(100):
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    if not app.storage_measuring:
                        break
                self.assertFalse(app.storage_measuring)
                # The startup walk plus one for all the requests made during it.
                self.assertEqual(len(calls), 2)


if __name__ == '__main__':
    unittest.main()
