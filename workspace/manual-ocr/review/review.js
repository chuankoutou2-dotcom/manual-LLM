"use strict";

const $ = id => document.getElementById(id);
const key = location.hash.slice(1);
const scoped = location.pathname.startsWith("/manual/editor/");
history.replaceState(null, "", location.pathname);
const drafts = new Map();
let items, selected, plan;

function element(tag, text, className) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (className) el.className = className;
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
  $("modes").hidden = index !== 0;
  ["draft", "review", "done"].forEach((id, i) => {
    $(id).hidden = i !== index;
    const li = document.querySelectorAll("li")[i];
    if (i === index) li.setAttribute("aria-current", "step");
    else li.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
  requestAnimationFrame(() => [$("pagePanel").hidden ? $("after") : $("sectionTitle"), $("diffTitle"), $("success")][index].focus({preventScroll: true}));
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
  countChanges();
  if (wasChanged !== drafts.has(selected.number)) list();
}

function countChanges() {
  const count = drafts.size + replacements.size;
  $("preview").disabled = !count;
  $("preview").textContent = "変更内容を確認（" + count + "件）";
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

function showCleanup(id, {removed, retained}) {
  const box = $(id);
  box.hidden = !removed && !retained;
  const title = id === "cleanupPlan" ? "編集済み文書での処理予定" : "編集済み文書での処理結果";
  box.replaceChildren(
    element("strong", title + "　元画像の削除 " + removed + " 件・保持 " + retained + " 件"),
    element("p", "複数箇所で共有する画像は1件と数えます。原本とバックアップには元画像が残ります。フォルダー内の画像ファイルは変更しません。")
  );
  if (retained) {
    box.append(element("p", "他の箇所で使う元画像は、編集済みの文書にも残ります。"));
  }
}

$("preview").onclick = () => run("変更箇所を確認しています…", async () => {
  const groups = new Map();
  for (const [n, value] of replacements) {
    if (!groups.has(value)) groups.set(value, []);
    groups.get(value).push(n);
  }
  const imageGroups = Array.from(groups, ([image, numbers]) => ({image, numbers}));
  plan = await post("/preview", {changes: Object.fromEntries(drafts), imageGroups});
  $("diffTitle").textContent = (plan.changes.length + plan.images.length) + "か所の変更を確認";
  $("diff").replaceChildren(...plan.changes.map(compare), ...plan.images.map(imageChange));
  $("textLegend").hidden = !plan.changes.length;
  showCleanup("cleanupPlan", plan.cleanup);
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
    $("success").textContent = plan.layout
      ? "「" + plan.title + "」を" + plan.layout.after.count + "ページに調整して保存しました"
      : result.count + "か所を修正した文書を保存しました";
    showCleanup("cleanupResult", result.cleanup);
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

const replacements = new Map();
let images, current, source;
const uri = value => "data:image/png;base64," + value;
const caption = image => "画像 " + image.number + "　段落 " + image.paragraph;

function imagePair(before, after) {
  return [before, after].map((data, index) => {
    const column = element("div", "");
    const title = index ? "変更後" : "変更前";
    column.append(element("h4", title));
    if (!data) {
      column.append(element("p", "差し替えなし", "note"));
      return column;
    }
    const button = element("button", "", "picture");
    const img = new Image();
    img.alt = title + "を拡大";
    img.src = uri(data);
    button.append(img);
    button.onclick = () => {
      $("large").src = img.src;
      $("zoom").showModal();
    };
    column.append(button);
    return column;
  });
}

$("closeZoom").onclick = () => $("zoom").close();
function imageChange(change) {
  const block = element("div", "", "change");
  const pair = element("div", "", "compare");
  pair.append(...imagePair(change.before, change.after));
  const message = change.removeOriginal
    ? "元画像は使われなくなるため、編集済み文書の内部から削除します。"
    : "元画像は他の箇所でも使われているため、編集済み文書に残します。";
  const picture = images.find(p => p.number === change.number);
  block.append(element("strong", caption(change)), element("p", "新しい画像　" + picture.fileName, "fileName"),
               pair, element("p", message, "disposition"));
  return block;
}

const checked = new Set();

function selectedPictures() {
  return images.filter(image => checked.has(image.number));
}

function batchInfo() {
  const selection = selectedPictures();
  $("batch").hidden = !selection.length;
  $("clearBatch").disabled = !selection.length;
  $("batchCount").textContent = "一括差し替え　" + selection.length + "か所";
  $("batchLocations").textContent = selection.map(caption).join("、");
  $("undoBatch").disabled = !selection.some(image => replacements.has(image.number));
}

$("selectShown").onclick = () => {
  for (const box of $("gallery").querySelectorAll("input")) checked.add(Number(box.value));
  gallery();
};
$("clearBatch").onclick = () => { checked.clear(); gallery(); };

function gallery() {
  const query = $("searchImages").value.trim().toLowerCase();
  const rows = [];
  for (const image of images) {
    const title = caption(image);
    if (!(title + (image.text || "")).toLowerCase().includes(query)) continue;
    const row = element("button", "");
    const thumb = new Image();
    image.node = thumb;
    thumb.alt = "";
    if (image.thumb) thumb.src = uri(image.thumb);
    row.append(thumb, element("span", title + (replacements.has(image.number) ? "　変更あり" : "")));
    if (image === current) row.setAttribute("aria-current", "true");
    row.onclick = () => run("画像を開いています…", () => choose(image));
    const line = element("div", "", "galleryRow");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.value = image.number;
    box.setAttribute("aria-label", title + " を一括変更に追加");
    box.checked = checked.has(image.number);
    box.onchange = () => {
      if (box.checked) checked.add(image.number);
      else checked.delete(image.number);
      batchInfo();
    };
    line.append(box, row);
    rows.push(line);
  }
  batchInfo();
  $("selectShown").disabled = !rows.length;
  $("gallery").replaceChildren(...(rows.length ? rows : [element("p", "該当なし。文字検索には読み取りが必要です。")]));
}

function refreshImage() {
  $("pair").replaceChildren(...imagePair(source, current.preview));
  $("restore").disabled = !replacements.has(current.number);
  $("recognized").textContent = current.text ?? "未読み取り";
  $("upload").value = "";
  gallery();
  countChanges();
}

async function choose(image) {
  const result = await post("/image", {number: image.number});
  current = image;
  $("upload").disabled = $("readOne").disabled = false;
  source = result.image;
  $("imageTitle").textContent = caption(image);
  $("answer").textContent = $("question").value = "";
  $("ask").disabled = true;
  refreshImage();
  $("question").disabled = false;
}

function mode(pictures, pages = false) {
  for (const id of ["textSide", "textPanel", "scope"]) $(id).hidden = pictures || pages;
  for (const id of ["imagePanel", "imageSide"]) $(id).hidden = !pictures || pages;
  $("editPanel").hidden = pages;
  $("sectionSide").hidden = $("pagePanel").hidden = !pages;
  $("texts").setAttribute("aria-pressed", String(!pictures && !pages));
  $("pictures").setAttribute("aria-pressed", String(pictures && !pages));
  $("pages").setAttribute("aria-pressed", String(pages));
}

let sections, section;

function chooseSection(entry) {
  section = entry;
  for (const button of $("sections").children) {
    if (button.value === String(entry.number)) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  }
  const stop = sections.find(s => s.number > entry.number && s.level <= entry.level);
  $("sectionTitle").textContent = entry.title;
  $("sectionRange").textContent = "段落 " + entry.number + " から" +
    (stop ? "「" + stop.title + "」（段落 " + stop.number + "）の直前まで" : "文書の末尾まで") +
    "。下位の見出しも含みます。";
  $("measured").textContent = "まだ計測していません。";
  $("targetPages").value = "";
}

function showPages() {
  mode(false, true);
  const blocked = !sections.length || drafts.size || replacements.size;
  $("layoutWarning").hidden = !blocked;
  $("pageSettings").hidden = $("pageActions").hidden = Boolean(blocked);
  if (!sections.length) {
    $("sectionTitle").textContent = "見出しがありません";
    $("layoutWarning").textContent = "Word で項目名に「見出し 1」「見出し 2」などを設定して保存し、開き直してください。";
  } else {
    if (blocked) $("layoutWarning").textContent =
      "文章や画像の変更案が残っています。先に別名保存して編集済み文書を開くか、変更案を取り消してください。";
    if (!section) chooseSection(sections[0]);
  }
}

function pageCount(info) {
  const span = info.start === info.end ? info.start : info.start + "〜" + info.end;
  return info.count + "ページ（" + span + "ページ目・文書全体 " + info.total + "ページ）";
}

$("pages").onclick = showPages;
$("measure").onclick = () => run("ページ数を測っています…", async () => {
  const result = await post("/measure", {number: section.number});
  $("measured").textContent = pageCount(result.before) + "　" + result.engine;
});

$("paginate").onclick = () => run("ページ数を測りながら調整しています…", async () => {
  const target = $("targetPages").valueAsNumber;
  if (!Number.isSafeInteger(target) || target < 1) throw new Error("目標は1以上の整数で指定してください。");
  plan = await post("/paginate", {number: section.number, target});
  const info = plan.layout;
  $("diffTitle").textContent = "「" + plan.title + "」のページ数を確認";
  const pair = element("div", "", "compare");
  for (const [title, data] of [["変更前", info.before], ["変更後", info.after]]) {
    const cell = element("div", "");
    cell.append(element("h4", title), element("strong", pageCount(data)));
    pair.append(cell);
  }
  const details = element("dl", "");
  const rows = [
    ["計測ソフト", info.engine],
    ["段落の設定", info.paragraphs ? info.paragraphs + "段落　行間 " + info.line + " 倍、段落前 " +
      info.beforePt + " pt・段落後 " + info.afterPt + " pt" : "変更なし"],
    ["画像の表示サイズ", info.images ? info.images + "か所を元の " + info.percent + "% に変更（縦横比を維持）" : "変更なし"]
  ];
  for (const [title, value] of rows) details.append(element("dt", title), element("dd", value));
  $("diff").replaceChildren(element("p", $("sectionRange").textContent), pair, details,
    element("p", "後続の項目の開始ページが移動する場合があります。保存後、Word で目次のページ番号を更新してご確認ください。", "note"));
  $("textLegend").hidden = $("cleanupPlan").hidden = true;
  paths("paths", plan);
  step(1);
});

async function showImages() {
  mode(true);
  gallery();
  if (!current) {
    $("upload").disabled = $("restore").disabled = $("readOne").disabled = true;
    try {
      await choose(images[0]);
    } finally {
      loadThumbs();
    }
  }
}

async function loadThumbs() {
  for (const image of images) {
    try {
      image.thumb = (await post("/thumbnail", {number: image.number})).image;
      if (image.node) image.node.src = uri(image.thumb);
    } catch {
      if (image.node) image.node.alt = "表示不可";
    }
  }
}

$("texts").onclick = () => mode(false);
$("pictures").onclick = () => run("画像を準備しています…", showImages);
$("searchImages").oninput = gallery;
$("question").oninput = () => { $("ask").disabled = !$("question").value.trim(); };
$("ask").onclick = () => run("この PC で回答を作っています…", async () => {
  $("answer").textContent = "";
  $("answer").textContent = (await post("/ask", {
    number: current.number, question: $("question").value
  })).text;
});

async function recognize(image) {
  image.text = (await post("/ocr", {number: image.number})).text || "文字なし";
  if (image === current) $("recognized").textContent = image.text;
  gallery();
}
$("readOne").onclick = () => run("文字を読み取っています…", () => recognize(current));
$("readAll").onclick = () => run("文字を読み取っています…", async () => {
  for (const image of images) {
    $("status").textContent = "読み取り中 " + image.number + " / " + images.length;
    if (image.text === undefined) await recognize(image);
  }
});

function undoPictures(selection) {
  for (const image of selection) {
    replacements.delete(image.number);
    image.preview = image.fileName = null;
  }
  refreshImage();
}

$("restore").onclick = () => undoPictures([current]);
$("undoBatch").onclick = () => undoPictures(selectedPictures());

function readPicture(file) {
  if (file.size > 9 * 1024 ** 2) throw new Error("1枚9 MiB 以下の画像を選んでください。");
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = () => reject(new Error("画像を読み取れません。"));
    reader.readAsDataURL(file);
  });
}

async function assignPictures(input, selection) {
  const files = scoped
    ? Array.from(input.selectedOptions, option => ({name: option.value})).filter(file => file.name)
    : Array.from(input.files);
  input.value = "";
  if (!files.length) return;
  if (!selection.length || (files.length !== 1 && files.length !== selection.length)) {
    throw new Error("画像は1枚、または選択箇所と同じ " + selection.length + " 枚を指定してください。");
  }
  files.sort((a, b) => a.name.localeCompare(b.name, "ja", {numeric: true}));
  const targets = new Set(selection.map(i => i.number));
  const next = new Map([...replacements].filter(([n]) => !targets.has(n)));
  const staged = [];
  let shared, bytes = 0;
  for (const p of images) {
    if (next.has(p.number)) bytes += p.preview.length;
  }
  for (const [index, image] of selection.entries()) {
    $("status").textContent = "表示枠を確認中　" + (index + 1) + " / " + selection.length;
    const file = files.length === 1 ? files[0] : files[index];
    const data = shared ?? (scoped ? file.name : await readPicture(file));
    if (files.length === 1) shared = data;
    next.set(image.number, data);
    const inputSize = Array.from(new Set(next.values())).reduce((sum, value) => sum + value.length, 0);
    if (inputSize > 16 * 1024 ** 2) throw new Error("画像の合計が大きいため、分けて変更してください。");
    const result = await post("/fit", {number: image.number, image: data});
    bytes += result.image.length;
    if (bytes > 32 * 1024 ** 2) throw new Error("変換後の画像の合計が24 MiB を超えます。");
    staged.push({image, preview: result.image, fileName: file.name, data});
  }
  // 全件の検証に成功してから画面の案を更新する。
  for (const row of staged) {
    row.image.preview = row.preview;
    row.image.fileName = row.fileName;
    replacements.set(row.image.number, row.data);
  }
  refreshImage();
}

$("upload").onchange = () => run("表示枠を確認しています…", () => assignPictures($("upload"), [current]));
$("batchFiles").onchange = () => run("一括変更を確認しています…", () => assignPictures($("batchFiles"), selectedPictures()));

run("", async () => {
  const data = await post("/document");
  if (scoped) {
    for (const id of ["upload", "batchFiles"]) {
      const upload = $(id);
      const choice = document.createElement("select");
      const batch = id === "batchFiles";
      choice.id = id;
      choice.multiple = batch;
      if (!batch || !data.choices.length) {
        choice.add(new Option(data.choices.length ? "画像を選択" : "「画像」フォルダーに画像がありません", ""));
      }
      for (const name of data.choices) choice.add(new Option(name, name));
      if (batch) {
        const apply = element("button", "選んだ画像を反映");
        apply.onclick = upload.onchange;
        upload.after(apply);
      } else {
        choice.onchange = upload.onchange;
      }
      upload.replaceWith(choice);
    }
  }
  items = data.paragraphs;
  $("name").textContent = data.name;
  $("total").textContent = items.length + "件";
  $("ai").hidden = !data.ai;
  images = data.images;
  $("vision").hidden = !data.ai;
  $("texts").disabled = !items.length;
  $("pictures").textContent = "画像（" + images.length + "）";
  $("pictures").hidden = !images.length;
  $("modes").hidden = false;
  sections = data.sections;
  $("sectionsCount").textContent = sections.length + "件";
  for (const entry of sections) {
    const button = element("button", "");
    button.value = entry.number;
    button.style.paddingLeft = (14 + Math.min(entry.level - 1, 5) * 12) + "px";
    button.append(element("small", "見出し " + entry.level + "　段落 " + entry.number),
                  element("span", entry.title));
    button.onclick = () => chooseSection(entry);
    $("sections").append(button);
  }
  if (items.length) { mode(false); select(items[0]); }
  else if (images.length) { document.querySelector("main").hidden = false; await showImages(); }
  else showPages();
  document.querySelector("main").hidden = false;
}).then(() => {
  if (!items) $("name").textContent = "文書を開けませんでした";
});
