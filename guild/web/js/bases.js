import { state } from "./state.js";
import { appendAll, classedText, clear, el, plural, textEl } from "./dom.js";
import { explain } from "./tooltips.js";
import { postBaseAction, postReviveAll } from "./actions.js";
import { refreshBoard } from "./refresh.js";

export function reviveAllModel(data) {
  var any = data.parties.concat(data.adventurers).some(function (entry) {
    return entry.revivable;
  });
  return {
    revivable: any,
    starredRevivable: data.parties.some(function (party) {
      return party.starred && party.revivable;
    }),
    confirm: state.reviveAll.confirm,
    busy: state.reviveAll.busy,
    status: state.reviveAll.status,
    result: state.reviveAll.result,
  };
}

function reviveButton(model, kind, label, confirmLabel, tooltipKey, url) {
  var button = explain(textEl("button", model.confirm === kind ? confirmLabel : label), "ui", tooltipKey);
  button.type = "button";
  button.disabled = model.busy;
  button.addEventListener("click", function () {
    if (state.reviveAll.confirm !== kind) {
      state.reviveAll.confirm = kind;
      refreshBoard();
      return;
    }
    postReviveAll(url);
  });
  return button;
}

export function renderReviveAll(model) {
  var section = document.getElementById("revive-all");
  clear(section);
  if (model.revivable) {
    section.appendChild(reviveButton(model, "all", "Revive all", "Confirm revive all", "reviveAll", "/api/revive"));
  }
  if (model.starredRevivable) {
    section.appendChild(
      reviveButton(model, "starred", "Revive starred", "Confirm revive starred", "reviveStarred", "/api/revive/starred")
    );
  }
  if (model.status !== "") {
    section.appendChild(classedText("span", model.status, "ask-status"));
  }
  if (model.result !== "") {
    section.appendChild(classedText("pre", model.result, "ask-status"));
  }
}

function renderBaseRow(entry) {
  var line = el("p");
  line.className = "base-row";
  var pillClass = "muted";
  if (entry.paused) {
    pillClass = "pill lifecycle-blocked-external";
  } else if (entry.warn) {
    pillClass = "pill res-warn";
  }
  var pill = classedText("span", entry.text, pillClass);
  pill.title = entry.text;
  line.appendChild(pill);
  var action = entry.paused ? "resume" : "pause";
  var button = textEl("button", action);
  button.type = "button";
  button.addEventListener("click", function () {
    postBaseAction(entry.repo, action);
  });
  line.appendChild(button);
  if (state.baseStatuses[entry.repo]) {
    line.appendChild(classedText("span", state.baseStatuses[entry.repo], "ask-status"));
  }
  return line;
}

function basesSummary(bases) {
  var behind = bases.filter(function (entry) {
    return entry.warn;
  }).length;
  var paused = bases.filter(function (entry) {
    return entry.paused;
  }).length;
  var text = plural(bases.length, "base", "bases");
  if (behind > 0) {
    text += " · " + behind + " behind";
  }
  if (paused > 0) {
    text += " · " + paused + " paused";
  }
  var tone = behind > 0 || paused > 0 ? "bases-summary bases-warn" : "bases-summary muted";
  return classedText("summary", text, tone);
}

export function renderBases(bases) {
  var section = document.getElementById("bases");
  clear(section);
  if (bases.length === 0) {
    return;
  }
  var details = el("details");
  details.className = "bases-panel";
  details.open = state.basesOpen;
  details.addEventListener("toggle", function () {
    state.basesOpen = details.open;
  });
  details.appendChild(basesSummary(bases));
  appendAll(details, bases.map(renderBaseRow));
  section.appendChild(details);
}
