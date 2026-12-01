import http.server
import json
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

from mito.network import Network, intercept, opener, proxy_environment
from mito.storage import YitoError


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def config(self, text):
        (self.root/'config.properties').write_text(text, encoding='utf-8')

    def test_proxy_routing_and_explicit_empty(self):
        self.config('http_proxy=http://proxy.example:8080\nhttps_proxy=\nno_proxy=localhost')
        env = proxy_environment(self.root, {'http_proxy':'old', 'HTTPS_PROXY':'old'})
        self.assertEqual(env['HTTP_PROXY'], 'http://proxy.example:8080')
        self.assertEqual(env['HTTPS_PROXY'], '')
        self.assertNotIn('http_proxy', env)
        client = opener(self.root, env)
        proxy = next(h for h in client.handlers if hasattr(h, 'proxies'))
        self.assertEqual(proxy.proxies['http'], 'http://proxy.example:8080')
        self.assertEqual(proxy.proxies['no'], 'localhost')
        self.config('http_proxy=http://user:secret@proxy.example')
        with self.assertRaises(YitoError):
            proxy_environment(self.root, {})

    def test_portal_post_hidden_fields_and_independent_connectivity(self):
        state = {'authenticated':False, 'posts':0}
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                if self.path == '/login':
                    self.send_response(200); self.end_headers()
                    self.wfile.write(b'<form action="/login"><input name="token" value="abc"><input name="password" type="password"></form>')
                elif self.path == '/redirect':
                    self.send_response(302); self.send_header('Location','/login'); self.end_headers()
                else:
                    self.send_response(204 if state['authenticated'] else 200); self.end_headers()
            def do_POST(self):
                fields = urllib.parse.parse_qs(self.rfile.read(int(self.headers['Content-Length'])).decode())
                state['posts'] += 1
                state['authenticated'] = fields == {'token':['abc'], 'username':['test-user'], 'password':['test-password'], 'extra':['value']}
                self.send_response(302); self.send_header('Location','/check'); self.end_headers()
        server = http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        url = f'http://127.0.0.1:{server.server_port}'
        self.config(f'http_proxy=\nhttps_proxy=\nno_proxy=127.0.0.1\nnetwork.check_url={url}/check\nnetwork.timeout_seconds=1\nenable_proxy_authentication=true\nproxy_authentication_url={url}/login\nproxy_authentication_form_field.extra=value')
        network = Network(self.root)
        self.assertFalse(network.check())
        with self.assertRaises(YitoError):
            network.authenticate('test-user','test-password')
        self.assertEqual(state['posts'], 0)
        with (self.root/'config.properties').open('a') as f:
            f.write('\nproxy_authentication_require_https=false')
        network = Network(self.root)
        self.assertTrue(network.authenticate('test-user','test-password'))
        self.assertEqual(state['posts'], 1)
        network.url = url + '/redirect'
        self.assertFalse(network.check())
        for path in self.root.rglob('*'):
            if path.is_file():
                self.assertNotIn('test-password',path.read_text())

    def test_portal_url_is_rediscovered_because_saved_redirects_expire(self):
        # Portals put a per-session token in the redirect; the saved URL answers 400.
        state = {'authenticated':False, 'session':0, 'posts':[]}
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                path, _, query = self.path.partition('?')
                if state['authenticated']:
                    self.send_response(204); self.end_headers()
                elif path == '/check':
                    state['session'] += 1
                    self.send_response(302); self.send_header('Location', f'/portal?magic={state["session"]}'); self.end_headers()
                elif path == '/portal' and query == f'magic={state["session"]}':
                    self.send_response(302); self.send_header('Location', f'/fgtauth?{query}'); self.end_headers()
                elif path == '/fgtauth' and query == f'magic={state["session"]}':
                    self.send_response(200); self.end_headers()
                    self.wfile.write(f'<form action="/"><input type="hidden" name="magic" value="{state["session"]}"><input name="username"><input name="password" type="password"></form>'.encode())
                else:
                    self.send_response(400); self.end_headers()
            def do_POST(self):
                fields = urllib.parse.parse_qs(self.rfile.read(int(self.headers['Content-Length'])).decode())
                state['posts'].append(fields)
                state['authenticated'] = fields == {'magic':[str(state['session'])], 'username':['test-user'], 'password':['test-password']}
                self.send_response(200); self.end_headers()
        server = http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        url = f'http://127.0.0.1:{server.server_port}'
        self.config(f'http_proxy=\nhttps_proxy=\nno_proxy=127.0.0.1\nnetwork.check_url={url}/check\nnetwork.timeout_seconds=1\nenable_proxy_authentication=true\nproxy_authentication_require_https=false\nproxy_authentication_url={url}/portal?magic=expired')
        network = Network(self.root)
        self.assertTrue(network.authenticate('test-user','test-password'))
        self.assertEqual(len(state['posts']), 1)
        for path in self.root.rglob('*'):
            if path.is_file():
                self.assertNotIn('test-password',path.read_text())

    def test_failed_portal_login_is_logged_without_secrets(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                self.send_response(400); self.end_headers()
        server = http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        url = f'http://127.0.0.1:{server.server_port}'
        self.config(f'http_proxy=\nhttps_proxy=\nno_proxy=127.0.0.1\nnetwork.check_url={url}/check\nnetwork.timeout_seconds=1\nenable_proxy_authentication=true\nproxy_authentication_require_https=false\nproxy_authentication_url={url}/portal?magic=secret-token')
        self.assertFalse(Network(self.root).authenticate('test-user','test-password'))
        logs = ''.join(path.read_text() for path in self.root.rglob('*') if path.is_file() and path.name != 'config.properties')
        self.assertIn('Portal page unavailable', logs)
        self.assertNotIn('secret-token', logs)
        self.assertNotIn('test-password', logs)

    def test_interceptor_cancellation_offline_and_success(self):
        with patch('mito.network.Network') as cls, patch('mito.network.prompt_credentials', return_value=None) as prompt:
            network = cls.return_value
            network.check.return_value = False
            network.local_network.return_value = True
            network.enabled = True
            self.assertIsNone(intercept(self.root))
            prompt.assert_called_once()
            network.authenticate.assert_not_called()
            prompt.reset_mock()
            network.check.return_value = True
            intercept(self.root)
            prompt.assert_not_called()
            network.check.return_value = False
            network.local_network.return_value = False
            intercept(self.root)
            prompt.assert_not_called()
            network.local_network.return_value = True
            credentials = {'username':'test','password':'secret'}
            prompt.return_value = credentials
            intercept(self.root)
            network.authenticate.assert_called_once_with('test','secret')
            self.assertEqual(credentials,{})

    def test_summary_reports_route_latency_and_normalized_adapters(self):
        from types import SimpleNamespace
        from mito import network as module
        self.config('https_proxy=http://proxy.example:8080\nno_proxy=localhost')
        single = {'alias': 'Wi-Fi', 'description': 'WLAN', 'ipv4': '192.168.1.5/24', 'ipv6': None,
                  'gateway': '192.168.1.1', 'dns': ['1.1.1.1'], 'mac': 'AA', 'speed': '300 Mbps'}
        run = lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=json.dumps(single))
        network = Network(self.root)
        # A failed sample reads only its start time.
        ticks = iter([0.0, 0.010, 1.0, 2.0, 2.020])
        with patch.object(Network, 'check', side_effect=[True, False, True]):
            self.assertEqual(module.latency(network, clock=lambda: next(ticks)), [10, 20])
        with patch.object(Network, 'check', return_value=True):
            info = module.summary(self.root, network, run=run)
        self.assertEqual(info['proxy'], 'http://proxy.example:8080')
        self.assertTrue(info['configured'])
        self.assertIsNone(info['system'])  # The fake output carries no proxy URL.
        self.assertEqual(len(info['latency']), 3)
        self.assertEqual(info['adapters'], [dict(single, ipv4=['192.168.1.5/24'], ipv6=[], gateway=['192.168.1.1'])])
        # An explicit empty key suppresses the inherited proxy, as for downloads.
        self.config('https_proxy=')
        with patch.object(Network, 'check', return_value=False):
            info = module.summary(self.root, Network(self.root), run=lambda *a, **k: SimpleNamespace(returncode=1, stdout=''))
        self.assertEqual((info['proxy'], info['latency'], info['adapters']), ('', [], []))

    def test_powershell_scripts_go_as_argument_not_stdin(self):
        # '-Command -' drops multi-line blocks silently (empty output, exit code 0).
        from types import SimpleNamespace
        from mito import network as module
        calls = []
        def run(args, **kwargs):
            calls.append((args, kwargs))
            return SimpleNamespace(returncode=0, stdout='{"url":"http://proxy.example:8080","source":"pac","override":""}')
        with patch('os.name', 'nt'):
            self.assertEqual(module.system_proxy('https://check.example/', run)['url'], 'http://proxy.example:8080')
            module.adapters(run)
        for args, kwargs in calls:
            self.assertNotEqual(args[-1], '-')
            self.assertIn('ConvertTo-Json', args[-1])
            self.assertNotIn('input', kwargs)
            self.assertEqual(kwargs['errors'], 'replace')
