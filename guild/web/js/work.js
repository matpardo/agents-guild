import { state } from "./state.js";
import { appendAll, classedText, clear, datesEl, el, link, option, shortLocalDate, textEl } from "./dom.js";
import { explain } from "./tooltips.js";
import { confirmDialog, renderRowMenu } from "./menus.js";
import { postMemoryAction, postTaskDiscard, postTaskMove } from "./actions.js";
import { scopeKind } from "./notices.js";
import { ideaActionButton } from "./ideas.js";
import { renderPrList } from "./prs.js";
import { postQuest } from "./quest_board.js";
import { refreshBoard } from "./refresh.js";

var MEMORY_PREVIEW_COUNT = 3;
function renderMemoryItem(item, collapsed) {
  var article = el("article");
  article.className = "card memory";
  var head = el("div");
  head.className = "card-head";
  head.appendChild(textEl("span", item.id));
  if (item.flagged) {
    var flagBadge = textEl("span", "flagged");
    flagBadge.className = "badge memory-flagged";
    head.appendChild(flagBadge);
  }
  head.appendChild(
    renderRowMenu("memory|" + item.id, [
      {
        label: "Remove",
        danger: true,
        disabled: state.memoryBusy[item.id] === true,
        handler: function () {
          confirmDialog({
            title: "Remove memory " + item.id,
            message: "Remove this memory item from " + item.party + ": " + item.text,
            askReason: false,
            askForce: false,
            confirmLabel: "Remove",
            onConfirm: function () {
              postMemoryAction(item.party, item.id.split("/")[1]);
            },
          });
        },
      },
    ])
  );
  article.appendChild(head);
  var text = textEl("p", item.text);
  text.className = collapsed ? "memory-text memory-clamped" : "memory-text";
  article.appendChild(text);
  var status = textEl("span", state.memoryStatuses[item.id] || "");
  status.className = "ask-status";
  article.appendChild(status);
  return article;
}

export function renderMemory(items, showAll) {
  var section = document.getElementById("memory");
  clear(section);
  if (items.length === 0) {
    return;
  }
  var notLoaded = items.filter(function (item) {
    return item.fits_session === false;
  }).length;
  var overflow = notLoaded > 0 ? ", " + notLoaded + " not loaded at session start" : "";
  section.appendChild(textEl("h2", "memory (" + items.length + overflow + ")"));
  var collapsed = !showAll && items.length > MEMORY_PREVIEW_COUNT;
  var shown = collapsed ? items.slice(0, MEMORY_PREVIEW_COUNT) : items;
  appendAll(
    section,
    shown.map(function (item) {
      return renderMemoryItem(item, collapsed);
    })
  );
  if (items.length <= MEMORY_PREVIEW_COUNT) {
    return;
  }
  var toggle = textEl("button", showAll ? "show fewer" : "show all " + items.length);
  toggle.type = "button";
  toggle.addEventListener("click", function () {
    state.memoryShowAll = !state.memoryShowAll;
    refreshBoard();
  });
  section.appendChild(toggle);
}

function renderDriftEntry(entry) {
  var article = el("article");
  article.className = "card drift";
  article.appendChild(textEl("h3", entry.project));
  article.appendChild(explain(textEl("p", entry.scope), "scope", scopeKind(entry.scope)));
  var ruleNames = Object.keys(entry.findings);
  if (ruleNames.length === 0) {
    article.appendChild(textEl("p", "no drift"));
    return article;
  }
  ruleNames.forEach(function (rule) {
    var findings = entry.findings[rule];
    article.appendChild(explain(textEl("h4", rule + " (" + findings.length + ")"), "drift", rule));
    var list = el("ul");
    findings.forEach(function (finding) {
      list.appendChild(textEl("li", finding.text));
    });
    article.appendChild(list);
  });
  return article;
}

export function renderPartyDrift(partyDrift) {
  if (partyDrift.findings.length === 0) {
    return null;
  }
  var block = el("div");
  block.className = "party-drift";
  block.appendChild(textEl("h4", "drift"));
  var list = el("ul");
  partyDrift.findings.forEach(function (finding) {
    list.appendChild(textEl("li", finding));
  });
  block.appendChild(list);
  if (partyDrift.more > 0) {
    block.appendChild(textEl("p", partyDrift.more + " more"));
  }
  return block;
}

export function filterDriftByParties(drift, parties) {
  return drift.map(function (entry) {
    var findings = {};
    Object.keys(entry.findings).forEach(function (rule) {
      var kept = entry.findings[rule].filter(function (finding) {
        return finding.party !== null && parties.indexOf(finding.party) !== -1;
      });
      if (kept.length > 0) {
        findings[rule] = kept;
      }
    });
    return { project: entry.project, scope: entry.scope, findings: findings };
  });
}

export function renderDrift(drift) {
  var section = document.getElementById("drift");
  clear(section);
  if (drift.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "drift"));
  appendAll(section, drift.map(renderDriftEntry));
}

function renderTaskMoveSelect(quest, task) {
  var select = el("select");
  var placeholder = textEl("option", "move to...");
  placeholder.value = "";
  select.appendChild(placeholder);
  quest.move_targets.forEach(function (target) {
    var option = textEl("option", target.open ? target.slug + " (open)" : target.slug);
    option.value = target.slug;
    select.appendChild(option);
  });
  select.addEventListener("change", function () {
    if (select.value === "") {
      return;
    }
    postTaskMove(quest.slug, task.tid, select.value);
  });
  return select;
}

function taskMenuItems(quest, task) {
  var key = quest.slug + "/" + task.tid;
  var items = [];
  var movable = task.state === "queued" || task.state === "blocked";
  if (movable && quest.move_targets.length > 0) {
    items.push({
      label: "Move to...",
      danger: false,
      disabled: false,
      handler: function () {
        state.taskMoveOpen[key] = true;
        refreshBoard();
      },
    });
  }
  if (task.state !== "done") {
    items.push({
      label: "Discard",
      danger: true,
      disabled: false,
      handler: function () {
        confirmDialog({
          title: "Discard " + task.tid,
          message: "Discard " + task.tid + " (" + task.title + ") from " + quest.slug + ". It can be restored later.",
          askReason: true,
          askForce: true,
          confirmLabel: "Discard",
          onConfirm: function (result) {
            postTaskDiscard(quest.slug, task.tid, "discard", { reason: result.reason, force: result.force });
          },
        });
      },
    });
  }
  return items;
}

function renderTaskControls(quest, task) {
  var key = quest.slug + "/" + task.tid;
  var controls = el("span");
  controls.className = "task-controls";
  if (state.taskMoveOpen[key]) {
    controls.appendChild(renderTaskMoveSelect(quest, task));
  }
  controls.appendChild(classedText("span", state.taskMoveStatuses[key] || "", "ask-status"));
  controls.appendChild(classedText("span", state.taskDiscardStatuses[key] || "", "ask-status"));
  return controls;
}

function appendTaskMenu(head, quest, task) {
  var items = taskMenuItems(quest, task);
  if (items.length === 0) {
    return;
  }
  head.appendChild(renderRowMenu("task|" + quest.slug + "/" + task.tid, items));
}

function renderDiscardedTask(quest, task) {
  var item = el("li");
  item.className = "task task-discarded";
  var head = el("div");
  head.className = "task-head";
  head.appendChild(textEl("span", task.tid));
  head.appendChild(textEl("span", task.title));
  item.appendChild(head);
  item.appendChild(classedText("p", "discarded by " + task.by + " on " + shortLocalDate(task.at) + ": " + task.reason, "muted"));
  item.appendChild(
    ideaActionButton("Restore", "", false, function () {
      postTaskDiscard(quest.slug, task.tid, "restore", {});
    })
  );
  item.appendChild(classedText("span", state.taskDiscardStatuses[quest.slug + "/" + task.tid] || "", "ask-status"));
  return item;
}

function renderDiscardedTasks(quest) {
  var details = el("details");
  details.className = "discarded-tasks";
  details.appendChild(textEl("summary", "Discarded (" + quest.discarded.length + ")"));
  var list = el("ul");
  list.className = "task-list";
  appendAll(
    list,
    quest.discarded.map(function (task) {
      return renderDiscardedTask(quest, task);
    })
  );
  details.appendChild(list);
  return details;
}

function renderTask(quest, task) {
  var item = el("li");
  item.className = "task task-" + task.state;
  var head = el("div");
  head.className = "task-head";
  head.appendChild(textEl("span", task.tid));
  head.appendChild(textEl("span", task.title));
  if (task.no_sdd) {
    head.appendChild(classedText("span", "no sdd", "muted"));
  }
  var taskState = textEl("span", task.state);
  taskState.className = "state state-" + task.state;
  head.appendChild(explain(taskState, "taskState", task.state));
  if (task.card_url) {
    head.appendChild(link(task.card_url, task.tid + " card"));
  }
  appendTaskMenu(head, quest, task);
  item.appendChild(head);
  if (task.dates) {
    item.appendChild(datesEl("p", task.dates));
  }
  item.appendChild(renderTaskControls(quest, task));
  if (task.summary) {
    item.appendChild(textEl("p", task.summary));
  }
  if (task.blocked_reason) {
    item.appendChild(textEl("p", "blocked: " + task.blocked_reason));
  }
  var prList = renderPrList(task.prs);
  if (prList) {
    item.appendChild(prList);
  }
  return item;
}

function renderCloseBlockerList(label, items) {
  if (items.length === 0) {
    return null;
  }
  var block = el("div");
  block.className = "party-drift";
  block.appendChild(textEl("h4", label));
  var list = el("ul");
  items.forEach(function (item) {
    list.appendChild(textEl("li", item));
  });
  block.appendChild(list);
  return block;
}

function renderCloseBlockers(blockers) {
  var wrapper = el("div");
  var badge = textEl("span", "can't close: drift");
  badge.className = "status-badge badge-warn";
  wrapper.appendChild(explain(badge, "ui", "closeBlocked"));
  var sections = [
    renderCloseBlockerList("yours", blockers.own),
    renderCloseBlockerList(
      "other parties",
      blockers.foreign.map(function (item) {
        return item.text + " (party " + item.party + ")";
      })
    ),
  ];
  sections.forEach(function (section) {
    if (section) {
      wrapper.appendChild(section);
    }
  });
  return wrapper;
}

function renderQuestRelease(quest) {
  var actions = el("div");
  actions.className = "notice-actions";
  actions.appendChild(
    ideaActionButton("Release", "", state.questBusy[quest.slug] === true, function () {
      postQuest("/api/quests/" + quest.slug + "/release", {}, quest.slug, function () {});
    })
  );
  actions.appendChild(classedText("span", state.questStatuses[quest.slug] || "", "ask-status"));
  return actions;
}

function renderQuestOrder(quest) {
  var actions = el("div");
  actions.className = "notice-actions";
  actions.appendChild(textEl("span", "runs after: "));
  var select = el("select");
  select.dataset.focusKey = "quest-" + quest.slug + "-order";
  var none = option("");
  none.textContent = "no order";
  select.appendChild(none);
  quest.order_options.forEach(function (slug) {
    select.appendChild(option(slug));
  });
  select.value = quest.after === null ? "" : quest.after;
  select.disabled = state.questBusy[quest.slug] === true;
  select.addEventListener("change", function () {
    postQuest(
      "/api/quests/" + quest.slug + "/order",
      { after: select.value === "" ? null : select.value },
      quest.slug,
      function () {}
    );
  });
  actions.appendChild(select);
  return actions;
}

export function renderQuest(quest) {
  var article = el("div");
  article.className = "quest";
  article.appendChild(textEl("h4", quest.slug + " — " + quest.title));
  if (quest.dates) {
    article.appendChild(datesEl("p", quest.dates));
  }
  if (quest.close_blockers) {
    article.appendChild(renderCloseBlockers(quest.close_blockers));
  }
  var list = el("ul");
  list.className = "task-list";
  appendAll(
    list,
    quest.tasks.map(function (task) {
      return renderTask(quest, task);
    })
  );
  article.appendChild(list);
  if (quest.discarded.length > 0) {
    article.appendChild(renderDiscardedTasks(quest));
  }
  if (quest.order_options.length > 0 || quest.after !== null) {
    article.appendChild(renderQuestOrder(quest));
  }
  if (quest.releasable) {
    article.appendChild(renderQuestRelease(quest));
  }
  return article;
}
