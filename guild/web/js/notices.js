import { sessionToken } from "./session.js";
import { state } from "./state.js";
import { appendAll, classedText, clear, el, option, textEl } from "./dom.js";
import { explain } from "./tooltips.js";
import { NO_SESSION_MESSAGE, errorMessage, noticeUrl, sendPost } from "./api.js";
import { refreshBoard } from "./refresh.js";

var NOTICE_FORM_FOCUS_KEY = "notice-form";

var NOTICE_TTLS = ["1h", "8h", "1d", "3d"];

var RAID_PAUSE_CONFIRM_TEXT = "Pausing tells members to hand off.";

export function scopeKind(scope) {
  if (scope === "guild") {
    return "guild";
  }
  if (scope.indexOf("project:") === 0) {
    return "project";
  }
  if (scope.indexOf("raid:") === 0) {
    return "raid";
  }
  return "";
}

function postNoticeAction(noticeId, action) {
  if (sessionToken() === null) {
    state.noticeStatuses[noticeId] = NO_SESSION_MESSAGE;
    refreshBoard();
    return;
  }
  state.noticeBusy[noticeId] = true;
  state.noticeStatuses[noticeId] = "sending...";
  refreshBoard();
  sendPost(noticeUrl(noticeId, action), {}).then(function (result) {
    delete state.noticeBusy[noticeId];
    if (result.ok) {
      delete state.noticeStatuses[noticeId];
    } else {
      state.noticeStatuses[noticeId] = errorMessage(result.body);
    }
    refreshBoard();
  });
}

function postSeenAll() {
  if (sessionToken() === null) {
    state.noticeAllStatus = NO_SESSION_MESSAGE;
    refreshBoard();
    return;
  }
  state.noticeBusy.all = true;
  state.noticeAllStatus = "sending...";
  refreshBoard();
  sendPost("/api/notices/seen-all", {}).then(function (result) {
    delete state.noticeBusy.all;
    state.noticeAllStatus = result.ok ? "" : errorMessage(result.body);
    refreshBoard();
  });
}

function postNoticeCreate() {
  if (sessionToken() === null) {
    state.noticeFormStatus = NO_SESSION_MESSAGE;
    refreshBoard();
    return;
  }
  state.noticeFormBusy = true;
  state.noticeFormStatus = "sending...";
  refreshBoard();
  sendPost("/api/notices/create", state.noticeForm).then(function (result) {
    state.noticeFormBusy = false;
    state.noticeFormStatus = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      state.noticeForm = { text: "", to: state.noticeForm.to, ttl: state.noticeForm.ttl };
    }
    refreshBoard();
  });
}

function postRaidAction(raidName, action) {
  if (sessionToken() === null) {
    state.raidStatuses[raidName] = NO_SESSION_MESSAGE;
    refreshBoard();
    return;
  }
  state.raidBusy[raidName] = true;
  state.raidStatuses[raidName] = "sending...";
  refreshBoard();
  sendPost("/api/raids/" + raidName + "/" + action, {}).then(function (result) {
    delete state.raidBusy[raidName];
    if (result.ok) {
      delete state.raidPauseOpen[raidName];
      delete state.raidStatuses[raidName];
    } else {
      state.raidStatuses[raidName] = errorMessage(result.body);
    }
    refreshBoard();
  });
}

export function renderStatusBadge(status) {
  var badge = textEl("span", status.label);
  badge.className = "status-badge status-" + status.name;
  return explain(badge, "partyStatus", status.name);
}

export function renderStatusDetail(status) {
  if ((status.name !== "parked" && status.name !== "blocked" && status.name !== "waiting-human") || status.detail === null) {
    return null;
  }
  var detail = textEl("span", status.detail);
  detail.className = "status-detail";
  detail.title = status.detail;
  return detail;
}

function renderNotice(notice) {
  var article = el("article");
  article.className = "card notice";
  var head = el("div");
  head.className = "card-head";
  head.appendChild(textEl("span", "#" + notice.id));
  head.appendChild(textEl("span", notice.author));
  head.appendChild(explain(textEl("span", notice.issued), "ui", "issued"));
  head.appendChild(explain(textEl("span", notice.scope), "scope", scopeKind(notice.scope)));
  head.appendChild(explain(textEl("span", notice.time_left), "ui", "timeLeft"));
  if (!notice.seen) {
    var badge = textEl("span", "new");
    badge.className = "badge notice-new";
    head.appendChild(explain(badge, "ui", "noticeNew"));
  }
  if (notice.flagged) {
    var flagBadge = textEl("span", "flagged");
    flagBadge.className = "badge notice-flagged";
    head.appendChild(explain(flagBadge, "ui", "noticeFlagged"));
  }
  article.appendChild(head);
  article.appendChild(textEl("p", notice.text));
  article.appendChild(renderNoticeActions(notice));
  return article;
}

function renderNoticeActions(notice) {
  var actions = el("div");
  actions.className = "notice-actions";
  var label = notice.seen ? "Mark unseen" : "Mark seen";
  var action = notice.seen ? "unseen" : "seen";
  var button = textEl("button", label);
  button.type = "button";
  button.className = notice.seen ? "notice-unseen-button" : "notice-seen-button";
  button.disabled = state.noticeBusy[notice.id] === true;
  button.addEventListener("click", function () {
    postNoticeAction(notice.id, action);
  });
  actions.appendChild(button);
  var status = textEl("span", state.noticeStatuses[notice.id] || "");
  status.className = "ask-status";
  actions.appendChild(status);
  return actions;
}

function renderSeenAllControls(newCount) {
  var controls = el("div");
  controls.className = "notice-actions";
  var button = textEl("button", "Mark all seen");
  button.type = "button";
  button.disabled = state.noticeBusy.all === true || newCount === 0;
  button.addEventListener("click", postSeenAll);
  controls.appendChild(button);
  var status = textEl("span", state.noticeAllStatus);
  status.className = "ask-status";
  controls.appendChild(status);
  return controls;
}

function noticeTargets(projects, raids) {
  return projects
    .map(function (project) {
      return "project:" + project.name;
    })
    .concat(
      raids.map(function (raid) {
        return "raid:" + raid.name;
      })
    );
}

function noticeSelect(values, current, onChange) {
  var select = el("select");
  values.forEach(function (value) {
    select.appendChild(option(value));
  });
  select.value = current;
  select.disabled = state.noticeFormBusy;
  select.addEventListener("change", function () {
    onChange(select.value);
  });
  return select;
}

function renderNoticeForm(projects, raids) {
  var targets = noticeTargets(projects, raids);
  if (targets.indexOf(state.noticeForm.to) === -1) {
    state.noticeForm.to = targets.length > 0 ? targets[0] : "";
  }
  var form = el("div");
  form.className = "notice-actions notice-form";
  var input = el("input");
  input.type = "text";
  input.className = "block-reason notice-text";
  input.placeholder = "new notice";
  input.value = state.noticeForm.text;
  input.disabled = state.noticeFormBusy;
  input.dataset.focusKey = NOTICE_FORM_FOCUS_KEY;
  input.addEventListener("input", function () {
    state.noticeForm.text = input.value;
  });
  form.appendChild(input);
  form.appendChild(
    noticeSelect(targets, state.noticeForm.to, function (value) {
      state.noticeForm.to = value;
    })
  );
  form.appendChild(
    noticeSelect(NOTICE_TTLS, state.noticeForm.ttl, function (value) {
      state.noticeForm.ttl = value;
    })
  );
  var button = classedText("button", "Create notice", "btn-primary");
  button.type = "button";
  button.disabled = state.noticeFormBusy;
  button.addEventListener("click", postNoticeCreate);
  form.appendChild(button);
  var status = textEl("span", state.noticeFormStatus);
  status.className = "ask-status";
  form.appendChild(status);
  return form;
}

function renderRaidControls(raid) {
  var controls = el("span");
  controls.className = "pr-block-controls";
  var busy = state.raidBusy[raid.name] === true;
  var addButton = function (label, handler) {
    var button = textEl("button", label);
    button.type = "button";
    button.disabled = busy;
    button.addEventListener("click", handler);
    controls.appendChild(button);
  };
  if (raid.paused) {
    addButton("Resume raid", function () {
      postRaidAction(raid.name, "resume");
    });
  } else if (state.raidPauseOpen[raid.name]) {
    controls.appendChild(textEl("span", RAID_PAUSE_CONFIRM_TEXT));
    addButton("Confirm pause", function () {
      postRaidAction(raid.name, "pause");
    });
  } else {
    addButton("Pause raid", function () {
      state.raidPauseOpen[raid.name] = true;
      refreshBoard();
    });
  }
  var status = textEl("span", state.raidStatuses[raid.name] || "");
  status.className = "ask-status";
  controls.appendChild(status);
  return controls;
}

function renderRaid(raid) {
  var article = el("article");
  article.className = "card raid-card";
  article.appendChild(textEl("h3", raid.name));
  if (raid.paused) {
    article.appendChild(classedText("span", "paused", "pill lifecycle-blocked-external"));
  }
  article.appendChild(renderRaidControls(raid));
  return article;
}

export function renderRaids(raids) {
  var section = document.getElementById("raids");
  clear(section);
  if (raids.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "raids"));
  appendAll(section, raids.map(renderRaid));
}

export function renderNotices(notices, projects, raids) {
  var section = document.getElementById("notices");
  clear(section);
  var newCount = notices.filter(function (notice) {
    return !notice.seen;
  }).length;
  var details = el("details");
  details.className = "notices-section";
  details.open = state.noticesOpen;
  details.addEventListener("toggle", function () {
    state.noticesOpen = details.open;
  });
  var summary = el("summary");
  summary.appendChild(textEl("h2", "notices (" + notices.length + ") · " + newCount + " new"));
  details.appendChild(summary);
  details.appendChild(renderNoticeForm(projects, raids));
  details.appendChild(renderSeenAllControls(newCount));
  appendAll(details, notices.map(renderNotice));
  section.appendChild(details);
}
