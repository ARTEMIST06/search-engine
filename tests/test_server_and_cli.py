import json
import os
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from search_engine.cli import main as cli_main
from search_engine.corpus import build_sample_index
from search_engine.server import make_handler


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(build_sample_index()))
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get_json(self, path):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}{path}", timeout=5) as resp:
            return resp.status, json.loads(resp.read())

    def test_health(self):
        status, payload = self.get_json("/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload["documents"], 8)

    def test_search_endpoint(self):
        status, payload = self.get_json("/search?q=python+programming")
        self.assertEqual(status, 200)
        self.assertTrue(payload["results"])
        self.assertIn("python-programming", payload["results"][0]["url"])
        self.assertGreater(payload["results"][0]["score"], 0)

    def test_unknown_path_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get_json("/nope")
        self.assertEqual(ctx.exception.code, 404)


class TestCli(unittest.TestCase):
    def test_index_sample_then_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            index_path = os.path.join(tmp, "index.json")
            self.assertEqual(
                cli_main(["--index", index_path, "index-sample"]), 0)
            self.assertTrue(os.path.exists(index_path))
            self.assertEqual(
                cli_main(["--index", index_path, "search", "ocean currents"]), 0)


if __name__ == "__main__":
    unittest.main()
