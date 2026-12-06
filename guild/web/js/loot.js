import { sessionToken } from "./session.js";
import { state } from "./state.js";
import { appendAll, classedText, el, option, textEl } from "./dom.js";
import { NO_SESSION_MESSAGE, errorMessage, sendPost } from "./api.js";
import { ideaActionButton } from "./ideas.js";
import { confirmDialog } from "./menus.js";
import { refreshBoard } from "./refresh.js";

var LOOT_KINDS = ["unlocks", "removes", "delivers"];
var LOOT_GLYPHS = { dropped: "◆", promised: "◇" };

export function lootFraction(entries) {
  var dropped = entries.filter(function (entry) {
    return entry.state === "dropped";
  }).length;
  return dropped + "/" + entries.length;
}

function postLoot(url, payload, key, onSuccess) {
  if (sessionToken() === null) {
    state.lootStatuses[key] = NO_SESSION_MESSAGE;
    refreshBoard();
    return;
  }
  state.lootBusy[key] = true;
  state.lootStatuses[key] = "sending...";
  refreshBoard();
  sendPost(url, payload).then(function (result) {
    delete state.lootBusy[key];
    state.lootStatuses[key] = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      onSuccess();
    }
    refreshBoard();
  });
}

function lootGlyph(stateName) {
  var glyph = classedText("span", LOOT_GLYPHS[stateName], "loot-glyph loot-" + stateName);
  glyph.title = stateName;
  return glyph;
}

function renderLootDiscard(entry, statusKey, busy) {
  return ideaActionButton("Discard", "btn-danger", busy, function () {
    confirmDialog({
      title: "Discard loot #" + entry.id,
      message: "Discard " + entry.kind + ": " + entry.text,
      askReason: true,
      askForce: false,
      confirmLabel: "Discard",
      onConfirm: function (result) {
        postLoot("/api/loot/" + entry.id + "/discard", { reason: result.reason }, statusKey, function () {});
      },
    });
  });
}

function renderLootToggle(entry, statusKey, busy) {
  var next = entry.state === "dropped" ? "promised" : "dropped";
  return ideaActionButton("Mark " + next, "", busy, function () {
    postLoot("/api/loot/" + entry.id + "/set", { state: next }, statusKey, function () {});
  });
}

function renderLootEntry(entry, statusKey, editable) {
  var busy = state.lootBusy[statusKey] === true;
  var row = el("div");
  row.className = "loot-entry";
  row.appendChild(lootGlyph(entry.state));
  row.appendChild(textEl("span", entry.text));
  if (entry.source !== undefined) {
    row.appendChild(classedText("span", entry.source, "muted"));
  }
  if (!editable) {
    return row;
  }
  if (entry.source === "dungeon") {
    row.appendChild(renderLootToggle(entry, statusKey, busy));
  }
  row.appendChild(renderLootDiscard(entry, statusKey, busy));
  return row;
}

function renderLootGroup(kind, entries, statusKey, editable) {
  var group = el("div");
  group.className = "loot-group";
  group.appendChild(textEl("h4", kind));
  appendAll(
    group,
    entries.map(function (entry) {
      return renderLootEntry(entry, statusKey, editable);
    })
  );
  return group;
}

export function renderLootSection(entries, statusKey, editable) {
  var section = el("div");
  section.className = "loot";
  LOOT_KINDS.forEach(function (kind) {
    var ofKind = entries.filter(function (entry) {
      return entry.kind === kind;
    });
    if (ofKind.length > 0) {
      section.appendChild(renderLootGroup(kind, ofKind, statusKey, editable));
    }
  });
  return section;
}

export function renderLootAddForm(ownerRef) {
  var busy = state.lootBusy[ownerRef] === true;
  if (state.lootForms[ownerRef] === undefined) {
    state.lootForms[ownerRef] = { kind: LOOT_KINDS[0], text: "" };
  }
  var form = state.lootForms[ownerRef];
  var actions = el("div");
  actions.className = "notice-actions";
  var select = el("select");
  select.dataset.focusKey = "loot-kind-" + ownerRef;
  LOOT_KINDS.forEach(function (kind) {
    select.appendChild(option(kind));
  });
  select.value = form.kind;
  select.disabled = busy;
  select.addEventListener("change", function () {
    form.kind = select.value;
  });
  actions.appendChild(select);
  var input = el("input");
  input.dataset.focusKey = "loot-text-" + ownerRef;
  input.type = "text";
  input.className = "block-reason";
  input.placeholder = "loot";
  input.value = form.text;
  input.disabled = busy;
  input.addEventListener("input", function () {
    form.text = input.value;
  });
  actions.appendChild(input);
  actions.appendChild(
    ideaActionButton("Add loot", "btn-primary", busy, function () {
      postLoot("/api/loot/add", { owner: ownerRef, kind: form.kind, text: form.text }, ownerRef, function () {
        delete state.lootForms[ownerRef];
      });
    })
  );
  actions.appendChild(classedText("span", state.lootStatuses[ownerRef] || "", "ask-status"));
  return actions;
}
