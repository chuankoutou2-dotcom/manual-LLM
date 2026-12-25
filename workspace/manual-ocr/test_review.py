"""承認画面からの要求と、ローカルの文章用 AI に渡す範囲を確認する。"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import requests

from test_reader import sample_docx, sample_image
from word_review import review_server


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.path = Path(tmp) / "手順書.docx"
        self.path.write_bytes(sample_docx(sample_image()))
        url = self.enterContext(review_server(self.path, True))
        self.base, key = url.split("/#")
        self.client = self.enterContext(requests.Session())
        self.client.trust_env = False
        self.client.headers.update({"Authorization": "Bearer " + key, "Origin": self.base})

    def post(self, route, data, status=200, headers=None):
        result = self.client.post(self.base + route, json=data, headers=headers, timeout=5)
        self.assertEqual(result.status_code, status)
        self.assertEqual(result.headers.get("Cache-Control"), "no-store")
        return result.json()

    def test_origin_and_authorization(self):
        for headers in ({"Authorization": None}, {"Authorization": "Bearer unknown"},
                        {"Origin": None}, {"Origin": "https://example.invalid"},
                        {"Host": "example.invalid"}, {"Content-Type": "text/plain"}):
            self.post("/document", {}, 403, headers)
        page = self.client.get(self.base + "/", timeout=5)
        self.assertNotIn("手順書.docx", page.content.decode())
        self.assertIn("frame-ancestors 'none'", page.headers["Content-Security-Policy"])
        data = self.post("/document", {})
        self.assertEqual(data["name"], self.path.name)
        self.assertEqual(len(data["paragraphs"]), 2)

    def test_approval(self):
        plan = self.post("/preview", {"changes": {"1": "変更案"}})
        token = plan["token"]
        self.post("/approve", {"token": token}, 422)
        self.post("/approve", {"token": token, "approve": 1}, 422)
        approved = {"token": token, "approve": True}
        for extra in ({"output": str(self.path)}, {"changes": {"1": "別の案"}}):
            self.post("/approve", {**approved, **extra}, 422)
        self.post("/approve", approved, 403, {"Origin": "https://example.invalid"})
        self.post("/cancel", {"token": token})
        self.post("/approve", approved, 422)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        next_plan = self.post("/preview", {"changes": {"1": "変更案2"}})
        approved["token"] = next_plan["token"]
        self.assertTrue(self.post("/approve", approved)["saved"])
        self.post("/approve", approved, 422)

    def test_model(self):
        with patch("local_models._request", side_effect=[
            {"models": [{"model": "qwen3:14b"}]},
            {"capabilities": ["completion"]},
            {"message": {"content": '{"text":"電源を入れる"}'}},
        ]) as request:
            result = self.post("/suggest", {"number": 1, "instruction": "短く"})
            self.assertEqual(result, {"text": "電源を入れる"})
            route, payload = request.call_args.args
            self.assertEqual(route, "/api/chat")
            self.assertEqual(payload["model"], "qwen3:14b")
            self.assertEqual(json.loads(payload["messages"][1]["content"]),
                             {"原文": "初期設定の手順", "修正依頼": "短く"})
            self.assertNotIn("tools", payload)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_remote_model_and_bad_reply(self):
        for responses in (
            [{"models": [{"model": "qwen3:14b", "remote_model": "cloud"}]}],
            [{"models": [{"model": "qwen3:14b"}]}, {"remote_host": "https://example.invalid"}],
            [{"models": [{"model": "qwen3:14b"}]}, {"capabilities": ["completion"]},
             {"message": {"content": '{"text":"案","approve":true}'}}],
        ):
            with patch("local_models._request", side_effect=responses) as request:
                self.post("/suggest", {"number": 1, "instruction": "短く"}, 422)
                self.assertEqual(request.call_count, len(responses))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_image_groups(self):
        from PIL import Image
        from word_images import encoded, png
        image = encoded(png(Image.new("RGB", (1100, 150), "blue")))
        group = {"numbers": [1, 2], "image": image}
        for bad in ([group, group], [{**group, "numbers":[1, 1]}],
                    [{**group, "numbers":[True]}], [{**group, "numbers":[3]}]):
            self.post("/preview", {"changes": {}, "imageGroups": bad}, 422)
        plan = self.post("/preview", {"changes": {}, "imageGroups": [group]})
        self.assertEqual([item["number"] for item in plan["images"]], [1, 2])
        self.assertEqual(plan["images"][0]["after"], plan["images"][1]["after"])
        self.assertEqual(plan["cleanup"]["removed"], 1)
        self.assertEqual([self.path], list(self.path.parent.iterdir()))
