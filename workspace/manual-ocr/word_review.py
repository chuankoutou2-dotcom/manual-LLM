"""1つの Word 文書の修正案を同じ PC のブラウザで確認し、承認後に別名保存する。"""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sys
from threading import Event, Lock, Thread

from operations import History, STATE
import local_models
import reader
import word_images as pictures
from word_document import Review, validate_text

ASSETS = {
    "/": ("index.html", "text/html"),
    "/review.css": ("review.css", "text/css"),
    "/review.js": ("review.js", "text/javascript"),
}


def dispatch(review, ai, path, data):
    if not isinstance(data, dict):
        raise ValueError("要求の形式が不正です。")
    if path == "/document" and not data:
        return {"name": review.path.name, "paragraphs": list(review.items.values()), "ai": ai,
                "sections": [{"number": s.number, "level": s.level, "title": s.title}
                             for s in review.sections.values()],
                "images": [{"number": n, "paragraph": item["paragraph"]}
                           for n, item in review.images.items()]}
    if path == "/measure" and set(data) == {"number"}:
        return review.pages(data["number"])
    if path == "/paginate" and set(data) == {"number", "target"} and type(data["target"]) is int:
        return review.pages(data["number"], target=data["target"])
    if path in ("/image", "/thumbnail", "/ocr") and set(data) == {"number"}:
        image = pictures.original(review, data["number"])
        if path == "/ocr":
            reader.check_languages()
            return {"text": reader.ocr(image)}
        if path == "/thumbnail":
            image.thumbnail((144, 96))
        return {"image": pictures.encoded(pictures.png(image))}
    if path == "/fit" and set(data) == {"number", "image"}:
        n = data["number"]
        if type(n) is not int or n not in review.images:
            raise ValueError("画像番号が不正です。")
        return {"image": pictures.encoded(pictures.fit(review.images[n], data["image"]))}
    if path == "/ask" and ai and set(data) == {"number", "question"}:
        image = pictures.original(review, data["number"])
        return {"text": local_models.ask_image(pictures.encoded(pictures.png(image)), data["question"])}
    if path == "/suggest" and ai and set(data) == {"number", "instruction"}:
        n, instruction = data["number"], data["instruction"]
        if type(n) is not int or n not in review.items:
            raise ValueError("編集できない段落です。")
        if not isinstance(instruction, str) or not instruction.strip() or len(instruction) > 500:
            raise ValueError("修正の依頼を1〜500文字で入力してください。")
        text = local_models.suggest_revision(review.items[n]["text"], instruction)
        validate_text(text, n)
        return {"text": text}
    if path == "/preview" and set(data) == {"changes", "imageGroups"}:
        # 共有する入力データは一度だけ受け取り、表示枠ごとの処理は既存の確認処理に任せる。
        images = {}
        if not isinstance(data["imageGroups"], list):
            raise ValueError("画像の指定が不正です。")
        for group in data["imageGroups"]:
            if (not isinstance(group, dict) or set(group) != {"numbers", "image"}
                    or not isinstance(group["numbers"], list) or not group["numbers"]):
                raise ValueError("一括変更の指定が不正です。")
            for n in group["numbers"]:
                if type(n) is not int or n not in review.images or str(n) in images:
                    raise ValueError("一括変更に重複または無効な画像番号があります。")
                images[str(n)] = group["image"]
        return review.preview(data["changes"], images)
    if path == "/preview" and set(data) in ({"changes"}, {"changes", "images"}):
        return review.preview(data["changes"], data.get("images"))
    if path == "/cancel" and set(data) == {"token"}:
        return review.finish(data["token"], False)
    if path == "/approve" and set(data) == {"token", "approve"} and data["approve"] is True:
        return review.finish(data["token"], True)
    raise ValueError("操作を確認できませんでした。")


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *args):
        pass

    def send_body(self, body, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def reply(self, data, status=200):
        self.send_body(json.dumps(data).encode(), "application/json", status)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host or self.path not in self.server.assets:
            self.reply({"error": "ページが見つかりません。"}, 404)
            return
        name, mime = self.server.assets[self.path]
        self.send_body((Path(__file__).parent / "review" / name).read_bytes(), mime)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host
                or self.headers.get("Origin") != "http://" + self.server.host
                or self.headers.get_content_type() != "application/json"
                or not secrets.compare_digest(self.headers.get("Authorization", "").encode(),
                                              self.server.authorization)):
            self.reply({"error": "起動時に表示された専用のアドレスから開き直してください。"}, 403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            limit = 16 if self.path in ("/preview", "/fit") else 1
            if not 0 < size <= limit * 1024 * 1024:
                self.reply({"error": "変更量を減らしてください。"}, 413)
                return
            data = json.loads(self.rfile.read(size))
            # 同時に届いた要求も1件ずつ処理し、同じ承認を二度使わせない。
            with self.server.lock:
                result = self.server.action(self.path, data)
        except (json.JSONDecodeError, UnicodeError, RecursionError):
            self.reply({"error": "入力を読み取れません。"}, 400)
        except ValueError as error:
            self.reply({"error": str(error)}, 422)
        except OSError:
            self.reply({"error": "原本と保存先の権限、空き容量、作成済みのファイルを確認してください。"}, 409)
        except Exception:
            self.reply({"error": "処理が中断されました。原本と保存先を確認してください。"}, 500)
        else:
            self.reply(result)


@contextmanager
def review_server(path, ollama=False, history=None):
    if path is None:
        yield None
        return
    history = history or History()
    with history.track("document"):
        review = Review(path)

    def execute(route, data):
        event = route.removeprefix("/") if route in {
            "/measure", "/paginate", "/ocr", "/ask", "/suggest", "/preview", "/cancel", "/approve"
        } else None
        if route == "/approve" and review.pending:
            if review.pending.layout is not None:
                event = "layout"
            elif review.pending.images:
                event = "replace"
        with history.track(event):
            return dispatch(review, ollama, route, data)

    with local_page(review, ASSETS, execute) as url:
        yield url


@contextmanager
def local_page(state, assets, action):
    """画面ごとに独立した鍵・要求処理・承認状態を用意する。"""
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.host = f"127.0.0.1:{server.server_port}"
        server.assets = assets
        server.action = action
        server.lock = Lock()
        key = secrets.token_urlsafe(32)
        server.authorization = f"Bearer {key}".encode()
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            # フラグメントは HTTP の URL に含まれない。チャット画面には渡さない。
            yield f"http://{server.host}/#{key}"
        finally:
            server.shutdown()
            thread.join()
            # 書き込みを開始していれば、ファイルの照合が終わるまで待つ。
            with server.lock:
                state.pending = None


def show_link(url):
    if url:
        print("Word の修正と承認（このアドレスは共有しないでください）", url, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=Path)
    parser.add_argument("--ollama", action="store_true", help="同じ PC の Qwen3 14B で修正案を作る")
    args = parser.parse_args()
    try:
        with review_server(args.document, args.ollama, History(STATE)) as url:
            show_link(url)
            Event().wait()
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        pass
