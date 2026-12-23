import os
import json
from pathlib import Path
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import urlopen
from urllib.error import HTTPError

from market_memory.app import Snapshot, server
from market_memory.edgar import DEMO, decode, fetch, concept_url


class SourceTests(unittest.TestCase):
    def test_release_embeds_exact_fixture(self):
        release = (Path(__file__).resolve().parents[1] / "release.html").read_text(encoding="utf-8")
        raw = release.split('<script type="application/json" id="fixture">')[1].split('</script>')[0]
        self.assertEqual(decode(raw), decode(DEMO.read_bytes()))


    @patch.dict(os.environ, {"SEC_USER_AGENT": ""})
    @patch("market_memory.edgar.urlopen")
    def test_no_unidentified_request(self, open_url):
        with self.assertRaisesRegex(ValueError, "SEC_USER_AGENT"):
            fetch("320193", "Assets")
        open_url.assert_not_called()

    def test_invalid_targets(self):
        for args in [("0000", "Assets"), ("test", "Assets"), ("3", "../foo"), ("2", "a?b")]:
            with self.assertRaises(ValueError):
                concept_url(*args)

    @patch.dict(os.environ, {"SEC_USER_AGENT": "Audit Test test@example.org"})
    @patch("market_memory.edgar.urlopen")
    def test_identified_single_request(self, open_url):
        data = json.loads(DEMO.read_bytes())[0]
        open_url.return_value.__enter__.return_value.read.return_value = json.dumps(data).encode()
        self.assertEqual(fetch("320193", data["tag"]), decode(DEMO.read_bytes())[0])
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, "https://data.sec.gov/api/xbrl/companyconcept/CIK0000320193/us-gaap/EarningsPerShareDiluted.json")
        self.assertIn("test@example.org", request.get_header("User-agent"))
        self.assertEqual(open_url.call_count, 1)
        with self.assertRaisesRegex(ValueError, "does not match"):
            fetch("320194", data["tag"])


class BrowserAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server(Snapshot(decode(DEMO.read_bytes()), demo=True), 0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_port}"
        cls.thread = Thread(target=cls.httpd.serve_forever)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.thread.join()
        cls.httpd.server_close()

    def read(self, path):
        with urlopen(self.base + path, timeout=3) as response:
            return response.read()

    def test_static_files_and_catalog(self):
        for url in ["/", "/style.css", "/app.js"]:
            self.assertTrue(self.read(url))
        self.assertEqual(len(json.loads(self.read("/api/catalog"))["series"]), 4)

    def test_initial_screen(self):
        result = json.loads(self.read("/api/audit?series=0&op=gte&threshold=5&cutoff=2020-01-01"))
        self.assertEqual(result["status"], "flipped")
        self.assertEqual(result["before"]["value"], "11.89")

    def test_malformed_request_does_not_expose_files(self):
        for path, code in [("/../README.md", 404), ("/api/audit", 400),
                           ("/api/audit?series=-1&op=gte&threshold=5&cutoff=2020-01-01", 400)]:
            with self.assertRaises(HTTPError) as caught:
                self.read(path)
            self.assertEqual(caught.exception.code, code)
            caught.exception.close()
