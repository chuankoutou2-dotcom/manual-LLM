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

async function post(path) {
  const response = await fetch(path, {
    method: "POST", headers: {"X-Manual-Browser": "1"},
    cache: "no-store", credentials: "same-origin", signal: AbortSignal.timeout(12000)
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || "操作に失敗しました。再読込してください。");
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
update(true);
