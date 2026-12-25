"""実際の改ページを使って項目の選択、確認、取り消し、別名保存を試す。"""
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document
from docx.shared import Inches
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from word_document import Review
from word_images import png
from word_review import review_server


def manual(path):
    doc = Document()
    doc.add_heading("準備", 1)
    doc.add_paragraph("機器の電源を入れます。")
    heading = doc.add_heading("初期設定", 1)
    heading.paragraph_format.page_break_before = True
    doc.add_paragraph("設定画面を開きます。")
    doc.add_heading("言語の変更", 2)
    for color in ("teal", "navy"):
        doc.add_picture(BytesIO(png(Image.new("RGB", (300, 400), color))), height=Inches(4.6))
    doc.add_heading("動作確認", 1).paragraph_format.page_break_before = True
    doc.add_paragraph("ここは変更しません。")
    doc.save(path)


def check(browser, width):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "操作マニュアル.docx"
        manual(path)
        original = path.read_bytes()
        with review_server(path) as url:
            page = browser.new_page(viewport={"width": width, "height": 940})
            page.set_default_timeout(120000)
            page.goto(url)
            page.fill("#after", "校正中")
            page.click("#pages")
            expect(page.locator("#layoutWarning")).to_be_visible()
            expect(page.locator("#paginate")).to_be_hidden()
            page.click("#texts")
            page.click("#undo")
            page.click("#pages")
            page.locator("#sections button").nth(1).click()
            expect(page.locator("#sectionRange")).to_contain_text("動作確認")
            page.click("#measure")
            expect(page.locator("#measured")).to_contain_text("2ページ（", timeout=60000)
            page.fill("#targetPages", "1")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.click("#paginate")
            expect(page.locator("#diff")).to_contain_text("1ページ（", timeout=120000)
            expect(page.locator("#diff")).to_contain_text("2か所を元の")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if width == 1280:
                page.click("#cancel")
                assert list(path.parent.iterdir()) == [path]
                page.click("#paginate")
            page.click("#approve")
            expect(page.locator("#success")).to_contain_text("1ページに調整", timeout=30000)
            assert path.read_bytes() == original
            assert Path(page.locator("#saved dd").first.inner_text()).read_bytes() == original
            result = Review(page.locator("#saved dd").last.inner_text())
            assert result.pages(3)["before"]["count"] == 1
            page.close()
            print(width, "画像入り項目の選択、2→1ページへの調整、保存後の実測 OK")


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        try:
            for width in (1280, 390):
                check(browser, width)
        finally:
            browser.close()
