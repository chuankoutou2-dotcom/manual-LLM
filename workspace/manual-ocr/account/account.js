"use strict";

const element = id => document.getElementById(id);
const frame = element("webui");
const labels = {
  temporary: ["自動削除用", "アプリ終了時に履歴を削除"],
  saved: ["保存用", "履歴を保存"],
  admin: ["管理者", "履歴を保存"],
  pending: ["承認待ち", ""],
  guest: ["未ログイン", "Open WebUI"],
  offline: ["接続できません", "アプリの起動を確認してください"]
};
let current;
let busy = false;
let timer;

async function post(path, data, editor) {
  const headers = {"X-Manual-Browser": "1"};
  if (editor) headers["X-Manual-Editor"] = editor;
  if (data) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    method: "POST", headers, body: data ? JSON.stringify(data) : undefined,
    cache: "no-store", credentials: "same-origin", signal: AbortSignal.timeout(path.startsWith("/manual/files/") ? 600000 : 12000)
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.error || error.detail || "操作に失敗しました。再読込してください。");
  }
  return response.json();
}

function display(state) {
  const [label, policy] = labels[state.kind];
  element("kind").dataset.kind = state.kind;
  element("kind").textContent = label;
  element("policy").textContent = policy + (state.registered ? " ・ 自動ログイン設定済み" : "");
  element("name").textContent = state.name || "";
  element("enable").hidden = !state.enabled || state.device;
  element("disable").hidden = !state.device;
  element("files").hidden = element("web-search").hidden = !["temporary", "saved", "admin"].includes(state.kind);
  if (element("web-search").hidden) {
    for (const id of ["library", "workspace", "web"]) element(id).close();
  }
  element("history").hidden = state.kind !== "admin";
  if (state.kind !== "admin" && journal.open) journal.close();
  element("switch").hidden = !state.id;
  element("retry").hidden = state.kind !== "offline";
}

async function update(first = false) {
  if (busy) return;
  busy = true;
  clearTimeout(timer);
  try {
    if (first) await post("/manual/open");
    const next = await post("/manual/status");
    if (current && (current.run !== next.run || (current.id && current.id !== next.id))) {
      element("library").close();
      element("workspace").close();
      journal.close();
      element("web").close();
      location.replace("/");
      return;
    }
    current = next;
    display(next);
    if (first) frame.src = "/";
    timer = setTimeout(update, next.id ? 5000 : 1200);
  } catch {
    frame.src = "about:blank";
    display({kind: "offline"});
  } finally {
    busy = false;
  }
}

function action(button, path, message) {
  element(button).onclick = async () => {
    if (busy || !confirm(message)) return;
    busy = true;
    try {
      await post(path);
      if (button === "switch") {
        location.replace("/");
        return;
      }
    } catch (error) {
      alert(error.message);
    }
    busy = false;
    update();
  };
}

action("enable", "/manual/enable",
  "このブラウザで登録から30日間、アプリを再起動すると自動削除用でログインします。"
  + "同じブラウザを使える人もアクセスできます。自分専用の環境でのみ登録してください。");
action("disable", "/manual/disable",
  "このブラウザの自動ログインを解除しますか？ 現在のログインと履歴の扱いは変わりません。");
action("switch", "/api/v1/auths/signout",
  "ログアウトして別のアカウントに切り替えますか？ 未送信の内容は失われることがあります。"
  + "自動削除用の履歴はアプリ終了時に削除されます。");
element("retry").onclick = () => location.reload();
window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && current && element("retry").hidden) update();
});
const journal = element("journal");
const year = element("year");
const month = element("month");
const outcome = element("outcome");
let periods = [];
let page = 1;
let revision = 0;

function setMonths(selected) {
  const list = periods.filter(period => period.startsWith(year.value + "-"));
  month.replaceChildren(...list.map(period => new Option(period.slice(5) + "月", period)));
  if (selected) month.value = selected;
}

async function loadHistory(number = 1, period = month.value) {
  const request = ++revision;
  const query = new URLSearchParams({period, result: outcome.value, page: number});
  element("prev").disabled = element("next").disabled = true;
  element("notice").textContent = "操作履歴を確認中…";
  element("rows").replaceChildren();
  try {
    const data = await post("/manual/history?" + query);
    if (request !== revision || !journal.open) return;
    periods = data.periods;
    page = data.page;
    const years = [...new Set(periods.map(value => value.slice(0, 4)))];
    year.replaceChildren(...years.map(y => new Option(y + "年", y)));
    year.value = data.period.slice(0, 4);
    setMonths(data.period);
    const offset = (page - 1) * data.size;
    const end = offset + data.rows.length;
    element("notice").textContent = data.rows.length
      ? "全 " + data.total + " 件中 " + (offset + 1) + "〜" + end + " 件"
      : "該当する操作履歴はありません。";
    for (const [stamp, action, result] of data.rows) {
      const row = element("rows").insertRow();
      row.insertCell().textContent = stamp;
      row.insertCell().textContent = action;
      const badge = document.createElement("span");
      badge.textContent = result;
      badge.classList.toggle("failed", result === "失敗");
      row.insertCell().append(badge);
    }
    journal.querySelector(".list").scrollTop = 0;
    element("prev").disabled = page === 1;
    element("next").disabled = end >= data.total;
  } catch (error) {
    if (request === revision) element("notice").textContent = error.message;
  }
}

element("history").onclick = () => {
  outcome.value = "";
  journal.showModal();
  loadHistory(1, "");
};
element("close").onclick = () => journal.close();
journal.onclose = () => {
  revision++;
  periods = [];
  for (const id of ["year", "month", "rows", "notice"]) element(id).replaceChildren();
};
year.onchange = () => { setMonths(); loadHistory(); };
month.onchange = outcome.onchange = element("refresh").onclick = () => loadHistory();
element("prev").onclick = () => loadHistory(page - 1);
element("next").onclick = () => loadHistory(page + 1);
update(true);
