from pathlib import Path
import ssl
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from mito import trust
from mito.engine import Engine
from mito.storage import YitoError, write_json


def verify_error(code, message='unable to get local issuer certificate'):
    error = ssl.SSLCertVerificationError(1, message)
    error.verify_code, error.verify_message = code, message
    return error


class TrustTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.engine = Engine(self.root)
        self.engine.initialize()

    def test_normalize_keeps_https_origins_only(self):
        self.assertEqual(trust.normalize(['repo1.maven.org', 'https://Repo1.Maven.org/maven2/', 'https://nexus.example:8443/x']),
                         ['https://repo1.maven.org', 'https://nexus.example:8443'])
        for bad in (['http://repo.example'], ['https://user:pass@repo.example'], ['https://a b'],
                    [''], [3], 'https://repo.example', ['https://repo.example:99999']):
            with self.subTest(bad=bad), self.assertRaises(YitoError):
                trust.normalize(bad)

    def test_profile_validates_trust(self):
        self.engine.save_profile('p', {'workspace': 'p', 'apps': [], 'env': {}, 'trust': ['repo.example']})
        self.assertEqual(self.engine.profile('p')['trust'], ['https://repo.example'])
        self.engine.save_profile('p', {'workspace': 'p', 'apps': [], 'env': {}, 'trust': ['http://repo.example']})
        with self.assertRaises(YitoError):
            self.engine.profile('p')

    def test_proxy_route_follows_config_and_no_proxy(self):
        (self.root / 'config.properties').write_text(
            'https_proxy=http://proxy.example:3128\nno_proxy=.interno.example\n', encoding='utf-8')
        with patch.dict('os.environ', {}, clear=True):
            self.assertEqual(trust.proxy_for(self.root, 'repo1.maven.org'), ('proxy.example', 3128))
            self.assertIsNone(trust.proxy_for(self.root, 'nexus.interno.example'))
        (self.root / 'config.properties').write_text('https_proxy=\n', encoding='utf-8')
        with patch.dict('os.environ', {'HTTPS_PROXY': 'http://host-proxy:8080'}, clear=True):
            # Una clave vacía en config.properties fuerza la conexión directa, como en las descargas.
            self.assertIsNone(trust.proxy_for(self.root, 'repo1.maven.org'))

    def test_check_classifies_trusted_untrusted_incomplete_and_errors(self):
        root_ca = trust.Certificate(b'root', subject='CN=Proxy CA', issuer='CN=Proxy CA', expires='2031-01-01', self_signed=True)
        intermediate = trust.Certificate(b'inter', subject='CN=Inter', issuer='CN=Hidden root')
        leaf = trust.Certificate(b'leaf')
        with patch('mito.trust.handshake', return_value=[leaf, root_ca]):
            self.assertEqual(trust.check(self.root, 'https://ok.example').state, 'trusted')
        with patch('mito.trust.handshake', side_effect=[verify_error(20), [leaf, root_ca]]), \
                patch('mito.trust.describe', side_effect=lambda chain, run=None: chain):
            result = trust.check(self.root, 'https://inspected.example')
        self.assertEqual((result.state, result.root), ('untrusted', root_ca))
        with patch('mito.trust.handshake', side_effect=[verify_error(20), [leaf, intermediate]]), \
                patch('mito.trust.describe', side_effect=lambda chain, run=None: chain):
            result = trust.check(self.root, 'https://partial.example')
        self.assertEqual((result.state, result.root), ('incomplete', None))
        # Un nombre que no coincide no se arregla instalando una raíz.
        with patch('mito.trust.handshake', side_effect=verify_error(62, 'hostname mismatch')):
            self.assertEqual(trust.check(self.root, 'https://other.example').state, 'error')
        with patch('mito.trust.handshake', side_effect=OSError('unreachable')):
            self.assertEqual(trust.check(self.root, 'https://down.example').state, 'error')

    def test_install_and_remove_only_roots_installed_by_mito(self):
        calls = []

        def run(argv, **kwargs):
            calls.append(argv)
            if '-addstore' in argv:
                self.assertTrue(Path(argv[-1]).read_bytes() == b'root')
            return subprocess.CompletedProcess(argv, 0, 'ok', '')
        root_ca = trust.Certificate(b'root', subject='CN=Proxy CA', self_signed=True)
        trust.install(self.root, 'https://inspected.example', root_ca, run=run)
        self.assertEqual(calls[0][1:3], ['-user', '-addstore'])
        self.assertEqual(calls[0][3], 'Root')
        self.assertFalse(any((self.root / 'core/staging').glob('*.cer')))
        record = trust.installed(self.root)[root_ca.sha1]
        self.assertEqual((record['subject'], record['sha256'], record['url']),
                         ('CN=Proxy CA', root_ca.sha256, 'https://inspected.example'))
        with self.assertRaises(YitoError):
            trust.remove(self.root, 'F' * 40, run=run)
        trust.remove(self.root, root_ca.sha1, run=run)
        self.assertEqual(calls[-1][1:5], ['-user', '-delstore', 'Root', root_ca.sha1])
        self.assertEqual(trust.installed(self.root), {})
        with self.assertRaises(YitoError):
            trust.install(self.root, 'https://x.example', trust.Certificate(b'inter'), run=run)

    def test_cancelled_windows_prompt_records_nothing(self):
        def run(argv, **kwargs):
            return subprocess.CompletedProcess(argv, 1, 'CertUtil: The operation was canceled by the user.', '')
        with self.assertRaises(YitoError):
            trust.install(self.root, 'https://x.example', trust.Certificate(b'root', self_signed=True), run=run)
        self.assertEqual(trust.installed(self.root), {})

    def test_trust_travels_in_export_and_reaches_import_review(self):
        from mito.profile_transfer import export_profile, import_profile
        self.engine.save_profile('source', {'workspace': 'source', 'apps': [], 'env': {},
                                            'trust': ['https://repo1.maven.org']})
        path = export_profile(self.engine, 'source', self.root / 'source.mito.json', log=lambda _: None)
        seen = []

        def review(records, items=(), env=(), trust=(), inactive=()):
            seen.append(list(trust))
            return True
        with patch('mito.terminal.prepare'):
            import_profile(self.engine, path, 'copy', review, log=lambda _: None)
        self.assertEqual(seen, [['https://repo1.maven.org']])
        self.assertEqual(self.engine.profile('copy')['trust'], ['https://repo1.maven.org'])


if __name__ == '__main__':
    unittest.main()
