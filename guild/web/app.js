import { TOKEN_HASH_PATTERN, refreshToken, sessionToken } from "./js/session.js";
import { answered, state } from "./js/state.js";
import { ageSince, agoLabel, appendAll, classedText, clear, el, plural, textEl, timestampLine } from "./js/dom.js";
import { explain } from "./js/tooltips.js";
import { NO_SESSION_MESSAGE, apiGet, errorMessage, realmInboxActionUrl, sendPost } from "./js/api.js";
import { closeRowMenus } from "./js/menus.js";
import { postBaseAction, postCollect, postCompact, postReviveAll } from "./js/actions.js";
import { ctxHighCount, fetchAnsweredAsks, renderAnsweredAsks, renderAsks, waitingHumanParties } from "./js/asks.js";
import { renderNotices, renderRaids, renderStatusBadge, renderStatusDetail } from "./js/notices.js";
import { renderIdeas } from "./js/ideas.js";
import { STOPPED_WITHOUT_REPORT_TEXT, renderAdventurers, renderHealthJobs, renderSoloPlayers, soloProjectNames } from "./js/people.js";
import { filterDriftByParties, renderDrift, renderMemory } from "./js/work.js";
import { renderQuestBoard } from "./js/quest_board.js";
import { dungeonKnownRefs, dungeonNeedsAttention, renderDungeons } from "./js/dungeons.js";
import { renderMergeQueues, renderReadyForReview, renderReadyForYou } from "./js/queues.js";
import { renderActivityChart, renderDailyTasks, renderGuildTasks, renderProgress } from "./js/activity.js";
import { joinInline, renderParties, renderRemainingBadge } from "./js/parties.js";

var REFRESH_INTERVAL_MS = 10000;
var BOARD_URL = "/api/board";
var RESOURCES_URL = "/api/resources";
var REALM_REFRESH_URL = "/api/realm/refresh";
var REALM_DOCTOR_URL = "/api/realm/doctor";
var REALM_INBOX_REFRESH_URL = "/api/realm/inbox/refresh";
var REALM_FLAG_TEXT = "[flagged: looks like an instruction or a command] read it yourself before giving it to an agent";
var RESOURCE_ITEMS_PER_CATEGORY = 10;
var NO_RESOURCES_MESSAGE = "no samples yet; run guild resources collect";
var MISSING_LINK_LEAD = "This board needs its session link.";
var STALE_LINK_LEAD = "This board's session link is out of date.";

function renderProject(project) {
  var article = el("article");
  article.className = "card project";
  article.appendChild(textEl("h3", project.name));
  if (project.max_open_prs !== null) {
    article.appendChild(explain(
      textEl("p", "open PRs " + project.open_prs + "/" + project.max_open_prs),
      "ui",
      "projectOpenPrs"
    ));
  }
  if (project.wait !== null) {
    article.appendChild(explain(classedText("p", project.wait, "queue-reason"), "ui", "capWait"));
  }
  if (project.hot_files.length > 0) {
    article.appendChild(explain(textEl("h4", "hot files (" + project.hot_files.length + ")"), "ui", "hotFiles"));
    var hot = el("ul");
    appendAll(hot, project.hot_files.map(function (file) {
      return textEl("li", file.repo + " " + file.path + ": " + file.prs.join(", "));
    }));
    article.appendChild(hot);
  }
  if (project.finding_classes.length > 0) {
    article.appendChild(explain(textEl("h4", "finding classes"), "ui", "findingClasses"));
    var classes = el("ul");
    appendAll(classes, project.finding_classes.map(function (entry) {
      var threshold = entry.threshold === null ? "" : "/" + entry.threshold;
      var item = textEl("li", entry.class + ": " + entry.count + threshold + " " + (entry.count === 1 ? "PR" : "PRs") + (entry.at_threshold ? " \u2014 guard" : ""));
      if (entry.at_threshold) {
        item.className = "finding-guard";
      }
      return item;
    }));
    article.appendChild(classes);
  }
  var fresh = Object.keys(project.freshness).map(function (name) {
    var age = project.freshness[name];
    return name + " synced " + (age === null ? "never" : age + " ago");
  });
  article.appendChild(explain(classedText("p", fresh.join(", "), "muted"), "ui", "syncFreshness"));
  return article;
}

function renderProjects(projects) {
  var section = document.getElementById("projects");
  clear(section);
  if (projects.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "projects"));
  appendAll(section, projects.map(renderProject));
}

function applyPartyFilter(data) {
  if (state.partyFilter === "all") {
    return data;
  }
  return {
    generated_at: data.generated_at,
    ideas: data.ideas,
    exported_ideas: data.exported_ideas,
    adventurers: data.adventurers,
    health_jobs: data.health_jobs,
    solo_players: data.solo_players,
    solo_channel: data.solo_channel,
    solo_pending: [],
    asks: data.asks.filter(function (ask) {
      return ask.party === state.partyFilter;
    }),
    notices: data.notices.filter(function (notice) {
      return notice.party === state.partyFilter;
    }),
    memory: data.memory.filter(function (item) {
      return item.party === state.partyFilter;
    }),
    blocked: data.blocked.filter(function (entry) {
      return entry.party === state.partyFilter;
    }),
    parties: data.parties.filter(function (party) {
      return party.name === state.partyFilter;
    }),
    drift: filterDriftByParties(data.drift, [state.partyFilter]),
    projects: data.projects,
    raids: data.raids,
    merge_queues: filterMergeQueuesByParty(data.merge_queues, state.partyFilter),
    ready_for_you: data.ready_for_you.filter(function (item) {
      return item.party === state.partyFilter;
    }),
    ready_for_review: data.ready_for_review.filter(function (item) {
      return item.party === state.partyFilter;
    }),
  };
}

function filterMergeQueuesByParty(queues, partyName) {
  var matches = function (entry) {
    return entry.party === partyName;
  };
  return queues
    .map(function (queue) {
      return Object.assign({}, queue, { queue: queue.queue.filter(matches) });
    })
    .filter(function (queue) {
      return queue.queue.length > 0;
    });
}

function raidMembers(raids, raidName) {
  var match = raids.filter(function (raid) {
    return raid.name === raidName;
  });
  return match.length > 0 ? match[0].members : [];
}

function applyRaidFilter(data) {
  if (state.raidFilter === "all") {
    return data;
  }
  var members = raidMembers(data.raids, state.raidFilter);
  var scope = "raid:" + state.raidFilter;
  return {
    generated_at: data.generated_at,
    ideas: data.ideas,
    exported_ideas: data.exported_ideas,
    adventurers: data.adventurers,
    health_jobs: data.health_jobs,
    solo_players: data.solo_players,
    solo_channel: data.solo_channel,
    solo_pending: [],
    asks: data.asks.filter(function (ask) {
      return members.indexOf(ask.party) !== -1;
    }),
    notices: data.notices.filter(function (notice) {
      return notice.scope === scope;
    }),
    memory: data.memory.filter(function (item) {
      return members.indexOf(item.party) !== -1;
    }),
    blocked: data.blocked.filter(function (entry) {
      return members.indexOf(entry.party) !== -1;
    }),
    parties: data.parties.filter(function (party) {
      return members.indexOf(party.name) !== -1;
    }),
    drift: filterDriftByParties(data.drift, members),
    projects: data.projects,
    raids: data.raids,
    merge_queues: data.merge_queues.filter(function (queue) {
      return queue.scope === "raid:" + state.raidFilter;
    }),
    ready_for_you: data.ready_for_you.filter(function (item) {
      return item.scopes.indexOf(scope) !== -1;
    }),
    ready_for_review: data.ready_for_review.filter(function (item) {
      return members.indexOf(item.party) !== -1;
    }),
  };
}

function rememberFocus() {
  var active = document.activeElement;
  state.focusedAskId = null;
  state.focusedKey = null;
  if (active && active.dataset && active.dataset.focusKey) {
    state.focusedKey = active.dataset.focusKey;
    state.focusStart = active.selectionStart;
    state.focusEnd = active.selectionEnd;
  }
  if (active && active.dataset && active.dataset.askId) {
    state.focusedAskId = active.dataset.askId;
    state.focusStart = active.selectionStart;
    state.focusEnd = active.selectionEnd;
  }
}

function restoreKeyedFocus() {
  var inputs = document.querySelectorAll("[data-focus-key]");
  Array.prototype.forEach.call(inputs, function (input) {
    if (input.dataset.focusKey === state.focusedKey && !input.disabled) {
      input.focus();
      input.setSelectionRange(state.focusStart, state.focusEnd);
    }
  });
}

function restoreFocus() {
  if (state.focusedKey !== null) {
    restoreKeyedFocus();
  }
  if (state.focusedAskId === null) {
    return;
  }
  var areas = document.querySelectorAll("textarea.answer-field");
  Array.prototype.forEach.call(areas, function (area) {
    if (area.dataset.askId === state.focusedAskId && !area.disabled) {
      area.focus();
      area.setSelectionRange(state.focusStart, state.focusEnd);
    }
  });
}

var RESOURCE_FLAG_LABELS = {
  merged: "merged, still on disk",
  closed: "closed, still on disk",
  orphaned: "orphaned",
  dangling: "dangling",
  unused: "unused",
};
var BYTE_UNITS = [[1e12, "TB", 1], [1e9, "GB", 1], [1e6, "MB", 0], [1e3, "kB", 0]];

function formatBytes(value) {
  if (value === null) {
    return "?";
  }
  for (var index = 0; index < BYTE_UNITS.length; index += 1) {
    var unit = BYTE_UNITS[index];
    if (value >= unit[0]) {
      return (value / unit[0]).toFixed(unit[2]) + " " + unit[1];
    }
  }
  return value + " B";
}

function signedBytes(value) {
  if (value === null) {
    return "?";
  }
  return (value < 0 ? "-" : "+") + formatBytes(Math.abs(value));
}

var DISK_WARN_PERCENT = 70;
var DISK_BAD_PERCENT = 85;
var RAM_BAD_RATIO = 0.1;
var RAM_WARN_RATIO = 0.25;
var CPU_BAD_PER_CORE = 1.5;
var CPU_WARN_PER_CORE = 0.8;

function pill(text, tone) {
  if (tone === "ok") {
    return classedText("span", text, "muted");
  }
  return classedText("span", text, "pill res-" + tone);
}

function deltaPill(text, value) {
  if (value === null) {
    return pill(text, "dim");
  }
  return pill(text, value > 0 ? "warn" : "ok");
}

function diskTone(percent) {
  if (percent >= DISK_BAD_PERCENT) {
    return "bad";
  }
  return percent >= DISK_WARN_PERCENT ? "warn" : "ok";
}

function ramTone(machine) {
  if (machine.mem_available < machine.mem_total * RAM_BAD_RATIO) {
    return "bad";
  }
  return machine.mem_available < machine.mem_total * RAM_WARN_RATIO ? "warn" : "ok";
}

function cpuTone(loadPerCore) {
  if (loadPerCore >= CPU_BAD_PER_CORE) {
    return "bad";
  }
  return loadPerCore >= CPU_WARN_PER_CORE ? "warn" : "ok";
}

function diskText(machine) {
  return "disk " + machine.disk_percent + "% used (" + formatBytes(machine.disk_used) + " of " + formatBytes(machine.disk_total) + ")";
}

function resourceDeltaPill(entry, hasBaseline) {
  if (!hasBaseline) {
    return null;
  }
  if (entry.new) {
    return pill("new", "warn");
  }
  return deltaPill(signedBytes(entry.delta_bytes), entry.delta_bytes);
}

function renderResourceItem(entry, hasBaseline) {
  var row = el("li");
  row.appendChild(textEl("code", entry.item));
  row.appendChild(textEl("span", " " + formatBytes(entry.bytes) + " "));
  var delta = resourceDeltaPill(entry, hasBaseline);
  if (delta) {
    row.appendChild(delta);
  }
  if (entry.state !== "ok") {
    row.appendChild(pill(entry.state, "dim"));
  }
  if (entry.flag) {
    row.appendChild(explain(pill(RESOURCE_FLAG_LABELS[entry.flag] || entry.flag, "warn"), "resourceFlag", entry.flag));
  }
  return row;
}

function renderResourceCategoryHeading(category, hasBaseline) {
  var heading = el("h4");
  if (category.category === "docker") {
    heading.appendChild(textEl("span", "docker "));
    heading.appendChild(pill(category.state, "dim"));
    heading.appendChild(textEl("span", " (" + category.detail + ")"));
    return heading;
  }
  heading.appendChild(textEl("span", category.category + " " + formatBytes(category.bytes) + " "));
  if (hasBaseline && category.delta_bytes !== null) {
    heading.appendChild(deltaPill(signedBytes(category.delta_bytes), category.delta_bytes));
  }
  if (category.state !== "ok") {
    heading.appendChild(pill(category.state, "dim"));
  }
  return heading;
}

function renderResourceCategory(project, category, hasBaseline) {
  var wrapper = el("div");
  wrapper.appendChild(explain(renderResourceCategoryHeading(category, hasBaseline), "resourceCategory", category.category));
  var items = project.items.filter(function (entry) {
    return entry.category === category.category;
  });
  items.sort(function (left, right) {
    return (right.bytes === null ? -1 : right.bytes) - (left.bytes === null ? -1 : left.bytes);
  });
  var list = el("ul");
  items.slice(0, RESOURCE_ITEMS_PER_CATEGORY).forEach(function (entry) {
    list.appendChild(renderResourceItem(entry, hasBaseline));
  });
  if (items.length > RESOURCE_ITEMS_PER_CATEGORY) {
    list.appendChild(textEl("li", "(+" + (items.length - RESOURCE_ITEMS_PER_CATEGORY) + " more)"));
  }
  wrapper.appendChild(list);
  return wrapper;
}

function renderResourceHeadline(label, project) {
  var hasBaseline = project.baseline_at !== null;
  var summary = el("summary");
  summary.appendChild(textEl("span", label + " total " + formatBytes(project.total_bytes) + " "));
  if (hasBaseline && project.delta_bytes !== null) {
    summary.appendChild(deltaPill(signedBytes(project.delta_bytes), project.delta_bytes));
  }
  if (!hasBaseline) {
    summary.appendChild(textEl("span", "no earlier sample"));
  }
  return summary;
}

function renderResourceProject(label, project) {
  var details = el("details");
  details.className = "party";
  details.open = state.openResourceProjects[label] === true;
  details.addEventListener("toggle", function () {
    state.openResourceProjects[label] = details.open;
  });
  details.appendChild(renderResourceHeadline(label, project));
  var hasBaseline = project.baseline_at !== null;
  project.categories.forEach(function (category) {
    details.appendChild(renderResourceCategory(project, category, hasBaseline));
  });
  if (project.growers.length > 0) {
    var growers = project.growers.map(function (grower) {
      return grower.item + " " + signedBytes(grower.delta_bytes);
    });
    details.appendChild(textEl("p", "top growers: " + growers.join(", ")));
  }
  return details;
}

function diskPill(machine) {
  if (machine.disk_percent === null) {
    return pill("disk n/a", "dim");
  }
  return pill(diskText(machine), diskTone(machine.disk_percent));
}

function ramPill(machine) {
  if (machine.mem_available === null) {
    return pill("ram n/a", "dim");
  }
  return pill("ram " + formatBytes(machine.mem_available) + " available of " + formatBytes(machine.mem_total), ramTone(machine));
}

function cpuPill(machine) {
  if (machine.load_per_core === null) {
    return pill("cpu n/a", "dim");
  }
  var text = "cpu " + machine.load_per_core.toFixed(1) + "/core (load " + machine.load1.toFixed(1) + " on " + machine.cpu_count + " cores, 15m " + machine.load15.toFixed(1) + ")";
  return pill(text, cpuTone(machine.load_per_core));
}

function dockerPill(machine) {
  if (machine.docker === null) {
    return pill("docker n/a", "dim");
  }
  var text = "docker " + formatBytes(machine.docker.total) + " (reclaimable " + formatBytes(machine.docker.images_reclaimable) + ")";
  return pill(text, machine.docker.images_reclaimable > 0 ? "warn" : "ok");
}

function resourceMachinePills(machine, since) {
  var pills = [diskPill(machine)];
  if (machine.disk_delta !== null) {
    pills.push(deltaPill(signedBytes(machine.disk_delta) + " in " + since, machine.disk_delta));
  }
  pills.push(ramPill(machine));
  pills.push(cpuPill(machine));
  pills.push(dockerPill(machine));
  pills.push(pill("guild.db " + formatBytes(machine.guild_db_bytes), "dim"));
  if (machine.untracked_growth !== null) {
    pills.push(deltaPill("untracked growth: " + signedBytes(machine.untracked_growth), machine.untracked_growth));
  }
  return pills;
}

function renderSidebarResources(model) {
  var target = document.getElementById("sidebar-resources");
  clear(target);
  if (model.machine === null || model.machine.disk_percent === null) {
    return;
  }
  target.appendChild(pill("disk " + model.machine.disk_percent + "%", diskTone(model.machine.disk_percent)));
}

function renderResourceProjects(model) {
  var details = el("details");
  details.open = state.resourcesOpen;
  details.addEventListener("toggle", function () {
    state.resourcesOpen = details.open;
  });
  details.appendChild(textEl("summary", "projects"));
  model.projects.forEach(function (project) {
    details.appendChild(renderResourceProject(project.name, project));
  });
  if (model.unattributed !== null) {
    details.appendChild(renderResourceProject("unattributed", model.unattributed));
  }
  return details;
}

function renderCompactControls() {
  var controls = el("p");
  var button = textEl("button", "Compact db");
  button.type = "button";
  button.disabled = state.compactBusy;
  button.addEventListener("click", postCompact);
  controls.appendChild(button);
  controls.appendChild(classedText("span", state.compactStatus, "ask-status"));
  var collect = textEl("button", "Collect now");
  collect.type = "button";
  collect.disabled = state.collectBusy;
  collect.addEventListener("click", postCollect);
  controls.appendChild(collect);
  controls.appendChild(classedText("span", state.collectStatus, "ask-status"));
  return controls;
}

export function showResources() {
  if (state.resourcesModel !== null) {
    renderResources(state.resourcesModel);
  }
}

function resourcesSummary(model) {
  var summary = classedText("summary", "resources", "resources-summary");
  if (model.machine !== null && model.machine.disk_percent !== null) {
    summary.appendChild(pill("disk " + model.machine.disk_percent + "%", diskTone(model.machine.disk_percent)));
  }
  if (model.machine === null) {
    return summary;
  }
  if (model.machine.mem_available !== null && ramTone(model.machine) !== "ok") {
    summary.appendChild(pill("ram " + formatBytes(model.machine.mem_available) + " low", ramTone(model.machine)));
  }
  if (model.machine.load_per_core !== null && cpuTone(model.machine.load_per_core) !== "ok") {
    summary.appendChild(pill("cpu " + model.machine.load_per_core.toFixed(1) + "/core", cpuTone(model.machine.load_per_core)));
  }
  return summary;
}

function renderResources(model) {
  state.resourcesModel = model;
  var section = document.getElementById("resources");
  clear(section);
  renderSidebarResources(model);
  var panel = el("details");
  panel.className = "resources-panel";
  panel.open = state.resourcesPanelOpen;
  panel.addEventListener("toggle", function () {
    state.resourcesPanelOpen = panel.open;
  });
  panel.appendChild(resourcesSummary(model));
  section.appendChild(panel);
  section = panel;
  if (model.machine === null) {
    section.appendChild(textEl("p", NO_RESOURCES_MESSAGE));
    return;
  }
  var pills = classedText("div", "", "res-pills");
  resourceMachinePills(model.machine, model.since).forEach(function (machinePill) {
    pills.appendChild(machinePill);
  });
  section.appendChild(pills);
  section.appendChild(timestampLine("sampled", model.machine.sampled_at));
  section.appendChild(renderCompactControls());
  section.appendChild(renderResourceProjects(model));
}

export function fetchResources() {
  apiGet(RESOURCES_URL)
    .then(function (response) {
      return response.ok ? response.json() : null;
    })
    .then(function (model) {
      if (model !== null) {
        renderResources(model);
      }
    })
    .catch(function (error) {
      console.error(error);
    });
}

function realmProjectLine(project) {
  var line = el("p");
  line.appendChild(
    textEl(
      "span",
      project.name + ": parties " + project.parties + ", quests " + project.open_quests +
        ", PRs " + project.open_prs + " (" + project.ready_prs + " ready), asks " + project.open_asks + " "
    )
  );
  if (project.main_red) {
    line.appendChild(pill("main red", "bad"));
  }
  return line;
}

function renderRealmGuild(entry) {
  var article = el("article");
  article.className = "card realm-guild";
  var head = el("div");
  head.className = "card-head";
  head.appendChild(textEl("strong", entry.guild));
  head.appendChild(classedText("span", "last seen " + ageSince(entry.received_at) + " ago", "muted"));
  article.appendChild(head);
  appendAll(article, entry.projects.map(realmProjectLine));
  return article;
}

function postRealmInboxRefresh() {
  if (sessionToken() === null) {
    state.realmStatus = NO_SESSION_MESSAGE;
    showRealm();
    return;
  }
  state.realmBusy = true;
  state.realmStatus = "refreshing inbox...";
  showRealm();
  sendPost(REALM_INBOX_REFRESH_URL, {}).then(function (result) {
    state.realmBusy = false;
    state.realmStatus = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      state.realmModel.inbox = result.body.files;
    }
    showRealm();
  });
}

function postRealmRefresh() {
  if (sessionToken() === null) {
    state.realmStatus = NO_SESSION_MESSAGE;
    showRealm();
    return;
  }
  state.realmBusy = true;
  state.realmStatus = "refreshing...";
  showRealm();
  sendPost(REALM_REFRESH_URL, {}).then(function (result) {
    state.realmBusy = false;
    state.realmStatus = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      state.realmModel = Object.assign({}, result.body, { inbox: state.realmModel.inbox });
    }
    showRealm();
    if (result.ok) {
      postRealmInboxRefresh();
    }
  });
}

function postRealmDoctor() {
  if (sessionToken() === null) {
    state.realmStatus = NO_SESSION_MESSAGE;
    showRealm();
    return;
  }
  state.realmBusy = true;
  state.realmStatus = "checking...";
  showRealm();
  sendPost(REALM_DOCTOR_URL, {}).then(function (result) {
    state.realmBusy = false;
    state.realmStatus = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      state.realmDoctorLines = result.body.lines;
    }
    showRealm();
  });
}

function renderRealmDoctorLine(entry) {
  var line = el("p");
  if (!entry.passed) {
    line.appendChild(pill(entry.text, "bad"));
    return line;
  }
  line.appendChild(classedText("span", entry.text, entry.text.indexOf("warn") === 0 ? "muted" : ""));
  return line;
}

function postRealmInboxFetch(fileId) {
  if (sessionToken() === null) {
    state.realmStatus = NO_SESSION_MESSAGE;
    showRealm();
    return;
  }
  state.realmBusy = true;
  state.realmStatus = "fetching...";
  state.realmFetchNote = "";
  showRealm();
  sendPost(realmInboxActionUrl(fileId, "fetch"), {}).then(function (result) {
    state.realmBusy = false;
    state.realmStatus = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      state.realmFetchNote =
        "saved " + result.body.path + " from " + result.body.from + (result.body.flagged ? " " + REALM_FLAG_TEXT : "");
    }
    showRealm();
  });
}

function postRealmInboxDrop(fileId) {
  if (!window.confirm("Drop realm file " + fileId + " from the hub?")) {
    return;
  }
  if (sessionToken() === null) {
    state.realmStatus = NO_SESSION_MESSAGE;
    showRealm();
    return;
  }
  state.realmBusy = true;
  state.realmStatus = "dropping...";
  showRealm();
  sendPost(realmInboxActionUrl(fileId, "drop"), {}).then(function (result) {
    state.realmBusy = false;
    state.realmStatus = result.ok ? "" : errorMessage(result.body);
    showRealm();
    if (result.ok) {
      postRealmInboxRefresh();
    }
  });
}

function realmInboxButton(label, handler, fileId) {
  var button = textEl("button", label);
  button.type = "button";
  button.disabled = state.realmBusy;
  button.addEventListener("click", function () {
    handler(fileId);
  });
  return button;
}

function renderRealmInboxRow(entry) {
  var row = el("p");
  row.appendChild(
    textEl("span", entry.from + " " + entry.name + " " + entry.size + " bytes " + ageSince(entry.sent_at) + " ago ")
  );
  row.appendChild(realmInboxButton("Fetch", postRealmInboxFetch, entry.id));
  row.appendChild(realmInboxButton("Drop", postRealmInboxDrop, entry.id));
  return row;
}

function renderRealmInbox(realm) {
  var box = el("div");
  box.className = "realm-inbox";
  box.appendChild(textEl("h3", "Inbox"));
  var controls = el("p");
  var refresh = textEl("button", "Refresh inbox");
  refresh.type = "button";
  refresh.disabled = state.realmBusy;
  refresh.addEventListener("click", postRealmInboxRefresh);
  controls.appendChild(refresh);
  box.appendChild(controls);
  if (realm.inbox.length === 0) {
    box.appendChild(textEl("p", "inbox empty"));
  }
  appendAll(box, realm.inbox.map(renderRealmInboxRow));
  if (state.realmFetchNote !== "") {
    box.appendChild(classedText("p", state.realmFetchNote, "muted"));
  }
  return box;
}

function renderRealmControls(realm) {
  var controls = el("p");
  var fetched = realm.fetched_at === null ? "never fetched" : "fetched " + ageSince(realm.fetched_at) + " ago";
  controls.appendChild(classedText("span", fetched + " ", "muted"));
  var button = textEl("button", "Refresh");
  button.type = "button";
  button.disabled = state.realmBusy;
  button.addEventListener("click", postRealmRefresh);
  controls.appendChild(button);
  var check = textEl("button", "Check");
  check.type = "button";
  check.disabled = state.realmBusy;
  check.addEventListener("click", postRealmDoctor);
  controls.appendChild(check);
  controls.appendChild(classedText("span", state.realmStatus, "ask-status"));
  return controls;
}

function showRealm() {
  renderRealm(state.realmModel);
}

function renderRealm(realm) {
  state.realmModel = realm;
  var section = document.getElementById("realm");
  clear(section);
  if (realm === null) {
    return;
  }
  section.appendChild(textEl("h2", realm.realm ? "realm " + realm.realm : "realm"));
  section.appendChild(renderRealmControls(realm));
  appendAll(section, state.realmDoctorLines.map(renderRealmDoctorLine));
  if (realm.guilds.length === 0) {
    section.appendChild(textEl("p", "no guilds reported yet"));
  }
  appendAll(section, realm.guilds.map(renderRealmGuild));
  section.appendChild(renderRealmInbox(realm));
}

function renderSection(id, args, renderFn, onlyIfChanged) {
  var key = JSON.stringify(args);
  if (onlyIfChanged && state.sectionKeys[id] === key) {
    return;
  }
  state.sectionKeys[id] = key;
  renderFn.apply(null, args);
}

function activeAdventurerIds(adventurers) {
  return adventurers
    .filter(function (adventurer) {
      return adventurer.state === "active";
    })
    .map(function (adventurer) {
      return adventurer.id;
    });
}

function activePartyNames(parties) {
  return parties
    .filter(function (party) {
      return party.state === "active";
    })
    .map(function (party) {
      return party.name;
    });
}

var VIEW_SECTIONS = {
  "needs-you": ["asks", "ready-for-you", "ready-for-review", "answered-asks", "guild-tasks"],
  activity: ["guild-tasks", "activity-chart"],
  party: ["merge-queues", "asks", "parties", "progress", "daily-tasks", "memory"],
  raid: ["merge-queues", "asks", "parties", "progress", "daily-tasks", "memory"],
  adventurers: ["adventurers", "health-jobs"],
  "solo-players": ["solo-players"],
  ideas: ["ideas"],
  quests: ["quest-board"],
  dungeons: ["dungeons"],
  overview: ["notices", "raids", "drift", "projects", "realm"],
};
var ALL_SECTION_IDS = [
  "asks", "ready-for-you", "ready-for-review", "answered-asks", "notices", "ideas", "adventurers", "health-jobs", "solo-players",
  "memory", "raids", "drift", "projects", "quest-board", "dungeons", "merge-queues", "progress", "daily-tasks", "parties", "realm",
  "guild-tasks", "activity-chart",
];
var PR_FILTER_VIEWS = ["party", "raid", "adventurers", "quests"];
var DEFAULT_VIEW = { kind: "needs-you", name: "", hash: "needs-you" };

function currentView() {
  var hash = window.location.hash.replace(/^#/, "");
  var slash = hash.indexOf("/");
  var kind = slash === -1 ? hash : hash.slice(0, slash);
  var name = slash === -1 ? "" : hash.slice(slash + 1);
  if (!VIEW_SECTIONS.hasOwnProperty(kind)) {
    return DEFAULT_VIEW;
  }
  var named = kind === "party" || kind === "raid";
  if (kind !== "solo-players" && named !== (name !== "")) {
    return DEFAULT_VIEW;
  }
  return { kind: kind, name: name, hash: hash };
}

function applyView(view) {
  var shown = VIEW_SECTIONS[view.kind];
  ALL_SECTION_IDS.forEach(function (id) {
    document.getElementById(id).hidden = shown.indexOf(id) === -1;
  });
  document.getElementById("pr-filter").hidden = PR_FILTER_VIEWS.indexOf(view.kind) === -1;
}

function partyViewQueues(data, partyName) {
  var party = data.parties.filter(function (candidate) {
    return candidate.name === partyName;
  });
  if (party.length === 0) {
    return [];
  }
  var scopes = party[0].raids.length > 0
    ? party[0].raids.map(function (membership) {
        return "raid:" + membership.raid;
      })
    : ["party:" + partyName];
  return data.merge_queues.filter(function (queue) {
    return scopes.indexOf(queue.scope) !== -1;
  });
}

var ATTENTION_ORDER = ["waiting-permission", "waiting-ask", "waiting-human", "ctx-high", "waiting-input", "waiting-limit", "stopped-with-work", "working", "waiting-sub-agents", "waiting-background", "queued", "parked", "blocked"];

function attentionRank(row) {
  var key = row.ctxHigh && row.status.name !== "waiting-permission" && row.status.name !== "waiting-ask" ? "ctx-high" : row.status.name;
  var index = ATTENTION_ORDER.indexOf(key);
  return index === -1 ? ATTENTION_ORDER.length : index;
}

function byAttention(left, right) {
  var diff = attentionRank(left) - attentionRank(right);
  if (diff !== 0) {
    return diff;
  }
  return left.name < right.name ? -1 : left.name > right.name ? 1 : 0;
}

function sidebarRow(party, asks) {
  return {
    name: party.name,
    status: party.status,
    remaining: party.remaining,
    asks: asks.filter(function (ask) {
      return ask.party === party.name;
    }).length,
    ctxHigh: Boolean(party.ctx && party.ctx.high),
    stoppedWithoutReport: Boolean(party.stopped_without_report),
    starred: Boolean(party.starred),
  };
}

function sidebarModel(data) {
  var rows = {};
  data.parties.forEach(function (party) {
    rows[party.name] = sidebarRow(party, data.asks);
  });
  return {
    asks: data.asks.length,
    ready: data.ready_for_you.length,
    review: data.ready_for_review.length,
    blocked: data.blocked.length,
    waitingHuman: waitingHumanParties(data.parties).length,
    ctxHigh: ctxHighCount(data.parties),
    starred: data.parties
      .map(function (party) {
        return rows[party.name];
      })
      .filter(function (row) {
        return row.starred;
      })
      .sort(byAttention),
    raids: data.raids.map(function (raid) {
      return {
        name: raid.name,
        paused: raid.paused,
        members: raid.members
          .filter(function (name) {
            return Object.prototype.hasOwnProperty.call(rows, name);
          })
          .map(function (name) {
            return rows[name];
          })
          .sort(byAttention),
      };
    }),
    parties: data.parties
      .filter(function (party) {
        return party.raids.length === 0;
      })
      .map(function (party) {
        return rows[party.name];
      })
      .sort(byAttention),
    adventurers: data.adventurers.filter(function (adventurer) {
      return adventurer.state === "active";
    }).length,
    soloPlayers: data.solo_players.length,
    soloProjects: soloProjectNames(data.solo_players).map(function (name) {
      return {
        name: name,
        count: data.solo_players.filter(function (player) {
          return player.project === name;
        }).length,
      };
    }),
    ideas: data.ideas.length,
    openQuests: data.quest_boards.reduce(function (total, project) {
      return total + project.open_quests.length;
    }, 0),
    dungeons: data.dungeons.filter(function (dungeon) {
      return dungeon.state === "open";
    }).length,
    dungeonsNeedingAttention: data.dungeons.filter(dungeonNeedsAttention).length,
    newNotices: data.new_notice_count,
  };
}

function sidebarLink(hash, label, currentHash) {
  var anchor = textEl("a", label);
  anchor.href = "#" + hash;
  if (hash === currentHash) {
    anchor.ariaCurrent = "page";
  }
  return anchor;
}

function sidebarItem(child) {
  var item = el("li");
  item.appendChild(child);
  return item;
}

function sidebarPartyItem(row, currentHash) {
  var item = el("li");
  if (row.starred) {
    item.appendChild(classedText("span", "★ ", "sidebar-star"));
  }
  item.appendChild(sidebarLink("party/" + row.name, row.name, currentHash));
  var badges = el("div");
  badges.className = "sidebar-badges";
  badges.appendChild(renderStatusBadge(row.status));
  if (row.stoppedWithoutReport) {
    badges.appendChild(classedText("span", STOPPED_WITHOUT_REPORT_TEXT, "pill stopped-without-report"));
  }
  var sidebarFacts = [];
  if (row.asks > 0) {
    sidebarFacts.push(textEl("span", plural(row.asks, "ask", "asks")));
  }
  sidebarFacts.push(renderRemainingBadge(row.remaining));
  badges.appendChild(joinInline(sidebarFacts));
  item.appendChild(badges);
  var statusDetail = renderStatusDetail(row.status);
  if (statusDetail !== null) {
    item.appendChild(statusDetail);
  }
  return item;
}

function sidebarPartyList(rows, currentHash) {
  var list = el("ul");
  appendAll(
    list,
    rows.map(function (row) {
      return sidebarPartyItem(row, currentHash);
    })
  );
  return list;
}

function sidebarRaidGroup(raid, currentHash) {
  var group = el("li");
  group.className = "sidebar-group";
  var head = el("h3");
  head.appendChild(sidebarLink("raid/" + raid.name, "raid " + raid.name, currentHash));
  if (raid.paused) {
    head.appendChild(classedText("span", " paused", "muted"));
  }
  if (raid.members.length > 0) {
    head.appendChild(renderStatusBadge(raid.members[0].status));
  }
  group.appendChild(head);
  group.appendChild(sidebarPartyList(raid.members, currentHash));
  return group;
}

function needsCount(count, singular, pluralForm, type) {
  return classedText("span", plural(count, singular, pluralForm), "pill needs-" + type);
}

function sidebarNeedsCounts(model) {
  var counts = el("div");
  counts.className = "sidebar-badges";
  var buckets = [
    [model.asks, "ask", "asks", "asks"],
    [model.ready, "ready", "ready", "ready"],
    [model.review, "review", "review", "review"],
    [model.blocked, "blocked", "blocked", "blocked"],
    [model.waitingHuman, "waiting human", "waiting human", "waiting-human"],
    [model.ctxHigh, "context high", "context high", "ctx-high"],
  ];
  appendAll(
    counts,
    buckets
      .filter(function (bucket) {
        return bucket[0] > 0;
      })
      .map(function (bucket) {
        return needsCount(bucket[0], bucket[1], bucket[2], bucket[3]);
      })
  );
  return counts;
}

function sidebarSoloMenu(model, currentHash) {
  var details = el("details");
  details.open = state.soloMenuOpen;
  details.addEventListener("toggle", function () {
    state.soloMenuOpen = details.open;
  });
  var summary = el("summary");
  summary.appendChild(sidebarLink("solo-players", "solo players (" + model.soloPlayers + ")", currentHash));
  details.appendChild(summary);
  var list = el("ul");
  appendAll(
    list,
    model.soloProjects.map(function (project) {
      return sidebarItem(
        sidebarLink("solo-players/" + project.name, project.name + " (" + project.count + ")", currentHash)
      );
    })
  );
  details.appendChild(list);
  return sidebarItem(details);
}

function renderSidebar(model, currentHash) {
  var nav = document.getElementById("sidebar");
  clear(nav);
  var top = el("ul");
  var needs = sidebarItem(sidebarLink("needs-you", "needs you", currentHash));
  needs.appendChild(sidebarNeedsCounts(model));
  top.appendChild(needs);
  top.appendChild(sidebarItem(sidebarLink("adventurers", "adventurers (" + model.adventurers + ")", currentHash)));
  top.appendChild(sidebarSoloMenu(model, currentHash));
  top.appendChild(sidebarItem(sidebarLink("ideas", "ideas (" + model.ideas + ")", currentHash)));
  top.appendChild(sidebarItem(sidebarLink("quests", "quest board (" + model.openQuests + ")", currentHash)));
  var dungeons = sidebarItem(sidebarLink("dungeons", "dungeons (" + model.dungeons + ")", currentHash));
  if (model.dungeonsNeedingAttention > 0) {
    var attention = el("div");
    attention.className = "sidebar-badges";
    attention.appendChild(
      classedText("span", plural(model.dungeonsNeedingAttention, "needs attention", "need attention"), "pill needs-blocked")
    );
    dungeons.appendChild(attention);
  }
  top.appendChild(dungeons);
  top.appendChild(sidebarItem(sidebarLink("activity", "activity", currentHash)));
  top.appendChild(sidebarItem(sidebarLink("overview", "overview (" + model.newNotices + " new)", currentHash)));
  if (model.starred.length > 0) {
    var starred = el("li");
    starred.className = "sidebar-group";
    starred.appendChild(textEl("h3", "★ starred"));
    starred.appendChild(sidebarPartyList(model.starred, currentHash));
    top.appendChild(starred);
  }
  appendAll(
    top,
    model.raids.map(function (raid) {
      return sidebarRaidGroup(raid, currentHash);
    })
  );
  if (model.parties.length > 0) {
    var parties = el("li");
    parties.className = "sidebar-group";
    parties.appendChild(textEl("h3", "parties"));
    parties.appendChild(sidebarPartyList(model.parties, currentHash));
    top.appendChild(parties);
  }
  nav.appendChild(top);
}

function reviveAllModel(data) {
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
      fetchBoard();
      return;
    }
    postReviveAll(url);
  });
  return button;
}

function renderReviveAll(model) {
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

function renderBases(bases) {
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

function render(data, onlyIfChanged) {
  rememberFocus();
  var generatedAt = document.getElementById("generated-at");
  generatedAt.textContent = "generated " + agoLabel(data.generated_at);
  generatedAt.title = data.generated_at;
  document.getElementById("board-title").textContent = data.guild_name ? "guild board · " + data.guild_name : "guild board";
  document.getElementById("guild-version").textContent = data.version || "";
  var view = currentView();
  applyView(view);
  if (view.hash !== state.renderedHash && view.kind === "solo-players" && view.name !== "") {
    state.soloMenuOpen = true;
  }
  state.renderedHash = view.hash;
  state.partyFilter = view.kind === "party" ? view.name : "all";
  state.raidFilter = view.kind === "raid" ? view.name : "all";
  var filtered = applyRaidFilter(applyPartyFilter(data));
  if (view.kind === "party") {
    filtered.merge_queues = partyViewQueues(data, view.name);
  }
  renderSection("bases", [data.bases], renderBases, onlyIfChanged);
  renderSection("revive-all", [reviveAllModel(data)], renderReviveAll, onlyIfChanged);
  renderSection("sidebar", [sidebarModel(data), view.hash], renderSidebar, onlyIfChanged);
  renderSection(
    "asks",
    [
      filtered.asks,
      filtered.blocked,
      filtered.parties,
      filtered.solo_pending,
      view.kind === "needs-you" && filtered.ready_for_you.length === 0 && filtered.ready_for_review.length === 0,
    ],
    renderAsks,
    onlyIfChanged
  );
  renderSection("ready", [filtered.ready_for_you], renderReadyForYou, onlyIfChanged);
  renderSection("ready-review", [filtered.ready_for_review], renderReadyForReview, onlyIfChanged);
  renderSection("notices", [filtered.notices, filtered.projects, filtered.raids], renderNotices, onlyIfChanged);
  renderSection(
    "ideas",
    [
      filtered.ideas,
      filtered.exported_ideas,
      data.project_names,
      activePartyNames(data.parties), activeAdventurerIds(data.adventurers),
    ],
    renderIdeas,
    onlyIfChanged
  );
  renderSection("adventurers", [filtered.adventurers], renderAdventurers, onlyIfChanged);
  renderSection("health-jobs", [filtered.health_jobs], renderHealthJobs, onlyIfChanged);
  renderSection(
    "solo-players",
    [filtered.solo_players, filtered.solo_channel, view.kind === "solo-players" ? view.name : ""],
    renderSoloPlayers,
    onlyIfChanged
  );
  renderSection("memory", [filtered.memory, state.memoryShowAll], renderMemory, onlyIfChanged);
  renderSection("raids", [filtered.raids], renderRaids, onlyIfChanged);
  renderSection(
    "merge-queues",
    [filtered.merge_queues, view.kind === "party" ? view.name : ""],
    renderMergeQueues,
    onlyIfChanged
  );
  renderSection("progress", [filtered.parties], renderProgress, onlyIfChanged);
  renderSection("daily-tasks", [filtered.parties], renderDailyTasks, onlyIfChanged);
  renderSection("guild-tasks", [data.guild_activity], renderGuildTasks, onlyIfChanged);
  renderSection("activity-chart", [data.guild_activity], renderActivityChart, onlyIfChanged);
  renderSection("drift", [filtered.drift], renderDrift, onlyIfChanged);
  renderSection("projects", [filtered.projects], renderProjects, onlyIfChanged);
  renderSection("quest-board", [data.quest_boards], renderQuestBoard, onlyIfChanged);
  renderSection(
    "dungeons",
    [data.dungeons, data.project_names, data.dungeon_suggestions, dungeonKnownRefs(data)],
    renderDungeons,
    onlyIfChanged
  );
  renderSection("parties", [filtered.parties], renderParties, onlyIfChanged);
  renderSection("realm", [data.realm], renderRealm, onlyIfChanged);
  restoreFocus();
}

function sessionLinkMessage(lead) {
  var message = el("span");
  message.appendChild(document.createTextNode(lead + " Run "));
  message.appendChild(textEl("code", "guild web"));
  message.appendChild(document.createTextNode(" and open the URL it prints (it ends in #t=…)."));
  return message;
}

function showStateScreen(content) {
  var screen = document.getElementById("state-screen");
  screen.hidden = content === null;
  clear(screen);
  if (content !== null) {
    screen.appendChild(content);
  }
  document.getElementById("board-main").hidden = content !== null;
  document.getElementById("bases-row").hidden = content !== null;
}

function loadBoard(onlyIfChanged) {
  apiGet(BOARD_URL)
    .then(function (response) {
      if (response.status === 403) {
        document.getElementById("generated-at").textContent = "";
        showStateScreen(sessionLinkMessage(sessionToken() === null ? MISSING_LINK_LEAD : STALE_LINK_LEAD));
        return null;
      }
      if (!response.ok) {
        var unavailable = "board unavailable (" + response.status + ")";
        document.getElementById("generated-at").textContent = unavailable;
        var screen = document.getElementById("state-screen");
        if (!screen.hidden) {
          screen.textContent = unavailable;
        }
        return null;
      }
      return response.json();
    })
    .then(function (data) {
      if (data === null) {
        return;
      }
      showStateScreen(null);
      render(data, onlyIfChanged);
    })
    .catch(function (error) {
      console.error(error);
    });
}

export function fetchBoard() {
  loadBoard(false);
}

function pollBoard() {
  if (!answered.open) {
    fetchAnsweredAsks();
  }
  loadBoard(true);
}

document.addEventListener("DOMContentLoaded", function () {
  document.addEventListener("click", function (event) {
    closeRowMenus(event.target, false);
  }, true);
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      closeRowMenus(null, true);
    }
  });
  window.addEventListener("hashchange", function () {
    if (TOKEN_HASH_PATTERN.test(window.location.hash)) {
      refreshToken();
      fetchResources();
    }
    fetchBoard();
  });
  document.getElementById("state-filter").addEventListener("change", function (event) {
    state.stateFilter = event.target.value;
    fetchBoard();
  });
  showStateScreen(textEl("span", "loading…"));
  renderAnsweredAsks();
  fetchAnsweredAsks();
  fetchBoard();
  fetchResources();
  setInterval(pollBoard, REFRESH_INTERVAL_MS);
  setInterval(fetchResources, REFRESH_INTERVAL_MS);
});
