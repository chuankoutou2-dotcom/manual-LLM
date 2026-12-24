"""既存のローカル Ollama のみを使う。取得や起動は行わない。"""
from http.client import HTTPConnection, HTTPException
import json

PORT = 11434
VISION = "qwen3-vl:8b"
TEXT = "qwen3:14b"
MODELS = (VISION, TEXT)


def _metadata(path, model=None):
    # ループバックに直接接続する。プロキシやリダイレクトを使わない。
    connection = HTTPConnection("127.0.0.1", PORT, timeout=10)
    try:
        if model is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, json.dumps({"model": model}),
                               {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Ollama の設定を確認できません（{path} HTTP {response.status}）。")
        result = json.loads(response.read())
        if not isinstance(result, dict):
            raise ValueError("Ollama の応答形式が不正です。")
        return result
    except (OSError, HTTPException, json.JSONDecodeError) as error:
        raise ValueError("この PC の Ollama に接続できないか、応答を読み取れません。") from error
    finally:
        connection.close()


def settings():
    entries = _metadata("/api/tags").get("models")
    if not isinstance(entries, list):
        raise ValueError("Ollama のモデル一覧を取得できません。")
    available = {m.get("model"): m for m in entries if isinstance(m, dict)}
    missing = [name for name in MODELS if name not in available]
    if missing:
        raise ValueError("未配置のモデルがあります。自動取得せず終了します。 " + ", ".join(missing))
    for name in MODELS:
        entry = available[name]
        if entry.get("remote_host") or entry.get("remote_model"):
            raise ValueError(f"{name} は外部接続モデルのため使用できません。")
        info = _metadata("/api/show", name)
        if info.get("remote_host") or info.get("remote_model"):
            raise ValueError(f"{name} は外部接続モデルのため使用できません。")
        capabilities = info.get("capabilities")
        if not isinstance(capabilities, list) or "completion" not in capabilities:
            raise ValueError(f"{name} の文章生成機能を確認できません。")
        if name == VISION and "vision" not in capabilities:
            raise ValueError(f"{name} の画像入力機能を確認できません。")
    return {
        "OLLAMA_BASE_URL": f"http://127.0.0.1:{PORT}",
        "OLLAMA_API_CONFIGS": json.dumps({"0": {"model_ids": MODELS}}),
        "MODEL_ORDER_LIST": json.dumps(MODELS),
        "DEFAULT_MODELS": VISION,
    }
