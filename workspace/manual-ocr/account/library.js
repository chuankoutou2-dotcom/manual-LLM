"use strict";

(() => {
  const dialog = element("manage");
  const edit = element("manage-edit");
  const review = element("manage-review");
  const status = element("manage-status");
  const op = element("manage-op");
  const target = element("manage-target");
  const input = element("manage-file");
  const drop = element("manage-drop");
  const labels = {add: "新規追加", update: "原本の更新", remove: "原本を退避", restore: "旧版の復元"};
  let owner, catalog, upload, ticket, running = false;
  const entries = () => op.value === "restore" ? catalog.versions : catalog.items;
  const details = item => item ?
    item.name + "　" + item.size.toLocaleString("ja-JP") + " バイト　" +
    new Date(item.modified).toLocaleString("ja-JP") : "なし";

  async function request(phase, meta = {}, file) {
    const response = await fetch("/manual/library/" + phase, {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: {"X-Manual-Browser": "1", "Content-Type": "application/octet-stream",
        "X-Library-Meta": encodeURIComponent(JSON.stringify({...meta, owner}))},
      body: file, signal: AbortSignal.timeout(120000)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "資料を確認してください。");
    return result;
  }

  async function run(task) {
    if (running) return;
    running = true;
    edit.inert = review.inert = true;
    element("manage-close").disabled = true;
    status.textContent = "資料を確認しています…";
    try {
      await task();
    } catch (error) {
      status.textContent = error.message + "　必要に応じて再読み込みしてください。";
      if (!ticket) edit.hidden = !catalog;
    } finally {
      running = false;
      edit.inert = review.inert = false;
      element("manage-close").disabled = false;
    }
  }

  function selection() {
    const needsTarget = op.value !== "add";
    const needsUpload = ["add", "update"].includes(op.value);
    element("manage-select").hidden = !needsTarget;
    drop.hidden = !needsUpload;
    const chosen = entries()[target.selectedIndex];
    element("manage-choice").textContent = needsTarget && !chosen ? "対象の資料がありません。" :
      upload ? "選択中　" + upload.name : "";
    element("manage-preview").disabled = (needsTarget && !chosen) || (needsUpload && !upload);
  }

  function reset() {
    input.value = "";
    upload = ticket = null;
    review.hidden = true;
    edit.hidden = false;
    target.replaceChildren();
    for (const item of entries()) {
      const date = item.version?.slice(0, 14).replace(
        /^(....)(..)(..)(..)(..)(..)$/, "$1-$2-$3T$4:$5:$6Z");
      const time = date ? "退避 " + new Date(date).toLocaleString("ja-JP") + "　" : "";
      const label = new Option(time + details(item));
      target.add(label);
    }
    selection();
  }

  async function reload(message = "") {
    catalog = await request("list");
    reset();
    status.textContent = message;
  }

  element("manage-open").onclick = () => {
    owner = current.id;
    op.replaceChildren();
    for (const key of current.kind === "admin" ? Object.keys(labels) : ["add", "update"]) {
      op.add(new Option(labels[key], key));
    }
    element("manage-user").textContent = current.name + "　本人のフォルダー直下の資料のみ";
    dialog.showModal();
    run(() => reload());
  };
  dialog.oncancel = event => { if (running) event.preventDefault(); };
  element("manage-close").onclick = () => dialog.close();
  dialog.onclose = () => {
    if (ticket) request("cancel").catch(() => {});
    catalog = upload = ticket = null;
    input.value = "";
    edit.hidden = review.hidden = true;
    target.replaceChildren();
    for (const id of ["manage-choice", "manage-diff", "manage-user", "manage-status"]) {
      element(id).replaceChildren();
    }
  };
  element("manage-refresh").onclick = () => run(() => reload());
  op.onchange = reset;
  target.onchange = selection;
  input.onchange = () => { upload = input.files[0]; selection(); };
  drop.ondragover = event => { event.preventDefault(); drop.classList.add("dragging"); };
  drop.ondragleave = () => drop.classList.remove("dragging");
  drop.ondrop = event => {
    event.preventDefault();
    drop.classList.remove("dragging");
    input.value = "";
    const files = event.dataTransfer.files;
    upload = files.length === 1 ? files[0] : null;
    status.textContent = upload ? "" : "1件ずつ選択してください。";
    selection();
  };
  element("manage-preview").onclick = () => run(async () => {
    const item = entries()[target.selectedIndex];
    const meta = {op: op.value, name: op.value === "add" ? upload.name : item.name,
      version: op.value === "restore" ? item.version : "",
      source: upload?.name || "", modified: upload?.lastModified || 0};
    const plan = await request("preview", meta, upload);
    ticket = {...meta, token: plan.token};
    element("manage-summary").textContent = labels[meta.op] + "　" + meta.name;
    const diff = element("manage-diff");
    diff.replaceChildren();
    for (const [key, info] of [["現在の原本", plan.old], ["変更後", plan.new]]) {
      const line = document.createElement("p");
      line.textContent = key + "\n" + details(info);
      diff.append(line);
    }
    element("manage-effect").textContent = (upload ? "選択したファイル　" + upload.name + "。 " : "") +
      (plan.old ? "現在の原本を「資料履歴」に保存します。" : "本人のフォルダーに追加します。") +
      (plan.old && current.kind === "saved" ? "保存用アカウントでは画面からの復元はできません。" : "") +
      (meta.op === "update" ? "保存名は現在の原本と同じです。" : "") +
      " 5分以内に承認してください。";
    edit.hidden = true;
    review.hidden = false;
    status.textContent = "";
  });
  element("manage-cancel").onclick = () => run(async () => {
    reset();
    await request("cancel");
    status.textContent = "取り消しました。";
  });
  element("manage-approve").onclick = () => run(async () => {
    const action = ticket;
    const file = upload;
    reset();
    await request("approve", {...action, approve: true}, file);
    listFiles();
    await reload(labels[action.op] + "が完了しました。次の検索時に変更を反映します。");
  });
})();
