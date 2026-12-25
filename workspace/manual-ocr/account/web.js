"use strict";

const web = element("web");
const input = element("query");
const results = element("results");
let preview;
let version = 0;
let expiry;

function searchView(mode, message) {
  element("web-edit").hidden = mode !== "edit";
  element("web-confirm").hidden = mode !== "confirm";
  element("web-status").textContent = message;
  element("exact").textContent = preview?.query || "";
  element("destination").textContent = preview?.destination || "";
}

function cancelPreview() {
  version++;
  clearTimeout(expiry);
  if (preview) post("/manual/web/cancel", {token: preview.token}).catch(() => {});
  preview = null;
}

element("web-search").onclick = () => {
  web.showModal();
  if (!current.web) {
    searchView("disabled", "Web 検索は無効です。会社が許可した接続先の設定と起動時の有効化が必要です。");
    return;
  }
  searchView("edit", "検索語は送信前に毎回確認します。会話や添付資料は送りません。");
  input.focus();
};
element("web-close").onclick = () => web.close();
web.onclose = () => {
  cancelPreview();
  input.value = "";
  results.replaceChildren();
  searchView("disabled", "");
};

element("prepare").onclick = async () => {
  const query = input.value.trim();
  if (!query) {
    searchView("edit", "検索語を入力してください。");
    return;
  }
  const id = ++version;
  results.replaceChildren();
  searchView("waiting", "送信内容を準備しています…");
  try {
    const data = await post("/manual/web/prepare", {query});
    if (id !== version || !web.open) {
      post("/manual/web/cancel", {token: data.token}).catch(() => {});
      return;
    }
    preview = data;
    searchView("confirm", "まだ送信していません。確認の有効期限は2分です。");
    element("reject").focus();
    expiry = setTimeout(() => {
      cancelPreview();
      searchView("edit", "確認の有効期限が切れました。再度確認してください。");
    }, data.seconds * 1000);
  } catch (error) {
    if (id === version) searchView("edit", error.message);
  }
};

element("reject").onclick = () => {
  cancelPreview();
  searchView("edit", "送信を取り消しました。");
  input.focus();
};

element("approve-web").onclick = async () => {
  if (!preview) return;
  const id = ++version;
  const {token, query} = preview;
  clearTimeout(expiry);
  preview = null;
  searchView("waiting", "検索中です…");
  try {
    const data = await post("/manual/web/approve", {token, query, approve: true});
    if (id !== version || !web.open) return;
    searchView("edit", data.results.length ? "検索結果 " + data.results.length + " 件" : "検索結果はありません。");
    for (const row of data.results) {
      const item = document.createElement("li");
      for (const [tag, text] of [["strong", row.title], ["small", row.url], ["p", row.content]]) {
        const line = document.createElement(tag);
        line.textContent = text;
        item.append(line);
      }
      results.append(item);
    }
  } catch (error) {
    if (id === version) searchView("edit", error.message);
  }
};
