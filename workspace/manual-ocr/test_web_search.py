"""外部に接続せず送信範囲・回数と検索結果の制限を検証する。"""
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

from fastapi import HTTPException

from operations import History
from web_search import Approvals, LIMIT, SECONDS, endpoint, load_endpoint


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))
        self.history = History(self.path)
        self.url = "https://example.invalid/search"
        self.gate = Approvals(self.url, self.history)
        self.query = "操作手順 E102"
        self.connection = self.enterContext(patch("web_search.HTTPSConnection"))
        self.request = self.connection.return_value.request
        self.response = self.connection.return_value.getresponse.return_value
        self.response.headers = Message()
        self.response.headers["Content-Type"] = "application/json; charset=utf-8"
        self.response.status = 200
        self.response.read.return_value = b'{"results":[{"title":"test","url":"https://example.invalid/a"}]}'

    def prepare(self):
        value = self.gate.handle("A", "prepare", {"query": self.query})
        self.assertEqual(value["destination"], self.url)
        return dict(token=value["token"], query=self.query, approve=True)

    def test_configuration(self):
        config = self.path/"web-search.json"
        with self.assertRaises(ValueError):
            load_endpoint(config)
        config.write_text('{"endpoint":"https://example.invalid/search"}')
        self.assertEqual(load_endpoint(config), self.url)
        for url in ("http://example.invalid/", "https://a@b/", self.url+"?q=secret",
                    self.url+"#a", self.url+"/../", "https://host:99999/", "https://host\\.invalid/"):
            with self.assertRaises(ValueError):
                endpoint(url)
        for action in ("prepare", "approve"):
            with self.assertRaises(HTTPException):
                Approvals("", self.history).handle("A", action, {"query": self.query})
        self.connection.assert_not_called()

    def test_cancel_expiry_and_session(self):
        body = self.prepare()
        with self.assertRaises(HTTPException):
            self.gate.handle("B", "approve", body)
        self.gate.handle("A", "cancel", {"token": body["token"]})
        with self.assertRaises(HTTPException):
            self.gate.handle("A", "approve", body)
        with patch("web_search.time.monotonic", side_effect=[0, SECONDS]):
            body = self.prepare()
            with self.assertRaises(HTTPException):
                self.gate.handle("A", "approve", body)
        self.connection.assert_not_called()

    def test_change_and_reject(self):
        old = self.prepare()
        self.prepare()
        with self.assertRaises(HTTPException):
            self.gate.handle("A", "approve", old)
        for change in (dict(query="追加"), dict(approve=1), dict(approve=False),
                       dict(url="https://other.invalid/"), dict(attachment="x")):
            body = self.prepare()
            with self.assertRaises(HTTPException):
                self.gate.handle("A", "approve", {**body, **change})
            with self.assertRaises(HTTPException):
                self.gate.handle("A", "approve", body)
        for query in ("", "a\nb", "a\u202eb", "x"*301):
            with self.assertRaises(HTTPException):
                self.gate.handle("A", "prepare", {"query": query})
        self.connection.assert_not_called()

    def test_only_once(self):
        body = self.prepare()
        self.connection.assert_not_called()

        def send(_):
            try:
                return self.gate.handle("A", "approve", body)["results"][0]["title"]
            except HTTPException:
                return "rejected"

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(send, range(2))), ["test", "rejected"])
        self.connection.assert_called_once_with("example.invalid", None, timeout=7)
        self.request.assert_called_once()
        method, path, data, headers = self.request.call_args.args
        self.assertEqual((method, path), ("POST", "/search"))
        self.assertEqual(parse_qs(data), {"q": [self.query], "format": ["json"]})
        self.assertEqual(set(headers), {"Content-Type", "Accept"})
        self.assertNotIn(self.query, str(self.history.read()))
        self.assertEqual(self.history.read()["rows"][0][1:], ("Web 検索", "成功"))

    def test_no_redirect_or_retry(self):
        for status, data in [(302, b""), (503, b""), (200, b"x"*(LIMIT+1)), (200, b"{}")]:
            self.response.status = status
            self.response.read.return_value = data
            body = self.prepare()
            for expected in (502, 409):
                with self.assertRaises(HTTPException) as err:
                    self.gate.handle("A", "approve", body)
                self.assertEqual(err.exception.status_code, expected)
        self.assertEqual(self.request.call_count, 4)
        self.assertEqual(self.history.read(result="失敗")["total"], 4)
