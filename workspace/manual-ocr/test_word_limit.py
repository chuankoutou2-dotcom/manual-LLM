"""Word だけ64 MiBを許す境界と各読み取り経路の整合を確認する。"""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from docx import Document
import requests

import manual_search
import reader
from start_ui import local_reader
from word_document import _read, Review


class WordLimitTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "容量.DOCX"

    def test_boundary(self):
        self.assertEqual(reader.byte_limit(".DOCX"), 64 * 1024**2)
        for suffix in (".pdf", ".pptx", ".png", ".jpeg", ".jpg"):
            self.assertEqual(reader.byte_limit(suffix), 50 * 1024**2)
        with self.path.open("wb") as f:
            f.truncate(64 * 1024**2)
        self.assertEqual(len(_read(self.path)), self.path.stat().st_size)
        with self.path.open("ab") as f:
            f.write(b"x")
        with self.assertRaisesRegex(ValueError, "64 MiB"):
            Review(self.path)

    def test_reader_search_and_upload(self):
        # 小さな合成文書を境界にして各経路の > と >= の取り違えも検出する。
        doc = Document()
        doc.add_heading("設定", 1)
        doc.add_paragraph("手順")
        stream = BytesIO()
        doc.save(stream)
        data = stream.getvalue()
        self.path.write_bytes(data)
        with patch("reader.MAX_WORD_BYTES", len(data)), patch("reader.MAX_BYTES", len(data)-1):
            self.assertEqual(len(Review(self.path).sections), 1)
            self.assertIn("手順", reader.extract(data, ".DOCX"))
            self.assertEqual(len(list(manual_search.passages(self.path))), 2)
            with self.assertRaises(ValueError):
                reader.extract(data + b"x", ".docx")
            with local_reader() as (url, key), requests.Session() as client:
                client.trust_env = False
                client.headers["Authorization"] = "Bearer " + key
                for name, payload, expected in [("a.DOCX", data, 200), ("a.docx", data+b"x", 413),
                                                 ("a.pdf", data, 413)]:
                    res = client.put(url+"/process", headers={"X-Filename": name}, data=payload, timeout=10)
                    self.assertEqual(res.status_code, expected)
