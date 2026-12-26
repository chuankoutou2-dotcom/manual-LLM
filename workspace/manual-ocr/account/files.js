"use strict";

const library = element("library");
const workspace = element("workspace");
const fileOptions = element("file-options");
const fileStatus = element("file-status");
const documentsList = element("documents");
let editorKey;
let fileRequest = 0;

function selectedNames() {
  return Array.from(documentsList.querySelectorAll("input:checked"), box => box.value);
}

documentsList.onchange = () => {
  const count = selectedNames().length;
  element("edit-word").disabled = count !== 1;
  element("edit-images").disabled = count === 0;
};

async function runFileAction(message, action, data, show) {
  const id = ++fileRequest;
  fileOptions.inert = true;
  fileStatus.textContent = message;
  try {
    const response = await post("/manual/files/" + action, data);
    if (id !== fileRequest || !library.open) {
      if (response.key) post("/manual/files/close", {}, response.key).catch(() => {});
      return;
    }
    fileStatus.textContent = "";
    show(response);
  } catch (error) {
    if (id === fileRequest) fileStatus.textContent = error.message;
  } finally {
    if (id === fileRequest) fileOptions.inert = false;
  }
}

function listFiles() {
  if (!current.folders) {
    fileStatus.textContent = "資料用の親フォルダーが未設定です。起動時に --documents で指定してください。";
    return;
  }
  element("answer").textContent = "";
  runFileAction("資料を確認しています…", "list", {}, data => {
    element("directory").textContent = data.folder;
    fileOptions.hidden = false;
    element("manage-open").hidden = !current.library || !["admin", "saved"].includes(current.kind);
    documentsList.replaceChildren();
    for (const name of data.files) {
      const label = document.createElement("label");
      if (name.toLowerCase().endsWith(".docx")) {
        const check = document.createElement("input");
        check.type = "checkbox";
        check.value = name;
        label.append(check);
      }
      label.append(document.createTextNode(name));
      documentsList.append(label);
    }
    if (!data.files.length) documentsList.textContent = "このフォルダーに資料を置いて一覧を更新してください。";
    documentsList.onchange();
  });
}

element("files").onclick = () => {
  library.showModal();
  listFiles();
};
element("files-close").onclick = () => library.close();
element("refresh-files").onclick = listFiles;
library.onclose = () => {
  element("manage").close();
  fileRequest++;
  fileOptions.hidden = true;
  for (const id of ["answer", "directory", "documents", "file-status"]) element(id).replaceChildren();
  element("terms").value = "";
};

element("find").onsubmit = event => {
  event.preventDefault();
  element("answer").textContent = "";
  runFileAction("本人の資料を検索しています…", "search", {query: element("terms").value}, data => {
    element("answer").textContent = data.answer;
  });
};

function launchEditor(mode) {
  const names = selectedNames();
  runFileAction("資料を開いています…", "open", {mode, names}, data => {
    editorKey = data.key;
    const file = mode === "word" ? "index.html" : "folder.html";
    element("workspace-name").textContent = element("kind").textContent + "　" + current.name;
    element("editor").src = "/manual/editor/" + file + "#" + editorKey;
    workspace.showModal();
  });
}

element("edit-word").onclick = () => launchEditor("word");
element("edit-images").onclick = () => launchEditor("images");
element("exit-editor").onclick = () => workspace.close();
workspace.onclose = () => {
  const key = editorKey;
  editorKey = null;
  element("editor").src = "about:blank";
  element("workspace-name").textContent = "";
  if (key) post("/manual/files/close", {}, key).catch(() => {});
};
