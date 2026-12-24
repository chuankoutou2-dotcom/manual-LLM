"""実際の Open WebUI と模擬 Ollama の間で、モデル選択と転送内容を確認する。"""
from base64 import b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread
from unittest.mock import patch

import check_webui
import local_models
from test_reader import sample_image


class TestOllama(BaseHTTPRequestHandler):
    def reply(self, payload):
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/tags":
            names = ["other:1b", "qwen3:14b", "qwen3-vl:8b"]
            self.reply({"models": [{"name": n, "model": n} for n in names]})
        elif self.path == "/api/ps":
            self.reply({"models": []})
        else:
            self.send_error(404)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        model = data.get("model")
        if self.path == "/api/show":
            caps = ["completion"]
            if model == "qwen3-vl:8b":
                caps.append("vision")
            self.reply({"capabilities": caps})
        elif self.path == "/api/chat":
            self.server.calls.append(data)
            self.reply({"model": model, "done": True,
                        "message": {"role": "assistant", "content": "test " + model}})
        else:
            self.send_error(404)


def verify(client, base, calls):
    config = client.get(base + "/api/config", timeout=10).json()
    models = client.get(base + "/api/models", timeout=15).json()["data"]
    ids = [model["id"] for model in models]
    if ids != ["qwen3-vl:8b", "qwen3:14b"] or config["default_models"] != ids[0]:
        raise ValueError(f"モデルの一覧または初期選択が異なります {ids}")
    image = b64encode(sample_image()).decode()
    for model in ids:
        content = "文章を校正してください"
        if model == "qwen3-vl:8b":
            content = [{"type": "text", "text": "画像を説明してください"},
                       {"type": "image_url", "image_url": {"url": "data:image/png;base64," + image}}]
        payload = {"model": model, "stream": False, "messages": [{"role": "user", "content": content}]}
        response = client.post(base + "/api/chat/completions", json=payload, timeout=30)
        response.raise_for_status()
        if response.json()["choices"][0]["message"]["content"] != "test " + model:
            raise ValueError("選択したモデルからの応答を確認できません。")
    if [call["model"] for call in calls] != ids:
        raise ValueError("想定外のモデル呼び出しがありました。")
    if calls[0]["messages"][-1].get("images") != [image] or calls[1]["messages"][-1].get("images"):
        raise ValueError("画像の受け渡しが想定と異なります。")
    print("モデル一覧、初期選択、画像と文章の送信先 OK")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), TestOllama) as server:
        server.calls = []
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(local_models, "PORT", server.server_port):
                check_webui.main(lambda client, base: verify(client, base, server.calls))
        finally:
            server.shutdown()
            thread.join()
