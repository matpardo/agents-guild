import { state } from "./state.js";
import { appendAll, classedText, datesEl, el, link, textEl } from "./dom.js";
import { explain } from "./tooltips.js";
import { EMPTY_REASON_MESSAGE, confirmDialog, renderRowMenu } from "./menus.js";
import { postPrAction } from "./actions.js";
import { refreshBoard } from "./refresh.js";

var DEFAULT_BRANCHES = ["main", "master"];
var BLOCKED_EXTERNAL_TEXT = "blocked: manual";
function submitBlock(location, ref) {
  var key = location + "|" + ref;
  var text = state.prDrafts[key] || "";
  if (text.trim() === "") {
    state.prStatuses[key] = EMPTY_REASON_MESSAGE;
    refreshBoard();
    return;
  }
  postPrAction(location, ref, "block", { reason: text });
}

export function prButton(location, ref, label, handler) {
  var button = textEl("button", label);
  button.type = "button";
  button.disabled = state.prBusy[location + "|" + ref] === true;
  button.addEventListener("click", handler);
  return button;
}

function renderBlockInput(ref, location) {
  var key = location + "|" + ref;
  var input = el("input");
  input.type = "text";
  input.className = "block-reason";
  input.placeholder = "reason";
  input.value = state.prDrafts[key] || "";
  input.disabled = state.prBusy[key] === true;
  input.dataset.focusKey = key;
  input.addEventListener("input", function () {
    state.prDrafts[key] = input.value;
  });
  return input;
}

function relinkPayload(key) {
  var draft = state.prRelinkDrafts[key] || {};
  var payload = {};
  if ((draft.task || "").trim() !== "") {
    payload.task = draft.task.trim();
  }
  if ((draft.card || "").trim() !== "") {
    payload.card = draft.card.trim();
  }
  return payload;
}

function submitRelink(location, ref) {
  var key = location + "|" + ref;
  var payload = relinkPayload(key);
  if (payload.task === undefined && payload.card === undefined) {
    state.prStatuses[key] = "enter a task or a card";
    refreshBoard();
    return;
  }
  postPrAction(location, ref, "relink", payload);
}

function renderRelinkInput(location, ref, field, placeholder) {
  var key = location + "|" + ref;
  var input = el("input");
  input.type = "text";
  input.className = "block-reason";
  input.placeholder = placeholder;
  input.value = (state.prRelinkDrafts[key] || {})[field] || "";
  input.disabled = state.prBusy[key] === true;
  input.dataset.focusKey = key + "|" + field;
  input.addEventListener("input", function () {
    var draft = state.prRelinkDrafts[key] || {};
    draft[field] = input.value;
    state.prRelinkDrafts[key] = draft;
  });
  return input;
}

function prMenuItems(ref, blockedExternal, location) {
  var key = location + "|" + ref;
  var busy = state.prBusy[key] === true;
  var items = [];
  if (isManuallyBlocked(blockedExternal)) {
    items.push({
      label: "Unblock",
      danger: false,
      disabled: busy,
      handler: function () {
        postPrAction(location, ref, "unblock", {});
      },
    });
  } else if (!state.prBlockOpen[key]) {
    items.push({
      label: "Block manually",
      danger: false,
      disabled: busy,
      handler: function () {
        state.prBlockOpen[key] = true;
        refreshBoard();
      },
    });
  }
  if (!state.prRelinkOpen[key]) {
    items.push({
      label: "Relink",
      danger: false,
      disabled: busy,
      handler: function () {
        state.prRelinkOpen[key] = true;
        refreshBoard();
      },
    });
  }
  items.push({
    label: "Untrack",
    danger: true,
    disabled: busy,
    handler: function () {
      confirmDialog({
        title: "Untrack " + ref,
        message: "Stop tracking " + ref + " on the board.",
        askReason: false,
        askForce: false,
        confirmLabel: "Untrack",
        onConfirm: function () {
          postPrAction(location, ref, "untrack", {});
        },
      });
    },
  });
  return items;
}

export function renderPrMenu(ref, blockedExternal, location) {
  return renderRowMenu(location + "|" + ref, prMenuItems(ref, blockedExternal, location));
}

export function renderPrBlockControls(ref, blockedExternal, location) {
  var key = location + "|" + ref;
  var controls = el("span");
  controls.className = "pr-block-controls";
  if (state.prBlockOpen[key] && !isManuallyBlocked(blockedExternal)) {
    controls.appendChild(renderBlockInput(ref, location));
    controls.appendChild(
      prButton(location, ref, "Confirm block", function () {
        submitBlock(location, ref);
      })
    );
  }
  if (state.prRelinkOpen[key]) {
    controls.appendChild(renderRelinkInput(location, ref, "task", "quest/tid"));
    controls.appendChild(renderRelinkInput(location, ref, "card", "card key"));
    controls.appendChild(
      prButton(location, ref, "Confirm relink", function () {
        submitRelink(location, ref);
      })
    );
  }
  var status = textEl("span", state.prStatuses[key] || "");
  status.className = "ask-status";
  controls.appendChild(status);
  return controls;
}

export function isManuallyBlocked(reason) {
  return typeof reason === "string" && reason !== "";
}

export function renderBlockedExternalPill(reason) {
  var pill = textEl("span", BLOCKED_EXTERNAL_TEXT);
  pill.className = "pill lifecycle-blocked-external";
  explain(pill, "flag", "blocked-external");
  if (isManuallyBlocked(reason)) {
    pill.title = pill.title + " Set by a person. Reason: " + reason;
  }
  return pill;
}

export function branchEl(name) {
  var branch = textEl("span", name);
  branch.className = "branch";
  branch.title = name;
  return branch;
}

function reasonKind(reason) {
  if (reason.indexOf("unresolved thread") !== -1) {
    return "threads";
  }
  var base = reason.split(/ \(|: /)[0];
  if (base.indexOf("waits on task") === 0) {
    return "waits on task";
  }
  return base;
}

export function renderReasonTexts(reasons) {
  return reasons.map(function (reason) {
    return explain(classedText("span", reason, "muted"), "reason", reasonKind(reason));
  });
}

function prMatchesStateFilter(pr) {
  if (state.stateFilter === "all") {
    return true;
  }
  if (state.stateFilter === "needs-ask-answer") {
    return pr.needs_ask_answer;
  }
  if (state.stateFilter === "fixes-main") {
    return pr.fixes_main;
  }
  if (state.stateFilter === "fixes-flaky") {
    return pr.fixes_flaky;
  }
  if (state.stateFilter === "needs-human-pr-review") {
    return pr.needs_human_pr_review;
  }
  return pr.lifecycle === state.stateFilter;
}

export function renderChecks(pr) {
  var checks = el("span");
  if (pr.checks_failing === 0 && pr.checks_passing === 0 && pr.checks_pending === 0) {
    var none = textEl("span", "no checks");
    none.className = "checks-none";
    checks.appendChild(explain(none, "checks", "none"));
    return checks;
  }
  var failing = textEl("span", "✗" + pr.checks_failing);
  failing.className = pr.checks_failing > 0 ? "checks-failing" : "checks-clear";
  var passing = textEl("span", "✓" + pr.checks_passing);
  passing.className = "checks-passing";
  checks.appendChild(explain(failing, "checks", "failing"));
  checks.appendChild(document.createTextNode(" "));
  checks.appendChild(explain(passing, "checks", "passing"));
  if (pr.checks_pending > 0) {
    var pending = textEl("span", "⏳" + pr.checks_pending);
    pending.className = "checks-pending";
    checks.appendChild(document.createTextNode(" "));
    checks.appendChild(explain(pending, "checks", "pending"));
  }
  return checks;
}

var PR_STATE_CLASSES = {
  "fixes-main": "is-blocked",
  "needs-ask-answer": "is-blocked",
  "blocked-external": "is-blocked",
  converging: "is-waiting",
  "needs-human-pr-review": "is-waiting",
  ready: "is-ready",
};

function renderPr(pr) {
  var row = el("li");
  row.className = PR_STATE_CLASSES[pr.lifecycle] ? "pr " + PR_STATE_CLASSES[pr.lifecycle] : "pr";
  var head = el("div");
  head.className = "pr-head";
  head.appendChild(link(pr.url, pr.repo + "#" + pr.number));
  var lifecycle = textEl("span", pr.lifecycle);
  lifecycle.className = "pill lifecycle-" + pr.lifecycle;
  head.appendChild(explain(lifecycle, "lifecycle", pr.lifecycle));
  if (pr.branch) {
    head.appendChild(branchEl(pr.branch));
  }
  if (pr.fixes_main) {
    var fixesMain = textEl("span", "fixes-main");
    fixesMain.className = "pill lifecycle-fixes-main";
    head.appendChild(explain(fixesMain, "flag", "fixes-main"));
  }
  if (pr.fixes_flaky) {
    var fixesFlaky = textEl("span", "fixes-flaky");
    fixesFlaky.className = "pill lifecycle-fixes-flaky";
    head.appendChild(explain(fixesFlaky, "flag", "fixes-flaky"));
  }
  if (pr.needs_ask_answer) {
    var ask = textEl("span", "needs-ask-answer");
    ask.className = "pill lifecycle-needs-ask-answer";
    head.appendChild(explain(ask, "flag", "needs-ask-answer"));
    if (pr.ask_id !== null) {
      ask.textContent = "needs-ask-answer (ask #" + pr.ask_id + ")";
      ask.title = "An open ask refs this PR; answering ask #" + pr.ask_id + " unblocks it.";
    }
  }
  if (pr.needs_human_pr_review) {
    var review = textEl("span", "needs-human-pr-review");
    review.className = "pill lifecycle-needs-human-pr-review";
    head.appendChild(explain(review, "flag", "needs-human-pr-review"));
  }
  if (isManuallyBlocked(pr.blocked_external)) {
    head.appendChild(renderBlockedExternalPill(pr.blocked_external));
    head.appendChild(textEl("span", pr.blocked_external));
  }
  if (pr.base_branch && DEFAULT_BRANCHES.indexOf(pr.base_branch) === -1) {
    var base = textEl("span", "on " + pr.base_branch);
    base.className = "branch";
    head.appendChild(explain(base, "ui", "baseBranch"));
  }
  appendAll(head, renderReasonTexts(pr.review_reasons));
  if (pr.behind) {
    var behind = classedText("span", pr.behind, "muted");
    behind.title = "The PR branch is " + pr.behind.split(" ")[0] + " commits behind its base branch, as of its last local push.";
    head.appendChild(behind);
  }
  head.appendChild(renderChecks(pr));
  head.appendChild(renderPrMenu(pr.repo + "#" + pr.number, pr.blocked_external, "card"));
  row.appendChild(head);
  row.appendChild(renderPrBlockControls(pr.repo + "#" + pr.number, pr.blocked_external, "card"));
  if (pr.card_url) {
    row.appendChild(link(pr.card_url, pr.card));
  } else if (pr.card) {
    row.appendChild(textEl("span", pr.card));
  }
  row.appendChild(textEl("span", pr.what));
  if (pr.dates) {
    row.appendChild(datesEl("span", pr.dates));
  }
  if (pr.waits) {
    row.appendChild(textEl("span", "waits: " + pr.waits));
  }
  return row;
}

export function renderPrList(prs) {
  var visible = prs.filter(prMatchesStateFilter);
  if (visible.length === 0) {
    return null;
  }
  var list = el("ul");
  list.className = "pr-list";
  appendAll(list, visible.map(renderPr));
  return list;
}
