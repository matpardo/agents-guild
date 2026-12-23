import { sessionToken } from "./session.js";
import { state } from "./state.js";
import { appendAll, classedText, clear, el, link, textEl } from "./dom.js";
import { NO_SESSION_MESSAGE, errorMessage, sendPost } from "./api.js";
import { renderPartyReviveControls } from "./parties.js";
import { refreshBoard } from "./refresh.js";

var BUCKETS = [
  ["act_now", "act now"],
  ["close", "close"],
  ["drop", "drop"],
  ["finish", "finish"],
  ["revive", "revive"],
  ["pendings", "pendings"],
];
var EMPTY_FIELDS_MESSAGE = "fill every field first";

function postOfficer(key, action, payload) {
  if (sessionToken() === null) {
    state.officerStatuses[key] = NO_SESSION_MESSAGE;
    refreshBoard();
    return;
  }
  state.officerBusy[key] = true;
  state.officerStatuses[key] = "sending...";
  refreshBoard();
  sendPost("/api/officer/" + action, payload).then(function (result) {
    delete state.officerBusy[key];
    if (result.ok) {
      delete state.officerStatuses[key];
      delete state.officerDrafts[key];
    } else {
      state.officerStatuses[key] = errorMessage(result.body);
    }
    refreshBoard();
  });
}

function draftOf(key) {
  if (!state.officerDrafts[key]) {
    state.officerDrafts[key] = { reason: "", until: "" };
  }
  return state.officerDrafts[key];
}

function draftInput(key, field, placeholder, type) {
  var input = el("input");
  input.type = type;
  input.className = "block-reason";
  input.placeholder = placeholder;
  input.value = draftOf(key)[field];
  input.disabled = state.officerBusy[key] === true;
  input.dataset.focusKey = "officer-" + field + "|" + key;
  input.addEventListener("input", function () {
    draftOf(key)[field] = input.value;
  });
  return input;
}

function submitButton(key, label, handler) {
  var button = textEl("button", label);
  button.type = "button";
  button.disabled = state.officerBusy[key] === true;
  button.addEventListener("click", handler);
  return button;
}

function statusText(key) {
  return classedText("span", state.officerStatuses[key] || "", "ask-status");
}

function keepForm(row) {
  var key = "keep|" + row.name;
  var form = el("span");
  form.className = "pr-block-controls";
  form.appendChild(draftInput(key, "reason", "why keep it", "text"));
  form.appendChild(draftInput(key, "until", "YYYY-MM-DD", "text"));
  form.appendChild(
    submitButton(key, "Keep", function () {
      var draft = draftOf(key);
      if (draft.reason.trim() === "" || draft.until === "") {
        state.officerStatuses[key] = EMPTY_FIELDS_MESSAGE;
        refreshBoard();
        return;
      }
      postOfficer(key, "keep", { party: row.name, reason: draft.reason, until: draft.until });
    })
  );
  form.appendChild(statusText(key));
  return form;
}

function resolveForm(row) {
  var key = "resolve|" + row.ref;
  var form = el("span");
  form.className = "pr-block-controls";
  form.appendChild(draftInput(key, "reason", "how it was handled", "text"));
  form.appendChild(
    submitButton(key, "Resolve", function () {
      var draft = draftOf(key);
      if (draft.reason.trim() === "") {
        state.officerStatuses[key] = EMPTY_FIELDS_MESSAGE;
        refreshBoard();
        return;
      }
      postOfficer(key, "resolve", { ref: row.ref, reason: draft.reason });
    })
  );
  form.appendChild(statusText(key));
  return form;
}

function rowTitle(row) {
  if (row.kind === "ask") {
    var askAnchor = textEl("a", row.label);
    askAnchor.href = "#today";
    return askAnchor;
  }
  if (row.kind === "pr") {
    return link(row.url, row.label);
  }
  return textEl("strong", row.starred ? "\u2605 " + row.label : row.label);
}

function rowActions(bucket, row) {
  var actions = el("div");
  actions.className = "notice-actions";
  if (bucket === "revive" || bucket === "finish") {
    actions.appendChild(renderPartyReviveControls({ name: row.name }));
    return actions;
  }
  if (bucket === "close") {
    actions.appendChild(classedText("code", row.close_command, "muted"));
    return actions;
  }
  if (bucket === "drop") {
    actions.appendChild(keepForm(row));
    actions.appendChild(classedText("code", row.close_command, "muted"));
    return actions;
  }
  if (bucket === "pendings") {
    actions.appendChild(resolveForm(row));
    return actions;
  }
  actions.appendChild(classedText("code", row.command, "muted"));
  return actions;
}

function renderRow(bucket, row) {
  var article = el("article");
  article.className = "card officer-row";
  article.appendChild(rowTitle(row));
  article.appendChild(classedText("span", row.reason, "muted"));
  article.appendChild(rowActions(bucket, row));
  return article;
}

function renderBucket(section, model, entry) {
  var bucket = model[entry[0]];
  section.appendChild(textEl("h3", entry[1] + " (" + (bucket.rows.length + bucket.more) + ")"));
  appendAll(
    section,
    bucket.rows.map(function (row) {
      return renderRow(entry[0], row);
    })
  );
  if (bucket.more > 0) {
    section.appendChild(classedText("p", "+" + bucket.more + " more", "muted"));
  }
}

function renderKeeps(section, keeps) {
  section.appendChild(textEl("h3", "keeps (" + keeps.length + ")"));
  keeps.forEach(function (keep) {
    var key = "unkeep|" + keep.party;
    var article = el("article");
    article.className = "card officer-row";
    article.appendChild(textEl("strong", keep.party));
    article.appendChild(
      classedText("span", (keep.expired ? "keep expired " : "kept until ") + keep.until + ": " + keep.reason, "muted")
    );
    article.appendChild(
      submitButton(key, "Unkeep", function () {
        postOfficer(key, "unkeep", { party: keep.party });
      })
    );
    article.appendChild(statusText(key));
    section.appendChild(article);
  });
}

function renderResolved(section, resolved) {
  var details = el("details");
  details.appendChild(textEl("summary", "resolved (" + resolved.length + ")"));
  resolved.forEach(function (entry) {
    var key = "reopen|" + entry.ref;
    var article = el("article");
    article.className = "card officer-row";
    article.appendChild(textEl("strong", entry.ref));
    article.appendChild(classedText("span", entry.text + " - " + entry.reason, "muted"));
    article.appendChild(
      submitButton(key, "Reopen", function () {
        postOfficer(key, "reopen", { ref: entry.ref });
      })
    );
    article.appendChild(statusText(key));
    details.appendChild(article);
  });
  section.appendChild(details);
}

export function renderOfficer(model) {
  var section = document.getElementById("officer");
  clear(section);
  section.appendChild(textEl("h2", "officer"));
  var shown = BUCKETS.filter(function (entry) {
    return model[entry[0]].rows.length > 0;
  });
  if (shown.length === 0) {
    section.appendChild(classedText("p", "nothing to do", "muted"));
  }
  shown.forEach(function (entry) {
    renderBucket(section, model, entry);
  });
  if (model.keeps.length > 0) {
    renderKeeps(section, model.keeps);
  }
  if (model.resolved.length > 0) {
    renderResolved(section, model.resolved);
  }
}
