import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from start_gui import LocalServer


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = LocalServer(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request(self, method, path='/', data=None, token=True, origin=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['X-Scan-Token'] = self.server.token
        if origin:
            headers['Origin'] = origin
        body = json.dumps(data).encode('utf-8') if data is not None else None
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        status, body = response.status, response.read().decode('utf-8')
        connection.close()
        return status, body

    def test_page_includes_local_config(self):
        status, body = self.request('GET')
        self.assertEqual(status, 200)
        self.assertIn(self.server.token, body)
        self.assertNotIn('__APP_CONFIG__', body)
        self.assertIn('开始分析', body)

    def test_real_scan_from_http(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'sample.bin').write_bytes(b'x' * 100)
            status, body = self.request('POST', '/api/scan', {'path': directory, 'metric': 'apparent'})
            report = json.loads(body)
            self.assertEqual(status, 200)
            self.assertEqual(report['total_bytes'], 100)
            self.assertEqual(report['top_files'][0]['bytes'], 100)

    def test_invalid_path_returns_error(self):
        status, body = self.request('POST', '/api/scan', {'path': ''})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)['error']['code'], 'INVALID_PATH')

    def test_missing_token_rejected(self):
        self.assertEqual(self.request('POST', '/api/scan', {'path': '.'}, token=False)[0], 403)

    def test_external_origin_rejected(self):
        self.assertEqual(self.request('POST', '/api/scan', {'path': '.'}, origin='https://example.com')[0], 403)

    def test_concurrent_scan_rejected(self):
        self.server.scan_lock.acquire()
        try:
            self.assertEqual(self.request('POST', '/api/scan', {'path': '.'})[0], 409)
        finally:
            self.server.scan_lock.release()

    def test_unknown_fields_rejected(self):
        self.assertEqual(self.request('POST', '/api/scan', {'path': '.', 'command': 'bad'})[0], 400)

    def test_source_files_are_not_exposed(self):
        self.assertEqual(self.request('GET', '/scripts/disk_diagnose.py')[0], 404)


if __name__ == '__main__':
    unittest.main(verbosity=2)
