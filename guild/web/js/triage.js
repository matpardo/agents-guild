import { state } from "./state.js";
import { appendAll, classedText, clear, el, textEl } from "./dom.js";
import { renderPartyReviveControls } from "./parties.js";
import { ideaActionButton, ideaDeleteItem } from "./ideas.js";
import { renderQuestAssign } from "./quest_board.js";
import { renderAdventurerDismiss } from "./people.js";

var SECTIONS = [
  ["parties", "parties"],
  ["quests", "quests"],
  ["ideas", "ideas"],
  ["adventurers", "done adventurers"],
  ["asks", "asks"],
];

function partyActions(row) {
  var actions = el("div");
  actions.className = "notice-actions";
  actions.appendChild(renderPartyReviveControls({ name: row.name }));
  actions.appendChild(classedText("code", row.close_command, "muted"));
  actions.appendChild(classedText("span", "close has no web action", "muted"));
  return actions;
}

function questActions(row, partyNames) {
  var actions = el("div");
  actions.appendChild(renderQuestAssign({ slug: row.slug }, partyNames));
  actions.appendChild(classedText("span", "no command to drop an open quest", "muted"));
  return actions;
}

function ideaActions(row) {
  var item = ideaDeleteItem({ id: row.id, title: row.label }, state.ideaBusy[row.id] === true);
  var actions = el("div");
  actions.className = "notice-actions";
  actions.appendChild(ideaActionButton(item.label, "danger", item.disabled, item.handler));
  actions.appendChild(classedText("span", state.ideaStatuses[row.id] || "", "ask-status"));
  return actions;
}

function askActions(row) {
  return classedText("code", row.command, "muted");
}

function rowActions(kind, row, partyNames) {
  if (kind === "parties") {
    return partyActions(row);
  }
  if (kind === "quests") {
    return questActions(row, partyNames);
  }
  if (kind === "ideas") {
    return ideaActions(row);
  }
  if (kind === "adventurers") {
    return renderAdventurerDismiss({ id: row.id });
  }
  return askActions(row);
}

function renderRow(kind, row, partyNames) {
  var article = el("article");
  article.className = "card triage-row";
  article.appendChild(textEl("strong", row.starred ? "\u2605 " + row.label : row.label));
  article.appendChild(classedText("span", row.age, "muted"));
  article.appendChild(rowActions(kind, row, partyNames));
  return article;
}

export function renderTriage(model, partyNames) {
  var section = document.getElementById("triage");
  clear(section);
  var shown = SECTIONS.filter(function (entry) {
    return model[entry[0]].length > 0;
  });
  section.appendChild(textEl("h2", "triage"));
  if (shown.length === 0) {
    section.appendChild(classedText("p", "nothing idle for " + model.days + " days", "muted"));
    return;
  }
  shown.forEach(function (entry) {
    section.appendChild(textEl("h3", entry[1] + " (" + model[entry[0]].length + ")"));
    appendAll(
      section,
      model[entry[0]].map(function (row) {
        return renderRow(entry[0], row, partyNames);
      })
    );
  });
}
