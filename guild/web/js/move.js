import { sessionToken } from "./session.js";
import { state } from "./state.js";
import { appendAll, classedText, clear, el, textEl } from "./dom.js";
import { NO_SESSION_MESSAGE, errorMessage, sendPost } from "./api.js";
import { confirmDialog } from "./menus.js";
import { refreshBoard } from "./refresh.js";

function postMove(side, action, payload) {
  if (sessionToken() === null) {
    state.moveStatuses[side] = NO_SESSION_MESSAGE;
    refreshBoard();
    return;
  }
  state.moveSending = true;
  state.moveStatuses[side] = "";
  refreshBoard();
  sendPost("/api/migrate/" + action, payload).then(function (result) {
    state.moveSending = false;
    state.moveStatuses[side] = result.ok ? "" : errorMessage(result.body);
    refreshBoard();
  });
}

function renameLines() {
  return state.moveDraft.renames
    .split("\n")
    .map(function (line) {
      return line.trim();
    })
    .filter(function (line) {
      return line !== "";
    });
}

function importRequest() {
  return { folder: state.moveDraft.importFolder.trim(), renames: renameLines() };
}

function previewedAsTyped(job) {
  if (job === null || job.kind !== "preview" || job.running || !job.ok) {
    return false;
  }
  var request = importRequest();
  return request.folder === job.folder && JSON.stringify(request.renames) === JSON.stringify(job.renames);
}

function draftField(tag, key, busy, onInput) {
  var field = el(tag);
  field.value = state.moveDraft[key];
  field.disabled = busy;
  field.dataset.focusKey = "move-" + key;
  field.addEventListener("input", function () {
    state.moveDraft[key] = field.value;
    onInput();
  });
  return field;
}

function labelled(text, field) {
  var label = el("label");
  appendAll(label, [textEl("span", text), field]);
  return label;
}

function folderField(key, busy, onInput) {
  var input = draftField("input", key, busy, onInput);
  input.type = "text";
  return labelled("folder on this computer", input);
}

function moveButton(label, busy, onClick) {
  var button = textEl("button", label);
  button.type = "button";
  button.disabled = busy;
  button.addEventListener("click", onClick);
  return button;
}

function outcome(side, job) {
  var nodes = [];
  if (job !== null && job.running) {
    var running = classedText("p", "running…", "muted");
    running.role = "status";
    nodes.push(running);
  }
  if (state.moveStatuses[side] !== "") {
    nodes.push(classedText("p", state.moveStatuses[side], "ask-status"));
  }
  if (job !== null && !job.running) {
    nodes.push(classedText("pre", job.text, job.ok ? "move-output" : "move-output ask-status"));
  }
  return nodes;
}

function movePart(title, children) {
  var part = el("div");
  part.className = "card move-part";
  part.appendChild(textEl("h2", title));
  appendAll(part, children);
  return part;
}

function renderExport(job, busy) {
  var allow = el("input");
  allow.type = "checkbox";
  allow.checked = state.moveDraft.allowLive;
  allow.disabled = busy;
  allow.addEventListener("change", function () {
    state.moveDraft.allowLive = allow.checked;
  });
  var allowLabel = el("label");
  allowLabel.className = "move-check";
  allowLabel.title = "Export while other sessions are live; the report lists them.";
  appendAll(allowLabel, [allow, textEl("span", "allow live sessions")]);
  var button = moveButton("Export", busy, function () {
    var folder = state.moveDraft.exportFolder.trim();
    postMove("export", "export", { folder: folder, allow_live: state.moveDraft.allowLive });
  });
  var fields = [folderField("exportFolder", busy, function () {}), allowLabel, button];
  return movePart("Export", fields.concat(outcome("export", job)));
}

function confirmImport(job) {
  confirmDialog({
    title: "Apply import",
    message: "Type import to apply the previewed plan of " + job.folder + ".",
    confirmLabel: "Apply",
    askWord: "import",
    onConfirm: function (result) {
      var request = { folder: job.folder, renames: job.renames, confirm: result.word, plan: job.plan };
      postMove("import", "import", request);
    },
  });
}

function renderImport(job, busy) {
  var apply = moveButton("Apply", busy, function () {
    confirmImport(job);
  });
  apply.className = "btn-danger";
  function showApply() {
    apply.hidden = !previewedAsTyped(job);
  }
  showApply();
  var renames = draftField("textarea", "renames", busy, showApply);
  renames.placeholder = "old=new";
  var preview = moveButton("Preview", busy, function () {
    postMove("import", "preview", importRequest());
  });
  var actions = el("div");
  actions.className = "move-actions";
  appendAll(actions, [preview, apply]);
  var fields = [folderField("importFolder", busy, showApply), labelled("renames, one per line", renames), actions];
  return movePart("Import", fields.concat(outcome("import", job)));
}

export function renderMove(jobs) {
  var section = document.getElementById("move");
  clear(section);
  var busy = state.moveSending || [jobs.export, jobs.import].some(function (job) {
    return job !== null && job.running;
  });
  appendAll(section, [renderExport(jobs.export, busy), renderImport(jobs.import, busy)]);
}
