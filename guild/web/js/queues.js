import { state } from "./state.js";
import { appendAll, classedText, clear, el, link, plural, textEl } from "./dom.js";
import { explain, explainLabel } from "./tooltips.js";
import { postPrAction } from "./actions.js";
import { scopeKind } from "./notices.js";
import { branchEl, isManuallyBlocked, prButton, renderBlockedExternalPill, renderChecks, renderPrBlockControls, renderPrMenu, renderReasonTexts } from "./prs.js";

function actionKind(action) {
  return action.split(":")[0];
}

function isReadyToMerge(entry) {
  return entry.human_state === "ready" || entry.human_state === "ready (CI pending)";
}

function renderReadyPill(entry) {
  var pill = textEl("span", entry.human_state);
  pill.className = "pill lifecycle-ready";
  return explain(pill, "queueState", entry.human_state);
}

var PARTY_COLOR_COUNT = 8;

export function partyColorIndex(name) {
  var hash = 0;
  for (var i = 0; i < name.length; i++) {
    hash = (hash * 31 + name.charCodeAt(i)) % 1000003;
  }
  return hash % PARTY_COLOR_COUNT;
}

function renderPartyTag(partyName, highlightParty) {
  if (highlightParty !== "" && highlightParty !== partyName) {
    return classedText("span", partyName, "muted");
  }
  return classedText("span", partyName, "pill party-pill party-color-" + partyColorIndex(partyName));
}

function renderQueueEntryHead(entry, highlightParty) {
  var head = el("div");
  head.className = "queue-entry-head";
  head.appendChild(link(entry.url, entry.ref));
  if (entry.branch) {
    head.appendChild(branchEl(entry.branch));
  }
  entry.labels.forEach(function (label) {
    if (label === "blocked-external") {
      head.appendChild(renderBlockedExternalPill(entry.blocked_external));
      if (isManuallyBlocked(entry.blocked_external)) {
        head.appendChild(textEl("span", entry.blocked_external));
      }
      return;
    }
    var pill = textEl("span", label);
    pill.className = "pill lifecycle-" + label;
    head.appendChild(explainLabel(pill, label));
  });
  if (isReadyToMerge(entry)) {
    head.appendChild(renderReadyPill(entry));
  }
  head.appendChild(renderChecks(entry));
  head.appendChild(renderPartyTag(entry.party, highlightParty));
  head.appendChild(textEl("span", entry.task || "-"));
  head.appendChild(renderPrMenu(entry.ref, entry.blocked_external, "queue"));
  return head;
}

function renderQueueDetail(entry) {
  var lines = entry.blockers.concat(entry.human_missing, entry.waits.map(function (wait) {
    return "wait: " + wait;
  }), entry.gates.map(function (gate) {
    return "gate: " + gate;
  }), entry.notes.map(function (note) {
    return "note: " + note;
  }));
  if (lines.length === 0) {
    return null;
  }
  var details = el("details");
  details.className = "queue-detail";
  details.open = state.queueDetailOpen[entry.ref] === true;
  details.addEventListener("toggle", function () {
    state.queueDetailOpen[entry.ref] = details.open;
  });
  details.appendChild(explain(textEl("summary", "ready-check (" + lines.length + ")"), "ui", "queueDetail"));
  var list = el("ul");
  appendAll(list, lines.map(function (line) {
    return textEl("li", line);
  }));
  details.appendChild(list);
  return details;
}

function renderAckButton(entry) {
  return prButton("queue", entry.ref, "Mark " + plural(entry.unseen_comments, "comment", "comments") + " read", function () {
    postPrAction("queue", entry.ref, "ack", {});
  });
}

function renderQueueSummary(entry) {
  var summary = el("p");
  summary.className = "queue-reason";
  if (entry.next_action) {
    summary.appendChild(document.createTextNode("\u25b6 next action: "));
  }
  summary.appendChild(explain(classedText("span", entry.state, "pill queue-state-" + entry.state), "queueState", entry.state));
  summary.appendChild(document.createTextNode(" \u00b7 unblocks " + entry.unblocks + " \u2014 "));
  summary.appendChild(explain(textEl("span", entry.action), "queueAction", actionKind(entry.action)));
  return summary;
}

function renderQueueEntry(entry, highlightParty) {
  var item = el("li");
  item.className = "queue-entry queue-" + entry.state;
  item.value = entry.position;
  item.appendChild(renderQueueEntryHead(entry, highlightParty));
  item.appendChild(renderQueueSummary(entry));
  item.appendChild(renderPrBlockControls(entry.ref, entry.blocked_external, "queue"));
  if (entry.unseen_comments > 0) {
    item.appendChild(renderAckButton(entry));
  }
  if (entry.why) {
    item.appendChild(classedText("p", entry.why, "queue-reason"));
  }
  appendAll(item, renderReasonTexts(entry.reasons));
  var detail = renderQueueDetail(entry);
  if (detail) {
    item.appendChild(detail);
  }
  return item;
}

function renderMainRow(row) {
  if (row.external !== null) {
    var blocked = "MAIN BLOCKED (" + row.external + ") " + row.repo + " \u2192 re-run main once " + row.external + " is fixed";
    return explain(classedText("p", blocked, "queue-main-red"), "ui", "mainBlocked");
  }
  var text = "MAIN RED " + row.repo + " \u2014 " + row.reason + " (" + row.source + ") \u2192 fix before anything";
  return explain(classedText("p", text, "queue-main-red"), "ui", "mainRed");
}

function renderNextToMerge(head, highlightParty) {
  if (head === null) {
    return explain(classedText("p", "no PR ready to merge", "muted"), "ui", "noMergeReady");
  }
  var line = el("p");
  line.className = "queue-next-to-merge";
  line.appendChild(document.createTextNode("next to merge: "));
  line.appendChild(link(head.url, head.ref));
  line.appendChild(document.createTextNode(" ("));
  line.appendChild(renderPartyTag(head.party, highlightParty));
  line.appendChild(document.createTextNode(")"));
  return explain(line, "ui", "nextToMerge");
}

function renderMergeQueue(queue, highlightParty) {
  var article = el("article");
  article.className = "card merge-queue";
  var head = el("div");
  head.className = "card-head";
  head.appendChild(explain(textEl("strong", queue.scope), "scope", scopeKind(queue.scope)));
  head.appendChild(explain(textEl("span", queue.synced_label), "ui", "synced"));
  article.appendChild(head);
  appendAll(article, queue.main.map(renderMainRow));
  article.appendChild(renderNextToMerge(queue.head, highlightParty));
  var list = el("ol");
  list.className = "queue-list";
  appendAll(
    list,
    queue.queue.map(function (entry) {
      return renderQueueEntry(entry, highlightParty);
    })
  );
  article.appendChild(list);
  return article;
}

function renderReadyItem(item) {
  var row = el("li");
  row.className = "ready-item";
  row.appendChild(link(item.url, item.ref));
  row.appendChild(textEl("span", item.title));
  row.appendChild(textEl("span", item.party === null ? "from " + item.from : item.party));
  if (item.review_first) {
    var pill = textEl("span", "review first");
    pill.className = "pill lifecycle-ready";
    row.appendChild(explain(pill, "flag", "review first"));
  }
  var notes = el("div");
  notes.className = "ready-notes";
  item.notes.forEach(function (note) {
    notes.appendChild(classedText("p", "note: " + note, "muted"));
  });
  row.appendChild(notes);
  return row;
}

export function renderReadyForYou(items) {
  var section = document.getElementById("ready-for-you");
  clear(section);
  if (items.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "ready for you"));
  var list = el("ol");
  appendAll(list, items.map(renderReadyItem));
  section.appendChild(list);
}

function renderReviewStatePill(humanState) {
  var pill = classedText("span", humanState, "pill queue-state-" + humanState.split(" ")[0]);
  return explain(pill, "queueState", humanState);
}

function renderReviewItem(item) {
  var row = el("li");
  row.className = "ready-item";
  row.appendChild(link(item.url, item.ref));
  row.appendChild(textEl("span", item.title));
  row.appendChild(textEl("span", item.owner));
  row.appendChild(renderReviewStatePill(item.human_state));
  if (item.checks) {
    row.appendChild(classedText("span", item.checks, "muted"));
  }
  var notes = el("div");
  notes.className = "ready-notes";
  item.missing.forEach(function (text) {
    notes.appendChild(classedText("p", "missing: " + text, "muted"));
  });
  row.appendChild(notes);
  return row;
}

export function renderReadyForReview(items) {
  var section = document.getElementById("ready-for-review");
  clear(section);
  if (items.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "ready for review (" + items.length + ")"));
  var list = el("ol");
  appendAll(list, items.map(renderReviewItem));
  section.appendChild(list);
}

export function renderMergeQueues(queues, highlightParty) {
  var section = document.getElementById("merge-queues");
  document.getElementById("pr-filter-slot").appendChild(document.getElementById("pr-filter"));
  clear(section);
  if (queues.length === 0) {
    return;
  }
  var head = el("div");
  head.className = "section-head";
  head.appendChild(textEl("h2", "merge queue"));
  head.appendChild(document.getElementById("pr-filter"));
  section.appendChild(head);
  appendAll(
    section,
    queues.map(function (queue) {
      return renderMergeQueue(queue, highlightParty);
    })
  );
  section.appendChild(classedText("p", "guild never merges: merge in this order by hand", "muted"));
}
