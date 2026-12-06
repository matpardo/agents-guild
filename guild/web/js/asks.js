import { sessionToken } from "./session.js";
import { answered, askDetails, state } from "./state.js";
import { appendAll, classedText, clear, datesEl, el, link, textEl } from "./dom.js";
import { explain } from "./tooltips.js";
import { NO_SESSION_MESSAGE, apiGet, askUrl, errorMessage, sendPost } from "./api.js";
import { confirmDialog, renderRowMenu } from "./menus.js";
import { refreshBoard } from "./refresh.js";

var ANSWERED_ASKS_URL = "/api/asks/answered";

var EMPTY_ANSWER_MESSAGE = "write an answer first";

var OTHER_CHOICE = -1;

function appendBold(parent, line) {
  var pattern = /\*\*(.+?)\*\*/g;
  var last = 0;
  var match = pattern.exec(line);
  while (match !== null) {
    parent.appendChild(document.createTextNode(line.slice(last, match.index)));
    parent.appendChild(textEl("strong", match[1]));
    last = match.index + match[0].length;
    match = pattern.exec(line);
  }
  parent.appendChild(document.createTextNode(line.slice(last)));
}

function renderAskText(text) {
  var container = el("div");
  container.className = "ask-text";
  text.split("\n\n").forEach(function (paragraph) {
    var node = el("p");
    paragraph.split("\n").forEach(function (line, index) {
      if (index > 0) {
        node.appendChild(el("br"));
      }
      appendBold(node, line);
    });
    container.appendChild(node);
  });
  return container;
}

function contextOpen(id) {
  return state.openContexts[id] === true;
}

function blocksText(ask) {
  if (ask.blocked > 0) {
    return "blocks " + ask.blocked + " of " + ask.total_refs;
  }
  return "blocks 0 of " + ask.total_refs + " (may be stale)";
}

function postAskAction(askId, action, payload) {
  if (sessionToken() === null) {
    state.statuses[askId] = NO_SESSION_MESSAGE;
    refreshBoard();
    return;
  }
  state.busy[askId] = true;
  state.statuses[askId] = "sending...";
  refreshBoard();
  sendPost(askUrl(askId, action), payload).then(function (result) {
    delete state.busy[askId];
    if (result.ok) {
      delete state.drafts[askId];
      delete state.choices[askId];
      delete state.statuses[askId];
    } else {
      state.statuses[askId] = errorMessage(result.body);
    }
    refreshBoard();
  });
}

function answerText(ask) {
  var choice = state.choices[ask.id];
  if (choice !== undefined && choice !== OTHER_CHOICE) {
    return ask.options[choice];
  }
  return state.drafts[ask.id] || "";
}

function submitAnswer(ask) {
  var text = answerText(ask);
  if (text.trim() === "") {
    state.statuses[ask.id] = EMPTY_ANSWER_MESSAGE;
    refreshBoard();
    return;
  }
  postAskAction(ask.id, "answer", { answer: text });
}

function submitDismiss(askId) {
  confirmDialog({
    title: "Dismiss ask #" + askId,
    message: "Close ask #" + askId + " without answering it.",
    askReason: false,
    askForce: false,
    confirmLabel: "Dismiss",
    onConfirm: function () {
      postAskAction(askId, "dismiss", {});
    },
  });
}

function recommendedIndex(ask) {
  if (ask.recommend === null) {
    return -1;
  }
  var recommend = ask.recommend.trim().toLowerCase();
  var best = -1;
  var bestAt = recommend.length;
  ask.options.forEach(function (optionText, index) {
    var needle = optionText.trim().toLowerCase();
    var at = needle === "" ? -1 : recommend.indexOf(needle);
    if (at !== -1 && at < bestAt) {
      best = index;
      bestAt = at;
    }
  });
  return best;
}

function showsOther(ask) {
  return ask.options.length === 0 || state.choices[ask.id] === OTHER_CHOICE;
}

function renderChoice(ask, index, label, tagged, onChange) {
  var card = el("label");
  card.className = "option-card";
  var radio = el("input");
  radio.type = "radio";
  radio.name = "ask-choice-" + ask.id;
  radio.checked = state.choices[ask.id] === index;
  radio.disabled = state.busy[ask.id] === true;
  radio.addEventListener("change", function () {
    state.choices[ask.id] = index;
    onChange();
  });
  card.appendChild(radio);
  card.appendChild(textEl("span", label));
  if (tagged) {
    card.appendChild(classedText("span", "recommended", "muted"));
  }
  return card;
}

function renderOptionGroup(ask, onChange) {
  var group = el("fieldset");
  group.className = "ask-options";
  group.role = "radiogroup";
  group.ariaLabel = "Answer options";
  var recommended = recommendedIndex(ask);
  ask.options.forEach(function (optionText, index) {
    group.appendChild(renderChoice(ask, index, optionText, index === recommended, onChange));
  });
  group.appendChild(renderChoice(ask, OTHER_CHOICE, "Other…", false, onChange));
  return group;
}

function renderAnswerArea(ask) {
  var area = el("textarea");
  area.className = "answer-field";
  area.rows = 3;
  area.value = state.drafts[ask.id] || "";
  area.disabled = state.busy[ask.id] === true;
  area.hidden = !showsOther(ask);
  area.dataset.askId = String(ask.id);
  return area;
}

function renderActionButton(ask, label, variant, handler) {
  var button = textEl("button", label);
  button.className = variant;
  button.type = "button";
  button.disabled = state.busy[ask.id] === true;
  button.addEventListener("click", handler);
  return button;
}

function copyShare(share, onDone) {
  var item = new ClipboardItem({
    "text/html": new Blob([share.html], { type: "text/html" }),
    "text/plain": new Blob([share.text], { type: "text/plain" }),
  });
  navigator.clipboard.write([item]).then(
    function () {
      onDone("copied");
    },
    function () {
      onDone("copy failed");
    }
  );
}

function renderCopyButton(ask, onDone) {
  var button = renderActionButton(ask, "Copy", "", function () {
    copyShare(ask.share, onDone);
  });
  button.title = "Copy question, context, options and recommendation to paste in a doc or message";
  return button;
}

function renderAskControls(ask) {
  var controls = el("div");
  controls.className = "ask-controls";
  var area = renderAnswerArea(ask);
  var answer = renderActionButton(ask, "Answer", "btn-primary", function () {
    submitAnswer(ask);
  });
  function sync() {
    area.hidden = !showsOther(ask);
    answer.disabled = state.busy[ask.id] === true || answerText(ask).trim() === "";
  }
  area.addEventListener("input", function () {
    state.drafts[ask.id] = area.value;
    sync();
  });
  if (ask.options.length > 0) {
    controls.appendChild(renderOptionGroup(ask, sync));
  }
  controls.appendChild(area);
  sync();
  var actions = el("div");
  actions.className = "ask-actions";
  actions.appendChild(answer);
  actions.appendChild(
    renderRowMenu("ask|" + ask.id, [
      {
        label: "Dismiss",
        danger: true,
        disabled: state.busy[ask.id] === true,
        handler: function () {
          submitDismiss(ask.id);
        },
      },
    ])
  );
  actions.appendChild(
    renderCopyButton(ask, function (message) {
      state.statuses[ask.id] = message;
      refreshBoard();
    })
  );
  var status = textEl("span", state.statuses[ask.id] || "");
  status.className = "ask-status";
  actions.appendChild(status);
  controls.appendChild(actions);
  return controls;
}

function detailText(tag, value, tooltip) {
  var node = textEl(tag, value);
  node.title = tooltip;
  return node;
}

function detailLink(url, label, tooltip) {
  if (typeof url !== "string" || url.indexOf("https://") !== 0) {
    return detailText("span", label, tooltip);
  }
  var anchor = link(url, label);
  anchor.title = tooltip;
  return anchor;
}

function detailLine(parts) {
  var line = el("p");
  line.className = "ask-detail-line";
  appendAll(line, parts);
  return line;
}

function renderTaskRef(ref) {
  if (ref.missing) {
    return [detailLine([detailText("strong", "task " + ref.quest + "/" + ref.tid, "Quest task the ask points at"), detailText("span", " (not found)", "The task no longer exists in the local database")])];
  }
  var lines = [
    detailLine([
      detailText("strong", "task " + ref.quest + "/" + ref.tid, "Quest task the ask points at"),
      detailText("span", " " + ref.title + " [" + ref.state + "]", "Task title and current state"),
      detailText("span", ref.epic ? " epic: " + ref.epic : "", "SDD epic the task belongs to"),
    ]),
  ];
  return lines;
}

function renderTaskPaths(ref) {
  var lines = [];
  if (ref.missing || ref.kind !== "task") {
    return lines;
  }
  if (ref.spec) {
    lines.push(detailLine([detailText("span", "spec: ", "Path of the epic spec"), detailText("code", ref.spec, "Path of the epic spec")]));
  }
  if (ref.tasks) {
    lines.push(detailLine([detailText("span", "tasks: ", "Path of the epic task list"), detailText("code", ref.tasks, "Path of the epic task list")]));
  }
  return lines;
}

function renderCardRef(ref) {
  if (ref.missing) {
    return [detailLine([detailText("strong", "card " + ref.key, "Tracker card the ask points at"), detailText("span", " (not found)", "The card is not known locally")])];
  }
  return [
    detailLine([
      detailText("strong", "card " + ref.key, "Tracker card the ask points at"),
      detailText("span", ref.status ? " " + ref.status : "", "Card status at the last tracker sync"),
      ref.url ? detailLink(ref.url, " open card", "Open the card in the tracker") : detailText("span", "", "No tracker link configured"),
    ]),
  ];
}

function renderPrRef(ref) {
  var name = ref.ref.slice("pr:".length);
  if (ref.missing) {
    return [detailLine([detailLink(ref.url, "PR " + name, "Open the pull request on GitHub"), detailText("span", " (not found)", "The PR is not tracked locally")])];
  }
  var checks = ref.checks_passing + " passing, " + ref.checks_failing + " failing, " + ref.checks_pending + " pending";
  var parts = [
    detailLink(ref.url, "PR " + name, "Open the pull request on GitHub"),
    detailText("span", " lifecycle: " + ref.lifecycle, "Guild lifecycle of the PR"),
    detailText("span", " checks: " + checks, "CI checks at the last sync"),
  ];
  if (ref.waits) {
    parts.push(detailText("span", " waits: " + ref.waits, "What the PR waits on"));
  }
  return [detailLine(parts)];
}

function renderRefDetail(ref) {
  if (ref.kind === "task") {
    return renderTaskRef(ref);
  }
  if (ref.kind === "card") {
    return renderCardRef(ref);
  }
  return renderPrRef(ref);
}

function renderOriginDetail(origin) {
  if (origin === null) {
    return [detailLine([detailText("span", "origin: not recorded", "The ask predates origin snapshots")])];
  }
  var session = origin.session_name ? origin.session_id + " (" + origin.session_name + ")" : origin.session_id;
  var tasks = origin.in_progress.map(function (task) {
    return task.quest + "/" + task.tid + " " + task.title;
  });
  var lines = [
    detailLine([detailText("strong", "origin (at creation)", "State of the asking party when the ask was created")]),
    detailLine([detailText("span", "session: " + session, "Session that created the ask")]),
    detailLine([detailText("span", "in progress: " + (tasks.join(", ") || "none"), "Tasks in progress at creation")]),
  ];
  if (origin.handoff_path) {
    lines.push(detailLine([detailText("span", "handoff: ", "Latest handoff file of the party"), detailText("code", origin.handoff_path, "Latest handoff file of the party")]));
  }
  return lines;
}

function renderDigIn(model) {
  var dig = el("details");
  dig.className = "ask-dig-in";
  dig.appendChild(detailText("summary", "dig in", "Spec paths, origin session and resume command"));
  model.refs.forEach(function (ref) {
    appendAll(dig, renderTaskPaths(ref));
  });
  appendAll(dig, renderOriginDetail(model.origin));
  if (model.resume) {
    dig.appendChild(detailLine([detailText("span", "resume: ", "Command that reopens the asking session"), detailText("code", model.resume, "Command that reopens the asking session")]));
  }
  return dig;
}

function renderAskDetail(model) {
  var wrapper = el("div");
  wrapper.className = "ask-detail";
  model.refs.forEach(function (ref) {
    appendAll(wrapper, renderRefDetail(ref));
  });
  if (model.answer !== null) {
    wrapper.appendChild(detailLine([detailText("span", "answer:", "Answer given to the ask")]));
    wrapper.appendChild(renderAskText(model.answer));
  }
  wrapper.appendChild(renderDigIn(model));
  return wrapper;
}

function showAskDetail(container, askId) {
  clear(container);
  var model = askDetails.cache[askId];
  if (model === undefined) {
    container.appendChild(detailText("p", "loading...", "Detail is being fetched"));
    return;
  }
  container.appendChild(renderAskDetail(model));
}

function fetchAskDetail(askId, container) {
  apiGet("/api/asks/" + askId)
    .then(function (response) {
      return response.json();
    })
    .then(function (model) {
      if (typeof model.error === "string") {
        clear(container);
        container.appendChild(detailText("p", model.error, "Why the detail could not load"));
        return;
      }
      askDetails.cache[askId] = model;
      showAskDetail(container, askId);
    })
    .catch(function () {
      clear(container);
      container.appendChild(detailText("p", "detail request failed", "Why the detail could not load"));
    });
}

function renderAskDetailControl(ask) {
  var details = el("details");
  details.className = "ask-detail-control";
  details.open = askDetails.open[ask.id] === true;
  details.appendChild(detailText("summary", "detail", "Task, card and PR behind this ask, and a dig in section with the origin session"));
  var container = el("div");
  details.appendChild(container);
  if (details.open) {
    showAskDetail(container, ask.id);
    fetchAskDetail(ask.id, container);
  }
  details.addEventListener("toggle", function () {
    askDetails.open[ask.id] = details.open;
    if (details.open) {
      showAskDetail(container, ask.id);
      fetchAskDetail(ask.id, container);
    }
  });
  return details;
}

function renderAskMeta(ask) {
  var meta = el("p");
  meta.className = "muted ask-meta";
  meta.appendChild(textEl("span", ["#" + ask.id, ask.party].concat(ask.refs).join(" · ")));
  if (ask.dates !== null) {
    meta.appendChild(textEl("span", " · "));
    meta.appendChild(datesEl("span", ask.dates));
  }
  meta.appendChild(textEl("span", " · "));
  meta.appendChild(explain(textEl("span", blocksText(ask)), "ui", "askBlocks"));
  return meta;
}

function renderAsk(ask) {
  var article = el("article");
  article.className = "card ask";
  article.appendChild(textEl("strong", ask.question));
  article.appendChild(renderAskMeta(ask));

  if (ask.recommend !== null) {
    var recommend = el("div");
    recommend.className = "ask-recommend";
    recommend.appendChild(textEl("strong", "recommended:"));
    recommend.appendChild(renderAskText(ask.recommend));
    article.appendChild(recommend);
  }

  var details = el("details");
  details.open = contextOpen(ask.id);
  details.appendChild(textEl("summary", "context"));
  details.appendChild(renderAskText(ask.context));
  details.addEventListener("toggle", function () {
    state.openContexts[ask.id] = details.open;
  });
  var disclosures = el("div");
  disclosures.className = "ask-disclosures";
  disclosures.appendChild(details);
  disclosures.appendChild(renderAskDetailControl(ask));
  article.appendChild(disclosures);
  article.appendChild(renderAskControls(ask));

  return article;
}

function renderBlocked(entry) {
  var line = el("p");
  line.className = "blocked-session";
  line.appendChild(textEl("strong", entry.party));
  line.appendChild(document.createTextNode(" · "));
  line.appendChild(explain(textEl("span", entry.label), "blockedWait", entry.wait));
  if (entry.detail) {
    line.appendChild(document.createTextNode(" · "));
    line.appendChild(textEl("code", entry.detail));
  }
  return line;
}

export function ctxHighCount(parties) {
  return parties.filter(function (party) {
    return party.ctx !== null && party.ctx.high;
  }).length;
}

export function waitingHumanParties(parties) {
  return parties.filter(function (party) {
    return party.status.name === "waiting-human";
  });
}

function renderWaitingHuman(party) {
  var line = el("p");
  line.className = "blocked-session";
  line.appendChild(textEl("strong", party.name));
  line.appendChild(document.createTextNode(" · " + party.status.label + " · "));
  line.appendChild(textEl("code", party.status.detail));
  return line;
}

function renderSoloPending(entry) {
  var line = el("p");
  line.className = "blocked-session";
  line.appendChild(textEl("strong", entry.name));
  line.appendChild(document.createTextNode(" [" + entry.class + "] " + entry.repo + " · "));
  line.appendChild(textEl("code", entry.pending));
  return line;
}

function needsHeading(asks, blocked, waitingHuman, ctxHigh, solo) {
  var buckets = [
    ["asks", asks],
    ["blocked", blocked],
    ["waiting human", waitingHuman],
    ["context high", ctxHigh],
    ["solo", solo],
  ];
  var shown = buckets
    .filter(function (bucket) {
      return bucket[1] > 0;
    })
    .map(function (bucket) {
      return bucket[0] + " (" + bucket[1] + ")";
    });
  return shown.length === 0 ? "needs you" : shown.join(" · ");
}

export function renderAsks(asks, blocked, parties, soloPending, allClear) {
  var section = document.getElementById("asks");
  var ctxHigh = ctxHighCount(parties);
  var waitingHuman = waitingHumanParties(parties);
  clear(section);
  if (asks.length === 0 && blocked.length === 0 && waitingHuman.length === 0 && ctxHigh === 0 && soloPending.length === 0) {
    if (allClear) {
      section.appendChild(classedText("p", "all clear — nothing needs you", "muted"));
    }
    return;
  }
  section.appendChild(textEl("h2", needsHeading(asks.length, blocked.length, waitingHuman.length, ctxHigh, soloPending.length)));
  appendAll(section, blocked.map(renderBlocked));
  appendAll(section, waitingHuman.map(renderWaitingHuman));
  appendAll(section, soloPending.map(renderSoloPending));
  appendAll(section, asks.map(renderAsk));
}

function renderAnsweredAsk(ask) {
  var article = el("article");
  article.className = "card answered-ask";
  var head = el("div");
  head.className = "card-head";
  head.appendChild(textEl("span", "#" + ask.id));
  head.appendChild(textEl("span", ask.party));
  head.appendChild(textEl("strong", ask.question));
  article.appendChild(head);
  if (ask.answer !== null) {
    article.appendChild(textEl("strong", "answer:"));
    article.appendChild(renderAskText(ask.answer));
  }
  if (ask.dates !== null) {
    article.appendChild(datesEl("p", ask.dates));
  }
  var status = classedText("span", "", "ask-status");
  article.appendChild(
    renderCopyButton(ask, function (message) {
      status.textContent = message;
    })
  );
  article.appendChild(status);
  return article;
}

function renderAnsweredPager(model) {
  var pager = el("p");
  pager.className = "answered-pager";
  var previous = textEl("button", "newer");
  previous.type = "button";
  previous.disabled = model.page <= 1;
  previous.addEventListener("click", function () {
    answered.page = model.page - 1;
    fetchAnsweredAsks();
  });
  var next = textEl("button", "older");
  next.type = "button";
  next.disabled = model.page >= model.page_count;
  next.addEventListener("click", function () {
    answered.page = model.page + 1;
    fetchAnsweredAsks();
  });
  pager.appendChild(previous);
  pager.appendChild(textEl("span", "page " + model.page + "/" + model.page_count));
  pager.appendChild(next);
  return pager;
}

function syncAnsweredVisibility() {
  answered.details.hidden = answered.model !== null && answered.model.total === 0;
}

function renderAnsweredBody(container) {
  clear(container);
  if (answered.error !== null) {
    container.appendChild(textEl("p", answered.error));
    return;
  }
  if (answered.model === null) {
    container.appendChild(textEl("p", "loading"));
    return;
  }
  if (answered.model.total === 0) {
    container.appendChild(textEl("p", "no answered asks"));
    return;
  }
  appendAll(container, answered.model.asks.map(renderAnsweredAsk));
  container.appendChild(renderAnsweredPager(answered.model));
}

export function fetchAnsweredAsks() {
  var container = document.getElementById("answered-asks-body");
  apiGet(ANSWERED_ASKS_URL + "?page=" + answered.page)
    .then(function (response) {
      return response.json();
    })
    .then(function (model) {
      answered.error = typeof model.error === "string" ? model.error : null;
      answered.model = answered.error === null ? model : null;
      syncAnsweredVisibility();
      renderAnsweredBody(container);
    })
    .catch(function () {
      answered.error = "answered asks request failed";
      renderAnsweredBody(container);
    });
}

export function renderAnsweredAsks() {
  var section = document.getElementById("answered-asks");
  var details = el("details");
  answered.details = details;
  details.open = answered.open;
  details.appendChild(textEl("summary", "answered asks"));
  var container = el("div");
  container.id = "answered-asks-body";
  details.appendChild(container);
  details.addEventListener("toggle", function () {
    answered.open = details.open;
    if (details.open) {
      renderAnsweredBody(container);
      fetchAnsweredAsks();
    }
  });
  section.appendChild(details);
  if (details.open) {
    renderAnsweredBody(container);
  }
}
