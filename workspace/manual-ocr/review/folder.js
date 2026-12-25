"use strict";

const $ = id => document.getElementById(id);
const key = location.hash.slice(1);
const scoped = location.pathname.startsWith("/manual/editor/");
history.replaceState(null, "", location.pathname);
const labels = {candidate: "未使用候補", used: "一致あり", unknown: "要確認"};
const actions = {move: "画像バックアップへ移動", restore: "画像フォルダーへ復元", delete: "完全削除"};
const selected = new Set();
let state, backup = false, plan;

function node(tag, text, cls) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

async function post(route, data = {}) {
  const headers = {"Content-Type": "application/json"};
  if (scoped) {
    headers["X-Manual-Browser"] = "1";
    headers["X-Manual-Editor"] = key;
  } else {
    headers.Authorization = "Bearer " + key;
  }
  const response = await fetch((scoped ? "/manual/files" : "") + route, {
    method: "POST", credentials: scoped ? "same-origin" : "omit", redirect: "error",
    headers, body: JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || result.detail || "本人の資料を開き直してください。");
  return result;
}

async function run(job) {
  const main = document.querySelector("main");
  if (main.inert) return;
  main.inert = true;
  $("retry").hidden = $("error").hidden = true;
  $("status").textContent = "Word と画像を照合しています…";
  try {
    $("status").textContent = await job() || "";
  } catch (error) {
    $("status").textContent = "";
    $("error").textContent = error instanceof TypeError
      ? "接続が中断されました。実際のファイルを確認し、再照合してください。" : error.message;
    $("error").hidden = $("retry").hidden = false;
    $("confirm").hidden = $("browse").hidden = true;
    $("error").focus();
  } finally {
    main.inert = false;
    window.scrollTo(0, 0);
  }
}

function thumbnail(item) {
  const img = new Image();
  img.alt = "";
  img.src = "data:image/png;base64," + item.thumbnail;
  return img;
}

function count() {
  $("selected").textContent = selected.size + " 件を選択";
  $("move").disabled = $("restore").disabled = !selected.size;
  $("delete").disabled = !selected.size || !!state.warnings.length ||
    state.items.some(item => selected.has(item.id) && item.status !== "candidate");
}

function entry(item, selectable) {
  const line = node(selectable ? "label" : "div", "", "entry");
  if (selectable) {
    const box = document.createElement("input");
    box.type = "checkbox";
    box.disabled = !item.readable || (!backup && (item.status !== "candidate" || !!state.warnings.length));
    box.onchange = () => {
      if (box.checked) selected.add(item.id);
      else selected.delete(item.id);
      count();
    };
    line.append(box);
  }
  if (item.thumbnail) line.append(thumbnail(item));
  const info = node("div", "");
  info.append(node("b", labels[item.status], item.status), node("strong", item.name),
              node("span", item.reason, "note"));
  line.append(info);
  return line;
}

function show(isBackup) {
  backup = isBackup;
  selected.clear();
  $("regular").setAttribute("aria-pressed", String(!backup));
  $("archived").setAttribute("aria-pressed", String(backup));
  $("where").textContent = backup ? "画像バックアップ" : "画像フォルダー";
  $("help").textContent = backup
    ? "復元する画像を選べます。完全削除できるのは未使用候補だけです。"
    : "未使用候補のうち、バックアップへ移す画像にチェックを付けてください。";
  $("move").hidden = backup;
  $("restore").hidden = $("delete").hidden = !backup;
  const group = state.items.filter(item => item.backup === backup);
  const rows = group.filter(item => $("filter").value === "all" || item.status === $("filter").value);
  $("counts").textContent = group.length + " 件中 " + rows.length + " 件を表示";
  $("rows").replaceChildren(...rows.map(item => entry(item, true)));
  if (!rows.length) $("rows").append(node("p", "該当する画像はありません。", "note"));
  count();
}

async function scan() {
  plan = null;
  state = await post("/scan");
  $("confirm").hidden = true;
  $("browse").hidden = false;
  $("documents").textContent = state.documents.join("\n");
  $("folder").textContent = state.folder;
  $("backup").textContent = state.backup;
  $("summary").textContent = "Word に含まれる画像を見る（重複を除く " + state.unique + " 件）";
  $("references").replaceChildren(...state.references.map(item => {
    const card = node("figure", "");
    card.append(thumbnail(item), node("figcaption", item.sources.join("\n")));
    return card;
  }));
  $("warnings").hidden = !state.warnings.length;
  $("warnings").textContent = state.warnings.join("\n") + "\n退避と完全削除を停止しました。";
  $("filter").value = "all";
  show(backup);
}

async function confirmAction(action) {
  plan = await post("/plan", {action, ids: [...selected]});
  const deleting = action === "delete";
  $("browse").hidden = true;
  $("confirm").hidden = false;
  $("title").textContent = actions[action] + "　" + plan.items.length + " 件";
  $("locations").replaceChildren(node("dt", "照合した Word"), node("dd", state.documents.join("、")),
    node("dt", "対象フォルダー"), node("dd", backup ? state.backup : state.folder));
  if (!deleting) $("locations").append(node("dt", "移動先"), node("dd", backup ? state.folder : state.backup));
  $("files").replaceChildren(...plan.items.map(item => entry(item, false)));
  $("dangerZone").hidden = !deleting;
  $("phrase").value = "";
  $("commit").disabled = deleting;
  $("commit").className = deleting ? "danger" : "primary";
  $("commit").textContent = "承認して" + actions[action];
}

$("regular").onclick = () => { $("filter").value = "all"; show(false); };
$("archived").onclick = () => { $("filter").value = "all"; show(true); };
$("filter").onchange = () => show(backup);
$("retry").onclick = $("rescan").onclick = () => run(scan);
for (const action of Object.keys(actions)) $(action).onclick = () => run(() => confirmAction(action));
$("phrase").oninput = () => { $("commit").disabled = $("phrase").value !== "完全削除"; };
$("cancel").onclick = () => run(async () => {
  await post("/cancel", {token: plan.token});
  plan = null;
  $("confirm").hidden = true;
  $("browse").hidden = false;
  return "操作を取り消しました。ファイルは変更されていません。";
});
$("commit").onclick = () => run(async () => {
  const result = await post("/commit", {token: plan.token, approve: true, phrase: $("phrase").value});
  const message = actions[result.action] + "が完了しました（" + result.names.length + " 件）";
  backup = result.action !== "restore";
  try {
    await scan();
  } catch {
    throw new Error(message + "。処理後の再照合に失敗しました。");
  }
  return message;
});
run(scan);
