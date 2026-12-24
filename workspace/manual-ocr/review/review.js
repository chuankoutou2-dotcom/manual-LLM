"use strict";

const $ = id => document.getElementById(id);
const key = location.hash.slice(1);
history.replaceState(null, "", "/");
const drafts = new Map();
let items, selected, plan;

function element(tag, text, className) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (className) el.className = className;
  return el;
}

async function post(path, data = {}) {
  const response = await fetch(path, {
    method: "POST",
    credentials: "omit",
    redirect: "error",
    headers: {"Content-Type": "application/json", "Authorization": "Bearer " + key},
    body: JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

async function run(message, action) {
  const main = document.querySelector("main");
  if (main.inert) return;
  main.inert = true;
  $("error").hidden = true;
  $("status").textContent = message;
  try {
    await action();
  } catch (error) {
    $("error").textContent = error instanceof TypeError
      ? "通信が中断されました。保存操作をした場合は、保存先を確認してください。"
      : error.message;
    $("error").hidden = false;
    $("error").focus();
  } finally {
    $("status").textContent = "";
    main.inert = false;
  }
}

function step(index) {
  ["draft", "review", "done"].forEach((id, i) => {
    $(id).hidden = i !== index;
    const li = document.querySelectorAll("li")[i];
    if (i === index) li.setAttribute("aria-current", "step");
    else li.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
  requestAnimationFrame(() => [$("after"), $("diffTitle"), $("success")][index].focus({preventScroll: true}));
}

function label(item) {
  return (item.table ? "表内" : "本文") + "　段落 " + item.number;
}

function list() {
  const query = $("filter").value.toLowerCase().trim();
  const rows = document.createDocumentFragment();
  for (const item of items) {
    if ($("only").checked && !drafts.has(item.number)) continue;
    if (!item.text.toLowerCase().includes(query) && !String(item.number).includes(query)) continue;
    const button = element("button", "");
    const changed = drafts.has(item.number);
    button.append(element("small", label(item) + (changed ? "　変更あり" : "")), element("span", item.text));
    button.toggleAttribute("data-edited", changed);
    if (selected === item) button.setAttribute("aria-current", "true");
    button.onclick = () => select(item);
    rows.append(button);
  }
  if (!rows.firstChild) rows.append(element("p", "該当する段落がありません。", "note"));
  $("list").replaceChildren(rows);
}

function update() {
  const text = $("after").value;
  const wasChanged = drafts.has(selected.number);
  if (text === selected.text) drafts.delete(selected.number);
  else drafts.set(selected.number, text);
  $("undo").disabled = !drafts.has(selected.number);
  $("length").textContent = Array.from(text).length + " / 2,000 文字";
  $("preview").disabled = !drafts.size;
  $("preview").textContent = "変更内容を確認（" + drafts.size + "件）";
  if (wasChanged !== drafts.has(selected.number)) list();
}

function select(item) {
  selected = item;
  $("candidate").hidden = true;
  $("instruction").value = "";
  $("position").textContent = label(item);
  $("before").textContent = item.text;
  $("after").value = drafts.get(item.number) ?? item.text;
  update();
  list();
}

function compare(change) {
  const block = element("div", "", "change");
  block.append(element("strong", label(items.find(item => item.number === change.number))));
  const columns = element("div", "", "compare");
  for (const side of [0, 1]) {
    const text = element("div", "", "text");
    for (const pair of change.parts) {
      if (!pair[side]) continue;
      if (pair[0] === pair[1]) text.append(pair[side]);
      else text.append(element(side ? "ins" : "del", pair[side]));
    }
    const column = element("div", "");
    column.append(element("h4", side ? "変更後" : "変更前"), text);
    columns.append(column);
  }
  block.append(columns);
  return block;
}

function paths(id, data) {
  const target = $(id);
  target.replaceChildren();
  for (const [field, title] of [["original", "原本"], ["backup", "バックアップ"], ["output", "編集済み"]]) {
    if (data[field]) target.append(element("dt", title), element("dd", data[field]));
  }
}

$("filter").oninput = list;
$("only").onchange = list;
$("after").oninput = update;
$("undo").onclick = () => {
  $("after").value = selected.text;
  update();
};

$("suggest").onclick = () => run("この PC で修正案を作っています…", async () => {
  $("candidate").hidden = true;
  const result = await post("/suggest", {number: selected.number, instruction: $("instruction").value});
  $("proposal").textContent = result.text;
  $("candidate").hidden = false;
  $("candidate").scrollIntoView({block: "nearest"});
});
$("dismiss").onclick = () => { $("candidate").hidden = true; };
$("adopt").onclick = () => {
  $("after").value = $("proposal").textContent;
  $("candidate").hidden = true;
  update();
  $("after").scrollIntoView({block: "nearest"});
};

$("preview").onclick = () => run("変更箇所を確認しています…", async () => {
  plan = await post("/preview", {changes: Object.fromEntries(drafts)});
  $("diffTitle").textContent = plan.changes.length + "か所の変更を確認";
  $("diff").replaceChildren(...plan.changes.map(compare));
  paths("paths", plan);
  step(1);
});

$("cancel").onclick = () => run("確認を取り消しています…", async () => {
  try {
    await post("/cancel", {token: plan.token});
  } finally {
    plan = null;
    step(0);
  }
});

$("approve").onclick = () => run("原本を照合し、別のファイルに保存しています…", async () => {
  try {
    const result = await post("/approve", {token: plan.token, approve: true});
    $("success").textContent = result.count + "か所を修正した文書を保存しました";
    paths("saved", result);
    drafts.clear();
    step(2);
  } catch (error) {
    step(0);
    throw error;
  } finally {
    plan = null;
  }
});

run("", async () => {
  const data = await post("/document");
  items = data.paragraphs;
  $("name").textContent = data.name;
  $("total").textContent = items.length + "件";
  $("ai").hidden = !data.ai;
  select(items[0]);
  document.querySelector("main").hidden = false;
}).then(() => {
  if (!items) $("name").textContent = "文書を開けませんでした";
});
