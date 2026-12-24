"""ローカルモデルが不足しているときは取得も推論も行わない。"""
import unittest
from unittest.mock import patch

import local_models


class ModelTests(unittest.TestCase):
    def test_missing(self):
        with patch("local_models._metadata", return_value={"models": [{"model": "qwen3:14b"}]}) as read:
            with self.assertRaisesRegex(ValueError, "qwen3-vl:8b"):
                local_models.settings()
            read.assert_called_once_with("/api/tags")

    def test_no_vision(self):
        models = [{"model": name} for name in local_models.MODELS]
        with patch("local_models._metadata", side_effect=[{"models": models}, {"capabilities": ["completion"]}]):
            with self.assertRaisesRegex(ValueError, "画像入力"):
                local_models.settings()

    def test_remote_alias(self):
        models = [{"model": name, "remote_host": "https://example.invalid"} for name in local_models.MODELS]
        with patch("local_models._metadata", return_value={"models": models}) as read:
            with self.assertRaisesRegex(ValueError, "外部接続"):
                local_models.settings()
            read.assert_called_once_with("/api/tags")
