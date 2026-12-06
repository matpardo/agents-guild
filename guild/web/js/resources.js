import { state } from "./state.js";
import { classedText, clear, el, textEl, timestampLine } from "./dom.js";
import { explain } from "./tooltips.js";
import { NO_SESSION_MESSAGE, apiGet, errorMessage, sendPost } from "./api.js";
import { sessionToken } from "./session.js";

var RESOURCES_URL = "/api/resources";
var COMPACT_URL = "/api/compact";
var COLLECT_URL = "/api/resources/collect";
var RESOURCE_ITEMS_PER_CATEGORY = 10;
var NO_RESOURCES_MESSAGE = "no samples yet; run guild resources collect";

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

export function pill(text, tone) {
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

function compactResultText(body) {
  return body.message.split("\n").join("; ");
}

export function postCompact() {
  if (sessionToken() === null) {
    state.compactStatus = NO_SESSION_MESSAGE;
    showResources();
    return;
  }
  state.compactBusy = true;
  state.compactStatus = "compacting...";
  showResources();
  sendPost(COMPACT_URL, {}).then(function (result) {
    state.compactBusy = false;
    state.compactStatus = result.ok ? compactResultText(result.body) : errorMessage(result.body);
    showResources();
    fetchResources();
  });
}

export function postCollect() {
  if (sessionToken() === null) {
    state.collectStatus = NO_SESSION_MESSAGE;
    showResources();
    return;
  }
  state.collectBusy = true;
  state.collectStatus = "sampling...";
  showResources();
  sendPost(COLLECT_URL, {}).then(function (result) {
    state.collectBusy = false;
    state.collectStatus = result.ok ? result.body.message : errorMessage(result.body);
    showResources();
    fetchResources();
  });
}
